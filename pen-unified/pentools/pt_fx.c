/* pt_fx.c: the voice changer.
 *
 * A recording comes in as a WAV and goes out as a WAV with one character's
 * voice. Every character is a chain of small stages, each of which works on the
 * signal in place with only adds, multiplies, delays, biquads and slow
 * oscillators: pitch by reading the recording faster or slower, filters, ring
 * modulation, tremolo, a delay whose length moves (which bends the pitch), a
 * chorus, an echo, a reverb, noise and soft clipping. There is no FFT pitch
 * shifter here on purpose: a voice that is higher is also shorter, and for a
 * seven-second toy that is what the ear expects anyway. The last stage makes
 * every character equally loud.
 */

#include "pt.h"

#define PT_FX_N 400000 /* samples: 25 s at 16 kHz, 8 s at 48 kHz */
#define PT_DL_N 65536 /* samples of delay lines for one effect, at any rate */

static u8 g_in[2 * PT_FX_N + 1024];
static float g_a[PT_FX_N], g_b[PT_FX_N];
static float g_pool[PT_DL_N];
static int g_pool_used;
static int g_fx_fs;

typedef struct {
    double b0, b1, b2, a1, a2, x1, x2, y1, y2;
} bq_t;

enum { BQ_LP, BQ_HP, BQ_BP, BQ_NOTCH, BQ_PEAK, BQ_LSH, BQ_HSH };

static float *dl_alloc(int n)
{
    float *p;

    if (n < 1)
        n = 1;
    if (g_pool_used + n > PT_DL_N)
        n = 0;
    p = g_pool + g_pool_used;
    memset(p, 0, (u64)n * sizeof(float));
    g_pool_used += n;
    return p;
}

typedef struct {
    float *buf;
    int n, i;
} dl_t;

static void dl_init(dl_t *d, int n)
{
    d->buf = dl_alloc(n);
    d->n = n < 1 ? 1 : n;
    d->i = 0;
}

static double dl_read(const dl_t *d, double delay) /* delay in samples, may be fractional */
{
    int k;
    double fr, a, b;

    if (delay < 0.0)
        delay = 0.0;
    if (delay > (double)(d->n - 2))
        delay = (double)(d->n - 2);
    k = (int)pt_floor(delay);
    fr = delay - (double)k;
    a = d->buf[(d->i - k + 2 * d->n) % d->n];
    b = d->buf[(d->i - k - 1 + 2 * d->n) % d->n];
    return a + (b - a) * fr;
}

static void dl_write(dl_t *d, double v)
{
    d->buf[d->i] = (float)v;
    d->i = (d->i + 1) % d->n;
}

/* Robert Bristow-Johnson's cookbook biquads. */
static void bq_set(bq_t *q, int type, double fs, double fc, double qv, double gdb)
{
    double w, cw, sw, al, A, sA, b0, b1, b2, a0, a1, a2;

    if (fc < 10.0)
        fc = 10.0;
    if (fc > fs * 0.45)
        fc = fs * 0.45;
    if (qv < 0.1)
        qv = 0.1;
    w = 2.0 * PT_PI * fc / fs;
    cw = pt_cos(w);
    sw = pt_sin(w);
    al = sw / (2.0 * qv);
    A = pt_exp(gdb * 0.05756274648448217627);
    sA = pt_sqrt(A);
    a1 = -2.0 * cw;
    switch (type) {
    default:
    case BQ_LP:
        b0 = (1.0 - cw) * 0.5;
        b1 = 1.0 - cw;
        b2 = (1.0 - cw) * 0.5;
        a0 = 1.0 + al;
        a2 = 1.0 - al;
        break;
    case BQ_HP:
        b0 = (1.0 + cw) * 0.5;
        b1 = -(1.0 + cw);
        b2 = (1.0 + cw) * 0.5;
        a0 = 1.0 + al;
        a2 = 1.0 - al;
        break;
    case BQ_BP:
        b0 = al;
        b1 = 0.0;
        b2 = -al;
        a0 = 1.0 + al;
        a2 = 1.0 - al;
        break;
    case BQ_NOTCH:
        b0 = 1.0;
        b1 = -2.0 * cw;
        b2 = 1.0;
        a0 = 1.0 + al;
        a2 = 1.0 - al;
        break;
    case BQ_PEAK:
        b0 = 1.0 + al * A;
        b1 = -2.0 * cw;
        b2 = 1.0 - al * A;
        a0 = 1.0 + al / A;
        a2 = 1.0 - al / A;
        break;
    case BQ_LSH:
        b0 = A * ((A + 1.0) - (A - 1.0) * cw + 2.0 * sA * al);
        b1 = 2.0 * A * ((A - 1.0) - (A + 1.0) * cw);
        b2 = A * ((A + 1.0) - (A - 1.0) * cw - 2.0 * sA * al);
        a0 = (A + 1.0) + (A - 1.0) * cw + 2.0 * sA * al;
        a1 = -2.0 * ((A - 1.0) + (A + 1.0) * cw);
        a2 = (A + 1.0) + (A - 1.0) * cw - 2.0 * sA * al;
        break;
    case BQ_HSH:
        b0 = A * ((A + 1.0) + (A - 1.0) * cw + 2.0 * sA * al);
        b1 = -2.0 * A * ((A - 1.0) + (A + 1.0) * cw);
        b2 = A * ((A + 1.0) + (A - 1.0) * cw - 2.0 * sA * al);
        a0 = (A + 1.0) - (A - 1.0) * cw + 2.0 * sA * al;
        a1 = 2.0 * ((A - 1.0) - (A + 1.0) * cw);
        a2 = (A + 1.0) + (A - 1.0) * cw - 2.0 * sA * al;
        break;
    }
    q->b0 = b0 / a0;
    q->b1 = b1 / a0;
    q->b2 = b2 / a0;
    q->a1 = a1 / a0;
    q->a2 = a2 / a0;
}

static double bq_run(bq_t *q, double x)
{
    double y = q->b0 * x + q->b1 * q->x1 + q->b2 * q->x2 - q->a1 * q->y1 - q->a2 * q->y2;

    q->x2 = q->x1;
    q->x1 = x;
    q->y2 = q->y1;
    q->y1 = y;
    return y;
}

static void st_bq(float *x, int n, int type, double fc, double q, double gdb)
{
    bq_t bq;

    memset(&bq, 0, sizeof(bq));
    bq_set(&bq, type, (double)g_fx_fs, fc, q, gdb);
    for (int i = 0; i < n; i++)
        x[i] = (float)bq_run(&bq, x[i]);
}

/* A low-pass whose cut-off swings between fc - depth and fc + depth. */
static void st_bq_sweep(float *x, int n, int type, double fc, double depth, double rate, double q)
{
    bq_t bq;
    double ph = 0.0, step = rate / (double)g_fx_fs;

    memset(&bq, 0, sizeof(bq));
    for (int i = 0; i < n; i++) {
        if ((i & 31) == 0)
            bq_set(&bq, type, (double)g_fx_fs, fc + depth * pt_sin(2.0 * PT_PI * ph), q, 0.0);
        ph += step;
        x[i] = (float)bq_run(&bq, x[i]);
    }
}

static void st_gain(float *x, int n, double g)
{
    for (int i = 0; i < n; i++)
        x[i] = (float)((double)x[i] * g);
}

static void st_ring(float *x, int n, double fcar, double mix)
{
    double ph = 0.0, step = fcar / (double)g_fx_fs;

    for (int i = 0; i < n; i++) {
        double c = pt_sin(2.0 * PT_PI * ph);

        ph += step;
        if (ph >= 1.0)
            ph -= 1.0;
        x[i] = (float)((double)x[i] * (1.0 - mix + mix * c));
    }
}

static void st_tremolo(float *x, int n, double rate, double depth)
{
    double ph = 0.0, step = rate / (double)g_fx_fs;

    for (int i = 0; i < n; i++) {
        double m = 1.0 - depth * 0.5 * (1.0 - pt_sin(2.0 * PT_PI * ph));

        ph += step;
        if (ph >= 1.0)
            ph -= 1.0;
        x[i] = (float)((double)x[i] * m);
    }
}

/* drive 1 is almost straight; more of it squares the tops off. */
static void st_drive(float *x, int n, double drive)
{
    for (int i = 0; i < n; i++)
        x[i] = (float)pt_tanh((double)x[i] * drive);
}

static void st_crush(float *x, int n, int bits, int div)
{
    double levels = pt_exp((double)bits * 0.69314718055994530942);
    double held = 0.0;

    if (div < 1)
        div = 1;
    for (int i = 0; i < n; i++) {
        if (i % div == 0)
            held = pt_floor((double)x[i] * levels + 0.5) / levels;
        x[i] = (float)held;
    }
}

static u32 g_noise_seed = 912367u;

static double noise(void)
{
    g_noise_seed ^= g_noise_seed << 13;
    g_noise_seed ^= g_noise_seed >> 17;
    g_noise_seed ^= g_noise_seed << 5;
    return (double)(g_noise_seed >> 8) / 8388608.0 - 1.0;
}

static void st_reverse(float *x, int n)
{
    for (int i = 0, j = n - 1; i < j; i++, j--) {
        float t = x[i];
        x[i] = x[j];
        x[j] = t;
    }
}

/* Reads the recording at another speed: ratio 1.5 is a fifth up and a fifth
 * shorter. Four points of Catmull-Rom between the samples keep it smooth. */
static int st_pitch(const float *in, int n, double ratio, float *out)
{
    int i, m = (int)((double)n / ratio);
    double pos = 0.0, step = ratio;

    if (m > PT_FX_N)
        m = PT_FX_N;
    for (i = 0; i < m; i++, pos += step) {
        int k = (int)pt_floor(pos), k1;
        double fr, xm1, x0, x1, x2, a, b;

        if (k > n - 2)
            break;
        fr = pos - (double)k;
        k1 = k > 0 ? k - 1 : 0;
        xm1 = in[k1];
        x0 = in[k];
        x1 = in[k + 1];
        k1 = k + 2 < n ? k + 2 : n - 1;
        x2 = in[k1];
        a = 2.0 * xm1 - 5.0 * x0 + 4.0 * x1 - x2;
        b = 3.0 * (x0 - x1) + x2 - xm1;
        out[i] = (float)(x0 + 0.5 * fr * (x1 - xm1 + fr * (a + fr * b)));
    }
    return i;
}

/* A delay whose length is base + depth * sin: the sound slides up and down in
 * pitch without changing its length. This is the vibrato and the drunk voice. */
static void st_wobble(float *x, int n, double base_ms, double depth_ms, double rate, int random_walk,
                      double level)
{
    dl_t d;
    double ph = 0.37, step = rate / (double)g_fx_fs, cur = 0.0, target = 0.0, next = 0.0, t, k;

    dl_init(&d, (int)((base_ms + depth_ms + 4.0) * (double)g_fx_fs / 1000.0) + 4);
    k = 1.0 - pt_exp(-1.0 / (0.10 * (double)g_fx_fs));
    for (int i = 0; i < n; i++) {
        double delay;

        t = (double)i / (double)g_fx_fs;
        if (random_walk) {
            if (t >= next) {
                target = noise() * depth_ms;
                next = t + 0.22 + 0.3 * (noise() + 1.0) * 0.5;
            }
            cur += k * (target - cur);
            delay = base_ms + cur;
        } else {
            delay = base_ms + depth_ms * pt_sin(2.0 * PT_PI * ph);
            ph += step;
        }
        dl_write(&d, (double)x[i]);
        x[i] = (float)(dl_read(&d, delay * (double)g_fx_fs / 1000.0) * level);
    }
}

/* Several delays moving slowly and out of step: one voice becomes a section. */
static void st_chorus(float *x, int n, int voices, double depth_ms, double rate, double mix)
{
    static dl_t d[6];
    double base = depth_ms + 6.0, v;

    if (voices > 6)
        voices = 6;
    if (voices < 1)
        voices = 1;
    for (int k = 0; k < voices; k++) {
        dl_init(&d[k], (int)((base + depth_ms + 4.0) * (double)g_fx_fs / 1000.0) + 4);
        for (int i = 0; i < d[k].n; i++)
            d[k].buf[i] = 0.0f;
    }
    for (int i = 0; i < n; i++) {
        double t = (double)i / (double)g_fx_fs, wet = 0.0;

        for (int k = 0; k < voices; k++) {
            double ph = rate * (1.0 + 0.31 * (double)k) * t + 0.21 * (double)k;

            dl_write(&d[k], (double)x[i]);
            wet += dl_read(&d[k], (base + depth_ms * pt_sin(2.0 * PT_PI * ph)) * (double)g_fx_fs / 1000.0);
        }
        v = (double)x[i] * (1.0 - mix) + wet / (double)voices * mix;
        x[i] = (float)v;
    }
}

/* Echo and valley: taps come back with a little of themselves each time. */
static void st_echo(float *x, int n, double delay_ms, double fb, double mix)
{
    dl_t d;
    double v;

    dl_init(&d, (int)(delay_ms * (double)g_fx_fs / 1000.0) + 4);
    for (int i = 0; i < n; i++) {
        double tap = dl_read(&d, (double)d.n - 2.0);

        v = (double)x[i] + mix * tap;
        dl_write(&d, (double)x[i] + fb * tap);
        x[i] = (float)v;
    }
}

/* Freeverb's shape: eight combs with a damper, then four all-passes. */
static void st_reverb(float *x, int n, double room, double damp, double wet)
{
    static const int COMB[8] = { 1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617 };
    static const int AP[4] = { 556, 441, 341, 225 };
    dl_t comb[8], all[4];
    float lp[8];
    double scale = (double)g_fx_fs / 44100.0, r = 0.7 + room * 0.28;

    memset(lp, 0, sizeof(lp));
    for (int k = 0; k < 8; k++)
        dl_init(&comb[k], (int)((double)COMB[k] * scale) + 1);
    for (int k = 0; k < 4; k++)
        dl_init(&all[k], (int)((double)AP[k] * scale) + 1);
    for (int i = 0; i < n; i++) {
        double in = (double)x[i] * 0.015, acc = 0.0, out;

        for (int k = 0; k < 8; k++) {
            double y = (double)comb[k].buf[comb[k].i];

            lp[k] = (float)((double)lp[k] + damp * (y - (double)lp[k]));
            comb[k].buf[comb[k].i] = (float)(in + (double)lp[k] * r);
            comb[k].i = (comb[k].i + 1) % comb[k].n;
            acc += y;
        }
        out = acc;
        for (int k = 0; k < 4; k++) {
            double y = (double)all[k].buf[all[k].i];

            all[k].buf[all[k].i] = (float)(out + 0.5 * y);
            all[k].i = (all[k].i + 1) % all[k].n;
            out = y - out;
        }
        x[i] = (float)((double)x[i] * (1.0 - wet) + out * wet * 1.3);
    }
}

/* Short rising blips, the bubbles of the underwater voice. */
static void st_bubbles(float *x, int n, double per_s, double level)
{
    double next = 0.3, ph = 0.0, bph = 0.0;

    for (int i = 0; i < n; i++) {
        double t = (double)i / (double)g_fx_fs, f, env;

        if (t >= next) {
            next = t + 1.0 / per_s * (0.5 + noise() + 0.5);
            ph = 1.0; /* a bubble starts: 70 ms of tone rising 900 Hz */
            bph = 0.0;
        }
        if (ph > 0.0) {
            f = 600.0 + 900.0 * (1.0 - ph);
            env = ph > 0.8 ? (1.0 - ph) / 0.2 : ph / 0.8;
            bph += f / (double)g_fx_fs;
            x[i] = (float)((double)x[i] + level * env * pt_sin(2.0 * PT_PI * bph));
            ph -= 1.0 / (0.07 * (double)g_fx_fs);
        }
    }
}

/* Brief holes in the sound, the hiccups of the drunk voice. */
static void st_hiccups(float *x, int n, double per_s)
{
    double next = 0.9;
    int left = 0;

    for (int i = 0; i < n; i++) {
        double t = (double)i / (double)g_fx_fs;

        if (t >= next) {
            next = t + 1.0 / per_s * (0.6 + noise() * 0.4 + 0.4);
            left = (int)(0.055 * (double)g_fx_fs);
        }
        if (left > 0) {
            left--;
            x[i] = 0.0f;
        }
    }
}

/* Noise that follows the loudness of the voice, band-passed: a breath under it. */
static void st_breath(float *x, int n, double level)
{
    bq_t bp, env_lp;
    double env = 0.0;

    memset(&bp, 0, sizeof(bp));
    memset(&env_lp, 0, sizeof(env_lp));
    bq_set(&bp, BQ_BP, (double)g_fx_fs, 3200.0, 1.2, 0.0);
    bq_set(&env_lp, BQ_LP, (double)g_fx_fs, 12.0, 0.7, 0.0);
    for (int i = 0; i < n; i++) {
        env = bq_run(&env_lp, pt_fabs((double)x[i]) * 3.0);
        x[i] = (float)((double)x[i] + level * env * bq_run(&bp, noise()));
    }
}

/* Clicks and hiss, an old line. */
static void st_crackle(float *x, int n, double level)
{
    double next = 0.2;

    for (int i = 0; i < n; i++) {
        double t = (double)i / (double)g_fx_fs;

        if (t >= next) {
            next = t + 0.05 + (noise() + 1.0) * 0.35;
            x[i] = (float)((double)x[i] + noise() * level * 4.0);
        }
        x[i] = (float)((double)x[i] + noise() * level * 0.25);
    }
}

static int fx_chain(const char *name, float *x, int n, float *tmp);

/* Every character ends at the same loudness: RMS 0.10 unless that would clip. */
static void st_normalize(float *x, int n)
{
    double sum = 0.0, peak = 0.0, g;

    for (int i = 0; i < n; i++) {
        sum += (double)x[i] * (double)x[i];
        if (pt_fabs((double)x[i]) > peak)
            peak = pt_fabs((double)x[i]);
    }
    if (sum <= 0.0 || peak <= 0.0)
        return;
    g = 0.10 / pt_sqrt(sum / (double)n);
    if (g * peak > 0.92)
        g = 0.92 / peak;
    st_gain(x, n, g);
}

static u16 le16(const u8 *p)
{
    return (u16)((u16)p[0] | ((u16)p[1] << 8));
}

static u32 le32(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

static void put32(u8 *p, u32 v)
{
    p[0] = (u8)v;
    p[1] = (u8)(v >> 8);
    p[2] = (u8)(v >> 16);
    p[3] = (u8)(v >> 24);
}

/* The twelve characters, each a chain. fs is the recording's rate. */
static int fx_chain(const char *name, float *x, int n, float *tmp)
{
    int m;

    if (arg_streq(name, "original"))
        return n;
    if (arg_streq(name, "squirrel")) { /* high and quick */
        m = st_pitch(x, n, 1.62, tmp);
        memcpy(x, tmp, (u64)m * sizeof(float));
        st_bq(x, m, BQ_HP, 500.0, 0.7, 0.0);
        st_drive(x, m, 1.3);
        return m;
    }
    if (arg_streq(name, "beast")) { /* low, long vowels, a cave around it */
        m = st_pitch(x, n, 0.58, tmp);
        memcpy(x, tmp, (u64)m * sizeof(float));
        st_bq(x, m, BQ_LP, 1900.0, 0.7, 0.0);
        st_drive(x, m, 1.6);
        st_wobble(x, m, 20.0, 1.2, 2.1, 0, 1.0);
        st_reverb(x, m, 0.82, 0.3, 0.33);
        return m;
    }
    if (arg_streq(name, "robot")) { /* metal, a tremble, no breath left */
        st_bq(x, n, BQ_HP, 250.0, 0.7, 0.0);
        st_bq(x, n, BQ_BP, 1400.0, 0.9, 0.0);
        st_ring(x, n, 36.0, 1.0);
        st_ring(x, n, 137.0, 0.45);
        st_tremolo(x, n, 7.0, 0.45);
        st_crush(x, n, 6, 2);
        st_drive(x, n, 2.2);
        return n;
    }
    if (arg_streq(name, "phone")) { /* the band of an old handset, with the line */
        st_bq(x, n, BQ_HP, 450.0, 0.7, 0.0);
        st_bq(x, n, BQ_LP, 2700.0, 0.7, 0.0);
        st_bq(x, n, BQ_PEAK, 1500.0, 1.0, 5.0);
        st_crush(x, n, 8, 1);
        st_drive(x, n, 2.4);
        st_crackle(x, n, 0.012);
        st_tremolo(x, n, 0.7, 0.25);
        return n;
    }
    if (arg_streq(name, "alien")) { /* sliding, buzzing, from far away */
        m = st_pitch(x, n, 1.22, tmp);
        memcpy(x, tmp, (u64)m * sizeof(float));
        st_wobble(x, m, 12.0, 4.5, 8.5, 0, 1.0);
        st_ring(x, m, 190.0, 0.5);
        st_bq(x, m, BQ_BP, 1600.0, 0.8, 0.0);
        st_echo(x, m, 92.0, 0.32, 0.35);
        return m;
    }
    if (arg_streq(name, "drunk")) { /* the voice slides and trips */
        st_bq(x, n, BQ_LP, 2600.0, 0.7, 0.0);
        st_wobble(x, n, 60.0, 34.0, 0.4, 1, 1.0);
        st_hiccups(x, n, 0.9);
        st_drive(x, n, 1.3);
        return n;
    }
    if (arg_streq(name, "choir")) { /* one voice, many throats, a hall */
        st_chorus(x, n, 5, 14.0, 0.42, 0.85);
        st_bq(x, n, BQ_PEAK, 2800.0, 1.1, 3.5);
        st_reverb(x, n, 0.9, 0.25, 0.4);
        return n;
    }
    if (arg_streq(name, "underwater")) { /* muffled, swinging, with bubbles */
        m = st_pitch(x, n, 0.86, tmp);
        memcpy(x, tmp, (u64)m * sizeof(float));
        st_bq_sweep(x, m, BQ_LP, 900.0, 480.0, 0.31, 2.6);
        st_tremolo(x, m, 1.3, 0.4);
        st_bubbles(x, m, 1.6, 0.10);
        st_reverb(x, m, 0.6, 0.6, 0.22);
        return m;
    }
    if (arg_streq(name, "valley")) { /* small and bright, the mountain answers */
        m = st_pitch(x, n, 1.28, tmp);
        memcpy(x, tmp, (u64)m * sizeof(float));
        st_bq(x, m, BQ_HP, 350.0, 0.7, 0.0);
        st_chorus(x, m, 3, 5.0, 0.9, 0.4);
        st_echo(x, m, 175.0, 0.42, 0.5);
        st_echo(x, m, 263.0, 0.3, 0.3);
        return m;
    }
    if (arg_streq(name, "ghost")) { /* a breath that used to be words */
        m = st_pitch(x, n, 0.78, tmp);
        memcpy(x, tmp, (u64)m * sizeof(float));
        st_bq(x, m, BQ_HP, 320.0, 0.7, 0.0);
        st_bq(x, m, BQ_LP, 3600.0, 0.7, 0.0);
        st_tremolo(x, m, 3.6, 0.6);
        st_breath(x, m, 0.22);
        st_reverb(x, m, 1.0, 0.2, 0.55);
        return m;
    }
    if (arg_streq(name, "reverse")) { /* said backwards */
        st_reverse(x, n);
        st_reverb(x, n, 0.7, 0.4, 0.22);
        return n;
    }
    if (arg_streq(name, "duck")) { /* a squeeze toy with a beak */
        m = st_pitch(x, n, 1.42, tmp);
        memcpy(x, tmp, (u64)m * sizeof(float));
        st_bq(x, m, BQ_BP, 1150.0, 5.0, 0.0);
        st_bq(x, m, BQ_BP, 2350.0, 6.0, 0.0);
        st_drive(x, m, 3.2);
        st_tremolo(x, m, 13.0, 0.4);
        return m;
    }
    return -1;
}

int fx_list(void)
{
    const char *list = "{\"effects\":[\"original\",\"squirrel\",\"beast\",\"robot\",\"phone\","
                       "\"alien\",\"drunk\",\"choir\",\"underwater\",\"valley\",\"ghost\","
                       "\"reverse\",\"duck\"]}\n";

    io_put(list, strlen(list));
    io_flush();
    return 0;
}

int fx_run(const char *name)
{
    const char *raw = arg_str("raw", "0");
    u64 nb, sz = 0;
    int n = 0, m, ch = 1, bits = 16, off = -1, pos = 12, hdr;
    double rate = arg_num("r", PT_AN_FS);

    nb = io_all(g_in, (u64)sizeof(g_in) - 1);
    if (nb >= 46 && memcmp(g_in, "RIFF", 4) == 0 && memcmp(g_in + 8, "WAVE", 4) == 0) {
        /* A WAV: walk its chunks, each padded to an even size. */
        while (pos + 8 <= (int)nb) {
            sz = le32(g_in + pos + 4);

            if (memcmp(g_in + pos, "fmt ", 4) == 0 && pos + 24 <= (int)nb) {
                ch = (int)le16(g_in + pos + 10);
                rate = (double)le32(g_in + pos + 12);
                bits = (int)le16(g_in + pos + 22);
            } else if (memcmp(g_in + pos, "data", 4) == 0) {
                off = pos + 8;
                if (sz == 0 || sz == 0xffffffffu) /* to the end of the file */
                    sz = (u32)(nb - (u64)off);
                break;
            }
            pos += 8 + (int)sz + ((int)sz & 1);
        }
        if (off < 0 || bits != 16 || ch < 1 || ch > 2)
            return 3;
        n = (int)((u64)sz / (u64)(2 * ch));
    } else {
        /* not a WAV: raw S16 LE mono at r */
        ch = 1;
        n = (int)(nb / 2);
        off = 0;
    }
    if (n > PT_FX_N)
        n = PT_FX_N;
    for (int i = 0; i < n; i++) {
        double v = (double)(i16)le16(g_in + off + (u64)i * 2) / 32768.0;

        if (ch == 2)
            v = 0.5 * (v + (double)(i16)le16(g_in + off + (u64)i * 4 + 2) / 32768.0);
        g_a[i] = (float)v;
    }
    if (n < 32)
        return 3;
    if (rate < 4000.0 || rate > 48000.0)
        rate = (double)PT_AN_FS;
    g_fx_fs = (int)rate;
    g_pool_used = 0;
    m = fx_chain(name, g_a, n, g_b);
    if (m < 0)
        return 2;
    st_normalize(g_a, m);
    hdr = raw[0] == '1' ? 0 : 44;
    if (hdr) {
        u8 h[44];
        u32 bytes = (u32)m * 2u, sr = (u32)rate;

        /* RIFF, the size, WAVE, fmt and its 16 bytes, data and its size. */
        memcpy(h, "RIFF\0\0\0\0WAVEfmt \020\0\0\0", 20);
        put32(h + 4, bytes + 36);
        h[20] = 1; /* PCM */
        h[22] = 1; /* mono */
        put32(h + 24, sr);
        put32(h + 28, sr * 2);
        h[32] = 2; /* bytes in a frame */
        h[34] = 16; /* bits */
        memcpy(h + 36, "data", 4);
        put32(h + 40, bytes);
        io_put(h, 44);
    }
    for (int i = 0; i < m; i++)
        io_samp((double)g_a[i]);
    io_flush();
    return 0;
}
