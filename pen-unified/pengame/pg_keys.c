/* pg_keys.c: the two side keys.
 *
 * While a round runs the engine owns the keys, for a press is judged at the
 * moment the finger comes down. On the pen the keys are a ladder of resistors
 * on one ADC channel, and the kernel polls that channel only every 100 ms
 * (games.md §1: measured 2026-12-17, 21:55 to 22:05), so an event of evdev is
 * 0 to 100 ms late and its time is not even monotonic: the engine reads the
 * channel itself, every 500 us, and a key is down when three samples in a row
 * fall in its band. The event device is still opened and grabbed while the
 * round runs, so that the factory app sees no key and steps no volume; a device
 * that reports at once may be named in keys= instead and is read through poll,
 * at the engine's own CLOCK_MONOTONIC.
 *
 * Open, until both keys are pressed together by a finger: what the two volume
 * keys read then (a ladder usually gives a third voltage, and "both keys down"
 * needs both to be told apart). Measured 2026-12-19 with a finger (P1): the
 * channel falls in one reading and rises again in about four, so no boundary
 * is crossed slowly; the input layer told the same presses 0 to 99 ms later.
 * A reading nearest to no volume key changes nothing.
 *
 * For the tests events=FILE replaces all of that with lines `<ms from the
 * start> <code> <value>`, and adc=FILE with lines `<ms> <counts>`.
 *
 * Whatever the source, the round sees one thing: key events (when in
 * monotonic ms from the start, which code, 1 down or 0 up) in the order they
 * came. This file is the only one that knows where they come from.
 */

#include "pg.h"

#define PG_ADC "/sys/bus/iio/devices/iio:device0/in_voltage2_raw"
#define PG_EVENT "/dev/input/event2" /* adc-keys: grabbed, never read for its time */
#define EV_KEY 1
#define ADC_STEP_MS 0.5 /* a sample of the channel every 500 us */
#define ADC_SLOW_MS 20.0 /* a read slower than this is skipped */
#define EVENTS_MAX 2048

enum { KS_EVENTS, KS_ADC_FILE, KS_ADC, KS_EVDEV };

typedef struct {
    double ms;
    int code, value;
} kev_t;

typedef struct {
    double ms;
    int counts;
} sample_t;

static int g_src;
static int g_fd = -1; /* the event device: the source, or only held */
static int g_adc = -1; /* the channel, read with pread */
static double g_next; /* when the channel's next sample is due */
static int g_run_code, g_run_n, g_run_key; /* three samples in a row, and the key they settled on */
static double g_run_ms; /* the first of them */
static kev_t g_ev[EVENTS_MAX];
static int gnev, giev; /* the events file: how much was read, how far it was given out */
static sample_t g_smp[EVENTS_MAX];
static int gnsmp, gismp; /* the samples file, the same */
static kev_t g_q[256];
static int gqn;

static void push(double ms, int code, int value)
{
    if (gqn < (int)(sizeof(g_q) / sizeof(g_q[0]))) {
        g_q[gqn].ms = ms;
        g_q[gqn].code = code;
        g_q[gqn].value = value;
        gqn++;
    }
}

/* ---- the ADC ---- */

/* The key a reading of the channel is nearest to, by counts. The device tree
 * gives every key one voltage, the one it reads when pressed, in microvolts
 * (read on the pen 2026-12-19: 音量加 17000, 音量减 300000, the home key 412
 * 624000, the menu key 407 987000, ESC 1310000; a keyup at 1800000), and the
 * kernel gives a reading to the key it is nearest to, so the boundaries are
 * halfway between neighbours. The channel is 1.7578125 mV a count. A finger
 * read 音量加 at 8 to 11 and 音量减 at 165 to 195, on both sides of 171, which
 * is 音量减's own voltage in counts: boundaries taken at the voltages
 * themselves read one key as the other. 115 is 音量加, 114 音量减. */
static int adc_key(int counts)
{
    if (counts <= 90)
        return 115;
    if (counts <= 262)
        return 114;
    if (counts <= 458)
        return 412;
    if (counts <= 653)
        return 407;
    if (counts <= 884)
        return 1;
    return 0;
}

/* One sample of the channel at monotonic ms: the key is down after three
 * samples in a row in its band, and up after three in a row in no key's; the
 * event is dated at the first of the three. A change from one key's band to
 * another's is a release and a press. */
static void adc_sample(double ms, int counts)
{
    int code = adc_key(counts);

    if (code != g_run_code) {
        g_run_code = code;
        g_run_n = 0;
        g_run_ms = ms;
    }
    g_run_n++;
    if (g_run_n < 3 || code == g_run_key)
        return;
    if (g_run_key)
        push(g_run_ms, g_run_key, 0);
    if (code)
        push(g_run_ms, code, 1);
    g_run_key = code;
}

/* The channel read once at monotonic ms now: a read that fails, says no
 * number, or takes more than 20 ms is skipped. */
static void adc_read(double now)
{
    char buf[32];
    i64 t0 = pt_mono_ns();
    long r = pg_pread(g_adc, buf, (u64)sizeof(buf) - 1);

    if (r <= 0 || pt_mono_ns() - t0 > (i64)(ADC_SLOW_MS * 1e6))
        return;
    buf[r] = 0;
    if (buf[0] < '0' || buf[0] > '9')
        return;
    adc_sample(now, arg_atoi(buf));
}

/* ---- files for the tests ---- */

static const char *tp; /* where a text of numbers is being read */

static void tnum_reset(const char *text)
{
    tp = text;
}

static int tdigit(char c)
{
    return c >= '0' && c <= '9';
}

/* The next number of the text, with the spaces and the ends of lines before
 * it; 0 at the end of the text or at anything that is not a number. */
static int tnum(double *out)
{
    const char *s;

    while (*tp == ' ' || *tp == '\t' || *tp == '\n' || *tp == '\r')
        tp++;
    s = tp;
    if (*tp == '-' || *tp == '+')
        tp++;
    if (!tdigit(*tp))
        return 0;
    while (tdigit(*tp))
        tp++;
    if (*tp == '.' && tdigit(tp[1])) {
        tp++;
        while (tdigit(*tp))
            tp++;
    }
    *out = arg_atof(s);
    return 1;
}

/* Lines of `<ms> <code> <value>`, in the order of their times. */
static int read_events(const char *path)
{
    static char text[PG_TEXT];
    double ms, code, value;
    int i, j;
    long got = pg_read_file(path, text, (u64)sizeof(text) - 1);

    if (got < 0)
        return -1;
    text[got] = 0;
    tnum_reset(text);
    gnev = 0;
    while (gnev < EVENTS_MAX && tnum(&ms) && tnum(&code) && tnum(&value)) {
        g_ev[gnev].ms = ms;
        g_ev[gnev].code = (int)code;
        g_ev[gnev].value = (int)value;
        gnev++;
    }
    for (i = 1; i < gnev; i++) { /* insertion sort keeps two events of one time in their order */
        kev_t e = g_ev[i];

        for (j = i - 1; j >= 0 && g_ev[j].ms > e.ms; j--)
            g_ev[j + 1] = g_ev[j];
        g_ev[j + 1] = e;
    }
    return 0;
}

/* A file of lines `<ms> <counts>`: samples of the channel at the times of its
 * first column. A channel itself holds one number, and is not a file of this
 * kind. 0 when it is, -1 when it is not or cannot be read. */
static int read_samples(const char *path)
{
    static char text[PG_TEXT];
    double ms, counts;
    int i, j;
    long got = pg_read_file(path, text, (u64)sizeof(text) - 1);

    if (got < 0)
        return -1;
    text[got] = 0;
    tnum_reset(text);
    tnum(&ms);
    if (!tnum(&counts))
        return -1;
    gnsmp = 0;
    tnum_reset(text);
    while (gnsmp < EVENTS_MAX && tnum(&ms) && tnum(&counts)) {
        g_smp[gnsmp].ms = ms;
        g_smp[gnsmp].counts = (int)counts;
        gnsmp++;
    }
    for (i = 1; i < gnsmp; i++) {
        sample_t e = g_smp[i];

        for (j = i - 1; j >= 0 && g_smp[j].ms > e.ms; j--)
            g_smp[j + 1] = g_smp[j];
        g_smp[j + 1] = e;
    }
    return 0;
}

/* ---- the event device ---- */

/* Everything the device holds by now. As the source, a key that went down or
 * up is dated at now, the moment poll said the device could be read: the
 * event's own time is CLOCK_REALTIME on the pen and is not looked at. Held
 * only for the grab, what it holds is thrown away. */
static void read_device(double now)
{
    static u8 buf[24 * 16]; /* input_event on aarch64: 16 bytes of time, type, code, value */
    long r = pt_read(g_fd, buf, (u64)sizeof(buf));
    int i;

    for (i = 0; i + 24 <= r; i += 24) {
        int type = buf[i + 16] | (buf[i + 17] << 8), code = buf[i + 18] | (buf[i + 19] << 8);
        u32 raw = (u32)buf[i + 20] | ((u32)buf[i + 21] << 8) | ((u32)buf[i + 22] << 16) |
                  ((u32)buf[i + 23] << 24);

        if (type == EV_KEY && g_src == KS_EVDEV)
            push(now, code, (int)raw);
    }
}

/* ---- what the round calls ---- */

int pg_keys_open(void)
{
    const char *events = arg_str("events", ""), *keys = arg_str("keys", "adc"), *adc;
    int grab = arg_num("grab", 1.0) > 0.5, fd;

    gqn = 0;
    if (events[0]) {
        g_src = KS_EVENTS;
        return read_events(events);
    }
    if (arg_streq(keys, "adc")) {
        adc = arg_str("adc", PG_ADC);
        g_src = KS_ADC_FILE;
        if (read_samples(adc) == 0)
            return pg_fast ? 0 : -1; /* the file's times are the clock of a fast run only */
        if (pg_fast)
            return -1;
        g_adc = pt_open_read(adc);
        if (g_adc < 0)
            return -1;
        g_src = KS_ADC;
        g_run_code = -1; /* nothing was read yet */
    } else {
        g_src = KS_EVDEV;
        g_fd = pg_open_nb(keys);
        if (g_fd < 0)
            return -1;
    }
    /* Neither the factory app nor any other reader sees a key of the round:
     * the grab lasts as long as this program does. Without it the keys are
     * still read, and the app steps the volume as it always did. */
    fd = g_src == KS_EVDEV ? g_fd : pg_open_nb(PG_EVENT);
    if (grab && fd >= 0) {
        (void)pg_grab(fd);
        if (g_src != KS_EVDEV)
            g_fd = fd;
    }
    return 0;
}

void pg_keys_wait(double now, double until)
{
    double next = until;

    if (g_src == KS_EVENTS && giev < gnev && g_ev[giev].ms < next)
        next = g_ev[giev].ms;
    if (g_src == KS_ADC_FILE && gismp < gnsmp && g_smp[gismp].ms < next)
        next = g_smp[gismp].ms;
    if (g_src == KS_ADC && g_next < next)
        next = g_next;
    if (next <= now)
        return;
    if (g_src == KS_EVDEV) {
        (void)pg_poll(g_fd, (int)(next - now + 0.999));
        return;
    }
    pt_sleep_ns((i64)((next - now) * 1e6));
}

void pg_keys_pump(double now)
{
    if (g_src == KS_EVENTS) {
        while (giev < gnev && g_ev[giev].ms <= now + 1e-9) {
            push(g_ev[giev].ms, g_ev[giev].code, g_ev[giev].value);
            giev++;
        }
        return;
    }
    if (g_src == KS_ADC_FILE) {
        while (gismp < gnsmp && g_smp[gismp].ms <= now + 1e-9) {
            adc_sample(g_smp[gismp].ms, g_smp[gismp].counts);
            gismp++;
        }
        return;
    }
    if (g_fd >= 0)
        read_device(now);
    if (g_src == KS_ADC && now >= g_next) {
        adc_read(now);
        g_next = now + ADC_STEP_MS;
    }
}

int pg_keys_next(double *ms, int *code, int *value)
{
    int i;

    if (gqn == 0)
        return 0;
    *ms = g_q[0].ms;
    *code = g_q[0].code;
    *value = g_q[0].value;
    gqn--;
    for (i = 0; i < gqn; i++)
        g_q[i] = g_q[i + 1];
    return 1;
}
