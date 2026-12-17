/* keyprobe.c: who sees a side key of the TR205 pen, and when.
 *
 * A freestanding aarch64 program with no libc, built like pentools (Apple
 * clang --target=aarch64-linux-gnu, rust-lld, -e _start), run from the pen's
 * RAM. The questions are those of docs/research/plays/games.md, §13.
 *
 *   keyprobe [g] [ms] [device] [i]
 *       read the key device (/dev/input/event2) without blocking; g takes it
 *       with EVIOCGRAB; i writes a press of 音量减 (114) through the probe's
 *       own handle a second in and lets it go after 120 ms; ms is how long to
 *       read (5000). One line an EV_KEY event, written the moment it is read:
 *           ev CODE VALUE event_rt_us read_rt_us delta_us
 *   keyprobe a [ms] [file]
 *       read an IIO channel (/sys/bus/iio/devices/iio:device0/in_voltage2_raw,
 *       where the side keys sit) as fast as it goes for ms (2000):
 *           adc reads N value MIN..MAX us/read MIN AVG MAX
 *   keyprobe W [ms] [device] [file]
 *       watch both for ms (60000): the channel about a thousand times a
 *       second, the device without the grab. One line whenever the channel
 *       moves 8 counts or more from the last line, and one a key event:
 *           adc VALUE mono_us rt_us | ev CODE VALUE event_rt_us read_rt_us
 *       and at the end: watch loops N a_second N
 *
 * What it found on 2026-12-17 is written in games.md: the event's own time is
 * the wall clock on this kernel (4.4.189); a press written by any other
 * process is dropped while the device is grabbed (input_inject_event serves
 * the handle that holds the grab, or nobody); a written press is handed over
 * at the next tick of the key device's hundred-millisecond poll; and a reader
 * that polls sees an event within a few milliseconds of its stamp.
 */

typedef unsigned long u64;
typedef long i64;
typedef unsigned short u16;

#define SYS_IOCTL 29
#define SYS_OPENAT 56
#define SYS_READ 63
#define SYS_WRITE 64
#define SYS_PREAD64 67
#define SYS_EXIT 93
#define SYS_CLOCK_GETTIME 113
#define SYS_CLOCK_NANOSLEEP 115
#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_RDWR 2
#define O_NONBLOCK 04000
#define CLOCK_REALTIME 0
#define CLOCK_MONOTONIC 1
#define EVIOCGRAB 0x40044590UL
#define EAGAIN 11
#define ADC_CHANNEL "/sys/bus/iio/devices/iio:device0/in_voltage2_raw"
#define EVENT_PATH "/dev/input/event2"

struct linux_timespec {
    i64 sec;
    i64 nsec;
};

struct input_event {
    i64 sec;
    i64 usec;
    u16 type;
    u16 code;
    int value;
};

static long sc(long nr, long a, long b, long c, long d, long e, long f)
{
    register long x8 __asm__("x8") = nr;
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    register long x5 __asm__("x5") = f;

    __asm__ volatile ("svc #0"
                      : "+r"(x0)
                      : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5)
                      : "memory", "cc");
    return x0;
}

void *memcpy(void *dst, const void *src, u64 n)
{
    unsigned char *d = dst;
    const unsigned char *s = src;

    for (u64 i = 0; i < n; i++)
        d[i] = s[i];
    return dst;
}

void *memset(void *dst, int c, u64 n)
{
    unsigned char *d = dst;

    for (u64 i = 0; i < n; i++)
        d[i] = (unsigned char)c;
    return dst;
}

static void exit_now(long code)
{
    for (;;)
        sc(SYS_EXIT, code, 0, 0, 0, 0, 0);
}

static i64 clock_us(long clock)
{
    struct linux_timespec ts;

    if (sc(SYS_CLOCK_GETTIME, clock, (long)&ts, 0, 0, 0, 0) < 0)
        return 0;
    return ts.sec * 1000000LL + ts.nsec / 1000;
}

static i64 mono_us(void)
{
    return clock_us(CLOCK_MONOTONIC);
}

static void out(const char *s, u64 n)
{
    u64 done = 0;

    while (done < n) {
        long r = sc(SYS_WRITE, 1, (long)(s + done), (long)(n - done), 0, 0, 0);

        if (r <= 0)
            return;
        done += (u64)r;
    }
}

static char *put_str(char *p, const char *s)
{
    while (*s)
        *p++ = *s++;
    return p;
}

static char *put_i(char *p, i64 v)
{
    char tmp[24];
    int n = 0;
    u64 u = v < 0 ? (u64)(-v) : (u64)v;

    if (u == 0)
        tmp[n++] = '0';
    while (u != 0) {
        tmp[n++] = (char)('0' + (char)(u % 10));
        u /= 10;
    }
    if (v < 0)
        *p++ = '-';
    while (n > 0)
        *p++ = tmp[--n];
    return p;
}

static void emit(char *buf, char *p)
{
    *p++ = '\n';
    out(buf, (u64)(p - buf));
}

static void line(const char *a, i64 b, const char *c)
{
    char buf[96], *p = buf;

    p = put_str(p, a);
    if (c != 0) {
        p = put_str(p, " ");
        p = put_i(p, b);
        p = put_str(p, c);
    }
    emit(buf, p);
}

static i64 at_i(const char *s)
{
    i64 v = 0;

    while (*s >= '0' && *s <= '9')
        v = v * 10 + (*s++ - '0');
    return v;
}

static int same(const char *a, const char *b)
{
    while (*a != 0 && *a == *b) {
        a++;
        b++;
    }
    return *a == *b;
}

static void copy_path(char *path, u64 cap, const char *from)
{
    char *d = path;

    while (*from != 0 && d < path + cap - 1)
        *d++ = *from++;
    *d = 0;
}

static long open_path(const char *path, long flags)
{
    char buf[96];

    copy_path(buf, sizeof(buf), path);
    return sc(SYS_OPENAT, AT_FDCWD, (long)buf, flags, 0, 0, 0);
}

/* One read of the channel: its counts, or -1. */
static i64 adc_read(long fd, i64 *took_us)
{
    char buf[32], *p;
    i64 value, t0 = mono_us();
    long r = sc(SYS_PREAD64, fd, (long)buf, sizeof(buf) - 1, 0, 0, 0);

    *took_us = mono_us() - t0;
    if (r <= 0)
        return -1;
    buf[r < 31 ? r : 31] = 0;
    for (value = 0, p = buf; *p >= '0' && *p <= '9'; p++)
        value = value * 10 + (*p - '0');
    return value;
}

static void adc_rate(i64 ms, const char *file)
{
    long fd = open_path(file, O_RDONLY);
    i64 started, now, reads = 0, value, min_v = 0, max_v = 0, took;
    i64 min_us = 0, max_us = 0, sum_us = 0;
    char buf[160], *p;

    if (fd < 0) {
        line("open ", fd, "");
        exit_now(2);
    }
    started = mono_us();
    for (;;) {
        value = adc_read(fd, &took);
        if (value < 0) {
            line("read ", value, "");
            break;
        }
        if (reads == 0 || value < min_v)
            min_v = value;
        if (reads == 0 || value > max_v)
            max_v = value;
        if (reads == 0 || took < min_us)
            min_us = took;
        if (took > max_us)
            max_us = took;
        sum_us += took;
        reads++;
        now = mono_us();
        if (now - started >= ms * 1000)
            break;
    }
    p = buf;
    p = put_str(p, "adc reads ");
    p = put_i(p, reads);
    p = put_str(p, " value ");
    p = put_i(p, min_v);
    p = put_str(p, "..");
    p = put_i(p, max_v);
    p = put_str(p, " us/read ");
    p = put_i(p, min_us);
    *p++ = ' ';
    p = put_i(p, reads ? sum_us / reads : 0);
    *p++ = ' ';
    p = put_i(p, max_us);
    emit(buf, p);
    exit_now(0);
}

/* The channel about a thousand times a second beside the key device. */
static void watch(i64 ms, const char *device, const char *file)
{
    long adc = open_path(file, O_RDONLY), keys = open_path(device, O_RDONLY | O_NONBLOCK);
    struct linux_timespec req = {0, 500000};
    struct input_event ev;
    i64 started, now, loops = 0, value, took, last = -1;
    char buf[128], *p;

    if (adc < 0 || keys < 0) {
        line("open ", adc < 0 ? adc : keys, "");
        exit_now(2);
    }
    line("watch ", 0, "started");
    started = mono_us();
    for (;;) {
        value = adc_read(adc, &took);
        if (value < 0) {
            line("adc read ", value, "");
            break;
        }
        if (last < 0 || value - last >= 8 || last - value >= 8) {
            p = buf;
            p = put_str(p, "adc ");
            p = put_i(p, value);
            p = put_str(p, " ");
            p = put_i(p, mono_us());
            p = put_str(p, " ");
            p = put_i(p, clock_us(CLOCK_REALTIME));
            emit(buf, p);
            last = value;
        }
        for (;;) {
            long r = sc(SYS_READ, keys, (long)&ev, sizeof(ev), 0, 0, 0);

            if (r != (long)sizeof(ev))
                break;
            if (ev.type == 1) {
                i64 stamp = ev.sec * 1000000LL + ev.usec, rt = clock_us(CLOCK_REALTIME);

                p = buf;
                p = put_str(p, "ev ");
                p = put_i(p, ev.code);
                p = put_str(p, " ");
                p = put_i(p, ev.value);
                p = put_str(p, " ");
                p = put_i(p, stamp);
                p = put_str(p, " ");
                p = put_i(p, rt);
                emit(buf, p);
            }
        }
        loops++;
        now = mono_us();
        if (now - started >= ms * 1000)
            break;
        sc(SYS_CLOCK_NANOSLEEP, CLOCK_MONOTONIC, 0, (long)&req, 0, 0, 0);
    }
    p = buf;
    p = put_str(p, "watch loops ");
    p = put_i(p, loops);
    p = put_str(p, " a_second ");
    p = put_i(p, loops * 1000000 / (now - started + 1));
    emit(buf, p);
    exit_now(0);
}

void run(u64 *sp);

__attribute__((naked, used)) void _start(void)
{
    __asm__ volatile ("mov x29, xzr\n"
                      "mov x30, xzr\n"
                      "mov x0, sp\n"
                      "bl run\n");
}

void run(u64 *sp)
{
    int argc = (int)sp[0];
    char **argv = (char **)(sp + 1);
    const char *device = EVENT_PATH;
    i64 ms = 5000, started, now;
    long fd, grab = 0, one = 1, wrote = 0, inject = 0;
    struct input_event ev;
    struct linux_timespec req = {0, 1000000};

    if (argc > 1 && argv[1][0] == 'a')
        adc_rate(argc > 2 ? at_i(argv[2]) : 2000, argc > 3 ? argv[3] : ADC_CHANNEL);
    if (argc > 1 && argv[1][0] == 'W')
        watch(argc > 2 ? at_i(argv[2]) : 60000, argc > 3 ? argv[3] : EVENT_PATH,
              argc > 4 ? argv[4] : ADC_CHANNEL);
    if (argc > 1 && same(argv[1], "g"))
        grab = 1;
    if (argc > 1 + grab)
        ms = at_i(argv[1 + grab]);
    if (argc > 2 + grab)
        device = argv[2 + grab];
    if (argc > 3 + grab && argv[3 + grab][0] == 'i')
        inject = 1;

    fd = open_path(device, O_RDWR | O_NONBLOCK);
    if (fd < 0) {
        line("open ", fd, "");
        exit_now(2);
    }
    if (grab) {
        long r = sc(SYS_IOCTL, fd, (long)EVIOCGRAB, (long)&one, 0, 0, 0);

        line("grab ", r, "");
        if (r < 0)
            exit_now(3);
    }
    started = mono_us();
    for (;;) {
        long r = sc(SYS_READ, fd, (long)&ev, sizeof(ev), 0, 0, 0);

        if (r == (long)sizeof(ev)) {
            if (ev.type == 1) {
                char buf[112], *p = buf;
                i64 stamp = ev.sec * 1000000LL + ev.usec, rt = clock_us(CLOCK_REALTIME);

                p = put_str(p, "ev ");
                p = put_i(p, ev.code);
                p = put_str(p, " ");
                p = put_i(p, ev.value);
                p = put_str(p, " ");
                p = put_i(p, stamp);
                p = put_str(p, " ");
                p = put_i(p, rt);
                p = put_str(p, " ");
                p = put_i(p, rt - stamp);
                emit(buf, p);
            }
        } else if (r != -EAGAIN) {
            line("read ", r, "");
            break;
        }
        now = mono_us();
        if (now - started >= ms * 1000)
            break;
        if (inject && wrote < 2 && now - started >= 1000000 + 120000 * wrote) {
            char buf[112], *p = buf;
            long w;

            memset(&ev, 0, sizeof(ev));
            ev.type = 1;
            ev.code = 114;
            ev.value = wrote == 0 ? 1 : 0;
            w = sc(SYS_WRITE, fd, (long)&ev, sizeof(ev), 0, 0, 0);
            p = put_str(p, "wrote ");
            p = put_i(p, w);
            p = put_str(p, " mono_us ");
            p = put_i(p, now);
            p = put_str(p, " rt_us ");
            p = put_i(p, clock_us(CLOCK_REALTIME));
            emit(buf, p);
            wrote++;
        }
        if (r == -EAGAIN)
            sc(SYS_CLOCK_NANOSLEEP, CLOCK_MONOTONIC, 0, (long)&req, 0, 0, 0);
    }
    line("end ", mono_us() - started, "");
    exit_now(0);
}
