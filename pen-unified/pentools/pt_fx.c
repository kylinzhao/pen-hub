/* pt_fx.c: the voice changer.
 *
 * A recording comes in as a WAV and goes out as a WAV with one character's
 * voice. Every character (docs/research/plays/voicefx.md) is a chain of small
 * stages, each of which works on the signal in place with only adds,
 * multiplies, delays, biquads and slow oscillators: pitch by reading the
 * recording faster or slower, filters, ring modulation, tremolo, a delay whose
 * length moves (which bends the pitch), a chorus, combs, a hall, noise and a
 * soft bend. There is no FFT pitch shifter here on purpose: a voice that is
 * higher is also shorter, and for a seven-second toy that is what the ear
 * expects anyway. The last stage makes every character equally loud.
 *
 * level and info read a recording the page's helper asks about while it is
 * still being made.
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
#define PT_SETS 13
static float g_c[PT_FX_N];

static double fs_of(void)
{
    return (double)g_fx_fs;
}

/* The recording read at a fractional position: four points of Catmull-Rom. */
static double cr(const float *in, int n, double pos)
{
    int k = (int)pt_floor(pos), k1 = k > 0 ? k - 1 : 0;
    double fr = pos - (double)k, xm1 = in[k1], x0 = in[k], x1 = in[k + 1], x2, a, b;

    k1 = k + 2 < n ? k + 2 : n - 1;
    x2 = in[k1];
    a = 2.0 * xm1 - 5.0 * x0 + 4.0 * x1 - x2;
    b = 3.0 * (x0 - x1) + x2 - xm1;
    return x0 + 0.5 * fr * (x1 - xm1 + fr * (a + fr * b));
}

/* Reads the recording at a speed that sways, base (1 + a1 sin 2pi f1 t + a2 sin(2pi f2 t + ph0)),
 * so the pitch sways and the length stays about the same. */
static int st_pitch_sway(const float *in, int n, double base, double a1, double f1, double a2, double f2,
                         double ph0, float *out)
{
    int i, m = (int)((double)n / base);
    double pos = 0.0;

    if (m > PT_FX_N)
        m = PT_FX_N;
    for (i = 0; i < m; i++) {
        double t = (double)i / fs_of();

        if (pos > (double)(n - 3))
            break;
        out[i] = (float)cr(in, n, pos);
        pos += base * (1.0 + a1 * pt_sin(2.0 * PT_PI * f1 * t) + a2 * pt_sin(2.0 * PT_PI * f2 * t + ph0));
    }
    return i;
}

/* Ring modulation by a carrier that swings: fcar +- depth Hz, rate times a second. */
static void st_ring_sweep(float *x, int n, double fcar, double depth, double rate, double mix)
{
    double ph = 0.0;

    for (int i = 0; i < n; i++) {
        double t = (double)i / fs_of();

        ph += (fcar + depth * pt_sin(2.0 * PT_PI * rate * t)) / fs_of();
        if (ph >= 1.0)
            ph -= 1.0;
        x[i] = (float)((double)x[i] * (1.0 - mix + mix * pt_sin(2.0 * PT_PI * ph)));
    }
}

/* Tremolo whose dips are squared off when shape is under 1: a duck's flutter. */
static void st_tremolo_shape(float *x, int n, double rate, double depth, double shape)
{
    double ph = 0.0, step = rate / fs_of();

    for (int i = 0; i < n; i++) {
        double s = 0.5 * (1.0 + pt_sin(2.0 * PT_PI * ph));

        ph += step;
        if (ph >= 1.0)
            ph -= 1.0;
        s = pt_exp(shape * pt_log(s > 1e-12 ? s : 1e-12));
        x[i] = (float)((double)x[i] * (1.0 - depth + depth * s));
    }
}

static void st_fade_in(float *x, int n, double ms)
{
    int len = (int)(ms * fs_of() / 1000.0);

    if (len > n)
        len = n;
    for (int i = 0; i < len; i++)
        x[i] = (float)((double)x[i] * (double)i / (double)len);
}

/* A comb: the sound comes back after delay_ms with a share (fb) of itself each
 * time, damped by a low-pass inside the loop; mix is how loud the returns are.
 * With no feedback it is one echo. */
static void st_comb(float *x, int n, double delay_ms, double fb, double mix, double lp_hz)
{
    dl_t d;
    double lp = 0.0, k = lp_hz > 0.0 ? 1.0 - pt_exp(-2.0 * PT_PI * lp_hz / fs_of()) : 1.0, v;

    dl_init(&d, (int)(delay_ms * fs_of() / 1000.0) + 4);
    for (int i = 0; i < n; i++) {
        double tap = dl_read(&d, delay_ms * fs_of() / 1000.0);

        lp += k * (tap - lp);
        v = (double)x[i] + mix * tap;
        dl_write(&d, (double)x[i] + fb * lp);
        x[i] = (float)v;
    }
}

/* A hall: three combs of different lengths, then two all-passes, Freeverb's shape. */
static void st_hall(float *x, int n, double ms1, double ms2, double ms3, double fb, double mix, double lp_hz)
{
    double lengths[3], lp[3] = { 0.0, 0.0, 0.0 };
    dl_t c[3], ap;
    double k = 1.0 - pt_exp(-2.0 * PT_PI * lp_hz / fs_of()), v;

    lengths[0] = ms1;
    lengths[1] = ms2;
    lengths[2] = ms3;
    for (int j = 0; j < 3; j++)
        dl_init(&c[j], (int)(lengths[j] * fs_of() / 1000.0) + 4);
    dl_init(&ap, (int)(7.0 * fs_of() / 1000.0) + 2);
    for (int i = 0; i < n; i++) {
        double wet = 0.0, out, bufout;

        for (int j = 0; j < 3; j++) {
            double tap = dl_read(&c[j], lengths[j] * fs_of() / 1000.0);

            lp[j] += k * (tap - lp[j]);
            dl_write(&c[j], (double)x[i] + fb * lp[j]);
            wet += tap;
        }
        out = wet / 3.0;
        bufout = dl_read(&ap, 7.0 * fs_of() / 1000.0);
        dl_write(&ap, out + 0.5 * bufout);
        out = bufout - out;
        v = (double)x[i] * (1.0 - mix) + out * mix * 1.6;
        x[i] = (float)v;
    }
}

/* A rising blip at a fixed time: a bubble of the underwater voice. */
static void st_bubble(float *x, int n, double at_s, double dur_ms, double f0, double f1, double level)
{
    double bph = 0.0;
    int i0 = (int)(at_s * fs_of()), len = (int)(dur_ms * fs_of() / 1000.0);

    for (int i = 0; i < len && i0 + i < n; i++) {
        double u = (double)i / (double)len, f = f0 + (f1 - f0) * u;
        double env = u < 0.8 ? u / 0.8 : (1.0 - u) / 0.2;

        bph += f / fs_of();
        x[i0 + i] = (float)((double)x[i0 + i] + level * env * pt_sin(2.0 * PT_PI * bph));
    }
}

/* What is left of an envelope follower's memory after one sample, for a time constant. */
static double env_k(double ms)
{
    return 1.0 - pt_exp(-1000.0 / (ms * fs_of()));
}

/* A soft gate: what is louder than thresh passes, the rest drops to floor_gain. */
static void st_gate(float *x, int n, double thresh, double floor_gain, double rel_ms)
{
    double env = 0.0, gain = 1.0, ka = env_k(10.0), kr = env_k(rel_ms), want;

    for (int i = 0; i < n; i++) {
        env += ka * (pt_fabs((double)x[i]) - env);
        want = env > thresh ? 1.0 : floor_gain;
        gain += (want > gain ? ka : kr) * (want - gain);
        x[i] = (float)((double)x[i] * gain);
    }
}

/* A breath under the voice: high-passed noise that follows its loudness. */
static void st_whisper(float *x, int n, double hp_hz, double gain, double tau_ms)
{
    bq_t hp;
    double env = 0.0, k = env_k(tau_ms);

    memset(&hp, 0, sizeof(hp));
    bq_set(&hp, BQ_HP, fs_of(), hp_hz, 0.7, 0.0);
    for (int i = 0; i < n; i++) {
        env += k * (pt_fabs((double)x[i]) * 3.0 - env);
        x[i] = (float)((double)x[i] + gain * env * bq_run(&hp, noise()));
    }
}

/* Clicks and hiss, an old line: per_s clicks of amp, and a bed of hiss. */
static void st_crackle(float *x, int n, double per_s, double amp, double hiss)
{
    double next = 0.2;

    for (int i = 0; i < n; i++) {
        double t = (double)i / fs_of();

        if (t >= next) {
            int j;

            next = t + 1.0 / per_s * (0.6 + 0.4 * (noise() + 1.0) * 0.5);
            for (j = 0; j < 30 && i + j < n; j++) /* one to two milliseconds */
                x[i + j] = (float)((double)x[i + j] + noise() * amp * (1.0 - (double)j / 30.0));
        }
        x[i] = (float)((double)x[i] + noise() * hiss);
    }
}

/* A low sine that follows the loudness: the rumble under the golem. */
static void st_rumble(float *x, int n, double hz, double level, double tau_ms)
{
    double ph = 0.0, env = 0.0, k = env_k(tau_ms);

    for (int i = 0; i < n; i++) {
        env += k * (pt_fabs((double)x[i]) - env);
        ph += hz / fs_of();
        if (ph >= 1.0)
            ph -= 1.0;
        x[i] = (float)((double)x[i] + level * env * 3.0 * pt_sin(2.0 * PT_PI * ph));
    }
}

/* Every voice ends at the same loudness: RMS 3000 of 32767, and a peak no
 * higher than 0.9 of full scale. The clip is in memory, so the loudness is
 * measured first and one gain is applied. */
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
    g = (3000.0 / 32767.0) / pt_sqrt(sum / (double)n);
    if (g * peak > 0.9)
        g = 0.9 / peak;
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

/* The take: all of stdin into g_a as floats, mono. The sizes in a WAV's header
 * are not trusted (arecord writes the real ones only when it is closed): the
 * data runs to the end of the file. Without a RIFF header the input is raw
 * S16 LE mono at r=. Returns the count, or -1 when it is no 16-bit WAV. */
static int read_wav(double *rate)
{
    u64 nb, sz = 0;
    int n, ch = 1, bits = 16, off = 0, pos = 12;

    nb = io_all(g_in, (u64)sizeof(g_in) - 1);
    *rate = arg_num("r", (double)PT_AN_FS);
    if (nb >= 46 && memcmp(g_in, "RIFF", 4) == 0 && memcmp(g_in + 8, "WAVE", 4) == 0) {
        off = -1;
        while (pos + 8 <= (int)nb) {
            sz = le32(g_in + pos + 4);
            if (memcmp(g_in + pos, "fmt ", 4) == 0 && pos + 24 <= (int)nb) {
                ch = (int)le16(g_in + pos + 10);
                *rate = (double)le32(g_in + pos + 12);
                bits = (int)le16(g_in + pos + 22);
            } else if (memcmp(g_in + pos, "data", 4) == 0) {
                off = pos + 8;
                break; /* and on to the end of the file, whatever the header says */
            }
            pos += 8 + (int)sz + ((int)sz & 1);
        }
        if (off < 0 || bits != 16 || ch < 1 || ch > 2)
            return -1;
    }
    n = (int)((nb - (u64)off) / (u64)(2 * ch));
    if (n > PT_FX_N)
        n = PT_FX_N;
    for (int i = 0; i < n; i++) {
        double v = (double)(i16)le16(g_in + off + (u64)i * 2 * (u64)ch) / 32768.0;

        if (ch == 2)
            v = 0.5 * (v + (double)(i16)le16(g_in + off + (u64)i * 4 + 2) / 32768.0);
        g_a[i] = (float)v;
    }
    return n;
}

/* g_a as a WAV (or raw PCM) on stdout. */
static void write_wav(int n, double rate, int raw)
{
    u8 h[44];
    u32 bytes = (u32)n * 2u, sr = (u32)rate;

    if (!raw) {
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
    for (int i = 0; i < n; i++)
        io_samp((double)g_a[i]);
    io_flush();
}

/* The thirteen characters, in the order of the page (contract 5). */
static const char *const VOICES[PT_SETS] = { "original", "squeak", "duck",  "alien", "robot",
                                             "choir",    "echo",   "ghost", "water", "drunk",
                                             "phone",    "reverse", "deep" };

/* "1".."13" or a name; -1 when it is neither. */
static int voice_id(const char *s)
{
    if (s[0] >= '1' && s[0] <= '9' && s[1] == 0)
        return s[0] - '0';
    if (s[0] == '1' && s[1] >= '0' && s[1] <= '3' && s[2] == 0)
        return 10 + (s[1] - '0');
    for (int i = 0; i < PT_SETS; i++)
        if (arg_streq(s, VOICES[i]))
            return i + 1;
    return -1;
}

static int g_count; /* samples of the take */

/* The take read at another speed: ratio 1.45 is high and short, 0.62 low and long. */
static int shifted(double ratio)
{
    int m = st_pitch(g_a, g_count, ratio, g_b);

    memcpy(g_a, g_b, (u64)m * sizeof(float));
    return m;
}

/* g_a = wa * g_a + wc * g_c, over n samples. */
static void blend(int n, double wa, double wc)
{
    for (int i = 0; i < n; i++)
        g_a[i] = (float)(wa * (double)g_a[i] + wc * (double)g_c[i]);
}

/* One character's chain on the take in g_a (docs/research/plays/voicefx.md,
 * 4.2). g_b and g_c are scratch. Returns the new length, or -1. */
static int run_voice(int id)
{
    int n = g_count, m;

    switch (id) {
    case 1: /* 原声: yourself */
        return n;
    case 2: /* 尖尖鼠: fast, tiny, squeaky; the words still clear */
        m = shifted(1.45);
        st_bq(g_a, m, BQ_HP, 180.0, 0.7, 0.0);
        st_bq(g_a, m, BQ_PEAK, 3000.0, 1.2, 3.0);
        return m;
    case 3: /* 嘎吱鸭: honky, squeaky quacking that flutters */
        m = shifted(1.3);
        st_drive(g_a, m, 2.5);
        memcpy(g_c, g_a, (u64)m * sizeof(float));
        st_bq(g_a, m, BQ_BP, 1250.0, 1.6, 0.0);
        st_bq(g_c, m, BQ_LP, 2800.0, 0.7, 0.0);
        blend(m, 0.65, 0.35);
        st_tremolo_shape(g_a, m, 24.0, 0.5, 0.6);
        st_bq(g_a, m, BQ_HP, 300.0, 0.7, 0.0);
        return m;
    case 4: /* 星尘来客: warbly, chirpy, not human */
        m = shifted(1.12);
        st_ring_sweep(g_a, m, 140.0, 35.0, 0.4, 0.55);
        st_bq(g_a, m, BQ_HP, 240.0, 0.7, 0.0);
        st_comb(g_a, m, 95.0, 0.28, 0.5, 0.0);
        return m;
    case 5: /* 铜齿傀儡: metallic buzzing vowels, a robot reading your words */
        st_ring(g_a, n, 58.0, 0.7);
        st_crush(g_a, n, 6, 1);
        st_comb(g_a, n, 26.0, 0.35, 0.5, 3000.0);
        st_tremolo(g_a, n, 12.0, 0.12);
        st_drive(g_a, n, 1.6);
        return n;
    case 6: /* 唱诗精灵: you as a small singing group, an octave under it */
        memcpy(g_c, g_a, (u64)n * sizeof(float)); /* the dry take */
        memcpy(g_b, g_c, (u64)n * sizeof(float));
        st_wobble(g_b, n, 9.0, 0.0315, 0.7, 0, 1.0); /* a hair sharp and flat, 0.35% */
        for (int i = 0; i < n; i++)
            g_a[i] = (float)((double)g_a[i] + 0.8 * (double)g_b[i]);
        memcpy(g_b, g_c, (u64)n * sizeof(float));
        st_wobble(g_b, n, 17.0, 0.085, 1.15, 0, 1.0); /* 0.5% */
        for (int i = 0; i < n; i++)
            g_a[i] = (float)((double)g_a[i] + 0.8 * (double)g_b[i]);
        m = st_pitch(g_c, n, 0.5, g_b); /* the octave under */
        st_bq(g_b, m, BQ_HP, 120.0, 0.7, 0.0);
        for (int i = 0; i < m; i++)
            g_a[i] = (float)((double)g_a[i] + 0.22 * (double)g_b[i]);
        st_comb(g_a, n, 120.0, 0.45, 0.35, 3800.0);
        return n;
    case 7: /* 回声仙子: the words fly back across a valley */
        m = shifted(1.15);
        st_bq(g_a, m, BQ_HP, 200.0, 0.7, 0.0);
        memcpy(g_c, g_a, (u64)m * sizeof(float));
        st_comb(g_a, m, 190.0, 0.0, 0.84, 2600.0);
        st_comb(g_c, m, 295.0, 0.4, 0.60, 2600.0);
        st_comb(g_c, m, 430.0, 0.0, 0.40, 2600.0);
        blend(m, 0.5, 0.5);
        st_chorus(g_a, m, 3, 6.0, 0.5, 0.3); /* the shimmer */
        return m;
    case 8: /* 小雾灵: breathy, floating, faintly haunty */
        m = shifted(0.85);
        st_wobble(g_a, m, 12.0, 0.36, 4.5, 0, 1.0); /* a vibrato of 3% */
        st_whisper(g_a, m, 2000.0, 0.35, 40.0);
        st_hall(g_a, m, 97.0, 151.0, 227.0, 0.55, 0.45, 3000.0);
        return m;
    case 9: /* 深湖水妖: muffled, swinging, with bubbles */
        m = shifted(0.75);
        st_bq_sweep(g_a, m, BQ_LP, 480.0, 220.0, 0.33, 3.5);
        st_tremolo(g_a, m, 5.0, 0.12);
        st_bubble(g_a, m, 1.2, 90.0, 250.0, 650.0, 0.10);
        st_bubble(g_a, m, 3.4, 90.0, 250.0, 650.0, 0.10);
        st_bubble(g_a, m, 5.6, 90.0, 250.0, 650.0, 0.10);
        return m;
    case 10: /* 摇摇酒仙: swaying, slurred, a little muffled */
        m = st_pitch_sway(g_a, n, 1.0, 0.06, 1.2, 0.03, 0.37, 1.1, g_b);
        memcpy(g_a, g_b, (u64)m * sizeof(float));
        st_bq(g_a, m, BQ_LP, 3400.0, 0.7, 0.0);
        st_drive(g_a, m, 1.3);
        st_bq(g_a, m, BQ_LSH, 250.0, 0.7, 2.0);
        return m;
    case 11: /* 古董喇叭: thin, crackly, dropping out like grandma's phone */
        m = st_pitch_sway(g_a, n, 1.02, 0.006, 5.5, 0.0, 0.0, 0.0, g_b);
        memcpy(g_a, g_b, (u64)m * sizeof(float));
        st_bq(g_a, m, BQ_HP, 320.0, 0.7, 0.0);
        st_bq(g_a, m, BQ_LP, 3300.0, 0.7, 0.0);
        st_gate(g_a, m, 250.0 / 32767.0, 0.25, 120.0);
        st_crackle(g_a, m, 6.0, 0.10, 0.012);
        return m;
    case 12: /* 逆音小妖: the whole sentence backwards */
        st_reverse(g_a, n);
        st_bq(g_a, n, BQ_HP, 150.0, 0.7, 0.0);
        st_fade_in(g_a, n, 60.0);
        return n;
    default: /* 13 岩壳魔像: huge, slow, rumbling */
        m = shifted(0.62);
        st_bq(g_a, m, BQ_LP, 850.0, 0.8, 0.0);
        st_bq(g_a, m, BQ_LP, 500.0, 0.7, 0.0);
        st_bq(g_a, m, BQ_LSH, 110.0, 0.7, 4.0);
        st_tremolo(g_a, m, 9.0, 0.15);
        st_rumble(g_a, m, 45.0, 0.05, 80.0);
        return m;
    }
}

int fx_list(void)
{
    static char line[256];
    sb_t b;

    b.p = line;
    b.n = 0;
    b.cap = (u64)sizeof(line);
    b.p[0] = 0;
    sb_lit(&b, "{\"effects\":[");
    for (int i = 0; i < PT_SETS; i++) {
        if (i)
            sb_ch(&b, ',');
        sb_ch(&b, '"');
        sb_lit(&b, VOICES[i]);
        sb_ch(&b, '"');
    }
    sb_lit(&b, "],\"ids\":[");
    for (int i = 1; i <= PT_SETS; i++) {
        if (i > 1)
            sb_ch(&b, ',');
        sb_i(&b, i);
    }
    sb_lit(&b, "]}\n");
    io_put(line, b.n);
    io_flush();
    return 0;
}

int fx_run(const char *name)
{
    double rate;
    int id = voice_id(name), n, m;

    if (id < 1)
        return 2;
    n = read_wav(&rate);
    if (n < 0)
        return 3;
    if (n < 32)
        return 3;
    if (rate < 4000.0 || rate > 48000.0)
        rate = (double)PT_AN_FS;
    g_count = n;
    g_fx_fs = (int)rate;
    g_pool_used = 0;
    m = run_voice(id);
    if (m < 0)
        return 2;
    st_normalize(g_a, m);
    write_wav(m, rate, arg_str("raw", "0")[0] == '1');
    return 0;
}

/* The loudest sample of the end of a recording, 0 to 1: the level bar while
 * it is being made (the helper calls this on the growing file). */
int fx_level(void)
{
    char line[80];
    sb_t b;
    double rate, peak = 0.0;
    int n, from, tail;

    n = read_wav(&rate);
    b.p = line;
    b.n = 0;
    b.cap = (u64)sizeof(line);
    b.p[0] = 0;
    if (n <= 0 || rate < 4000.0 || rate > 48000.0) {
        io_put("{\"ok\":false}\n", 13);
        io_flush();
        return 3;
    }
    tail = (int)(arg_num("tail_ms", 200.0) * 0.001 * rate);
    from = n - tail;
    if (from < 0)
        from = 0;
    for (int i = from; i < n; i++)
        if (pt_fabs((double)g_a[i]) > peak)
            peak = pt_fabs((double)g_a[i]);
    sb_lit(&b, "{\"ok\":true,\"level\":");
    sb_f(&b, peak, 3);
    sb_lit(&b, ",\"dur\":");
    sb_f(&b, (double)n / rate, 2);
    sb_ch(&b, '}');
    io_put(line, b.n);
    io_put("\n", 1);
    io_flush();
    return 0;
}

/* How long a recording is, for the page's progress bar. */
int fx_info(void)
{
    char line[80];
    sb_t b;
    double rate;
    int n;

    n = read_wav(&rate);
    b.p = line;
    b.n = 0;
    b.cap = (u64)sizeof(line);
    b.p[0] = 0;
    if (n <= 0 || rate < 4000.0 || rate > 48000.0) {
        io_put("{\"ok\":false}\n", 13);
        io_flush();
        return 3;
    }
    sb_lit(&b, "{\"ok\":true,\"dur\":");
    sb_f(&b, (double)n / rate, 2);
    sb_lit(&b, ",\"rate\":");
    sb_i(&b, (i64)rate);
    sb_ch(&b, '}');
    io_put(line, b.n);
    io_put("\n", 1);
    io_flush();
    return 0;
}
