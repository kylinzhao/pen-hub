/* pt_an.c: what pentools hears: the pitch of a sound, and its picture.
 *
 * Pitch is YIN (de Cheveigne and Kawahara, 2002): the difference function over
 * a window, made cumulative-mean-normalised so the first dip under a threshold
 * is the period, then a parabola through three points for the fraction of a
 * sample. It reads 16 kHz mono; faster input is averaged down to that, because
 * no note pentools has to name sits above 8 kHz. Before the difference the
 * signal goes through an optional low-pass (a guitar's first harmonic is often
 * weaker than its second, and that is what makes tuners sing an octave high)
 * and a high-pass against handling noise.
 *
 * The picture is for the scope pages: the level, 64 points of the wave and the
 * loudness of log-spaced bands from one 512-point FFT, redrawn 40 times a second.
 */

#include "pt.h"

#define PT_FFT_N 512

static float g_tw_cos[PT_FFT_N], g_tw_sin[PT_FFT_N], g_hann[PT_FFT_N];
static int g_tw_ready;

static const char *const NOTE_NAMES[12] = { "C", "C#", "D", "D#", "E", "F", "F#", "G",
                                            "G#", "A", "A#", "B" };

static void note_name(int n, char *out)
{
    int idx = n + 120, pc = idx % 12, oct = idx / 12 - 11, i;
    const char *s = NOTE_NAMES[pc];

    for (i = 0; s[i]; i++)
        out[i] = s[i];
    if (oct >= 10)
        out[i++] = (char)('0' + oct / 10);
    out[i++] = (char)('0' + oct % 10);
    out[i] = 0;
}

void yin_init(pt_yin_t *y, int fs, double min_hz, double max_hz, double thr, double min_rms,
              double lp_hz, double hp_hz, double a4)
{
    memset(y, 0, sizeof(*y));
    y->dec = fs > PT_AN_FS ? fs / PT_AN_FS : 1;
    y->fs = fs / y->dec;
    y->win = (int)((double)y->fs * 0.064);
    y->tmax = (int)((double)y->fs / min_hz);
    if (y->tmax > PT_AN_TMAX)
        y->tmax = PT_AN_TMAX;
    if (y->tmax < 8)
        y->tmax = 8;
    y->tmin = (int)((double)y->fs / max_hz);
    if (y->tmin < 2)
        y->tmin = 2;
    if (y->tmin > y->tmax - 2)
        y->tmin = y->tmax - 2;
    if (y->win + y->tmax > PT_AN_N)
        y->win = PT_AN_N - y->tmax;
    y->hop = (int)((double)y->fs * 0.02);
    if (y->hop < 32)
        y->hop = 32;
    y->thr = thr;
    y->min_rms = min_rms;
    y->a4 = a4;
    y->lp_a = lp_hz > 0.0 ? 1.0 - pt_exp(-2.0 * PT_PI * lp_hz / (double)y->fs) : 0.0;
    y->hp_a = hp_hz > 0.0 ? pt_exp(-2.0 * PT_PI * hp_hz / (double)y->fs) : 0.0;
}

static double median5(double *v)
{
    double a[5];
    int i, j;

    for (i = 0; i < 5; i++)
        a[i] = v[i];
    /* The third smallest of five: enough swaps to be sure of it. */
    for (i = 0; i < 4; i++)
        for (j = 0; j < 4 - i; j++)
            if (a[j] > a[j + 1]) {
                double t = a[j];
                a[j] = a[j + 1];
                a[j + 1] = t;
            }
    return a[2];
}

/* The phase of the first harmonic at w0 radians a sample, over a Hann window
 * of W samples from x. */
static double phase_at(const float *x, int W, double w0)
{
    double c = pt_cos(w0), s = -pt_sin(w0), cr = 1.0, ci = 0.0, re = 0.0, im = 0.0;
    int j;

    for (j = 0; j < W; j++) {
        double w = 0.5 - 0.5 * pt_cos(2.0 * PT_PI * (double)j / (double)(W - 1));
        double v = (double)x[j] * w, nr;

        re += v * cr;
        im += v * ci;
        nr = cr * c - ci * s;
        ci = cr * s + ci * c;
        cr = nr;
    }
    return pt_atan2(im, re);
}

/* One frame over the newest win + tmax samples of y->hist. */
static void yin_frame(pt_yin_t *y, pt_frame_t *out)
{
    int W = y->win, T = y->tmax, i, tau, est, found = 0;
    float *x = y->hist;
    double sum, run, s0, s1, s2, den, shift, period, f, clar, rms = 0.0, peak = 0.0, best = 2.0, midi_raw, m;

    memmove(x, x + y->hop, (u64)(PT_AN_N - y->hop) * sizeof(float));
    memcpy(x + PT_AN_N - y->hop, y->frame, (u64)y->hop * sizeof(float));

    for (tau = 1; tau <= T; tau++) {
        sum = 0.0;
        for (i = 0; i < W; i++) {
            float dd = x[i] - x[i + tau];
            sum += (double)dd * dd;
        }
        y->d[tau] = sum;
    }
    run = 0.0;
    for (tau = 1; tau <= T; tau++) {
        run += y->d[tau];
        y->d[tau] = run > 0.0 ? y->d[tau] * (double)tau / run : 1.0;
    }

    est = y->tmin;
    for (tau = y->tmin; tau <= T; tau++) {
        if (y->d[tau] < y->thr) {
            est = tau;
            found = 1;
            break;
        }
    }
    if (found) { /* the dip's real bottom is the first local minimum after it */
        while (est + 1 <= T && y->d[est + 1] < y->d[est])
            est++;
    } else {
        for (tau = y->tmin; tau <= T; tau++)
            if (y->d[tau] < best) {
                best = y->d[tau];
                est = tau;
            }
    }
    s1 = y->d[est];
    shift = 0.0;
    if (est > 1 && est < T) {
        s0 = y->d[est - 1];
        s2 = y->d[est + 1];
        den = s0 + s2 - 2.0 * s1;
        if (den > 1e-12) {
            shift = 0.5 * (s0 - s2) / den;
            if (shift > 1.0)
                shift = 1.0;
            else if (shift < -1.0)
                shift = -1.0;
        }
    }
    period = (double)est + shift;
    clar = 1.0 - s1;
    if (clar < 0.0)
        clar = 0.0;
    if (clar > 1.0)
        clar = 1.0;
    for (i = 0; i < W; i++) {
        double v = x[i];
        rms += v * v;
        if (pt_fabs(v) > peak)
            peak = pt_fabs(v);
    }
    rms = pt_sqrt(rms / (double)W);

    out->seq = ++y->seq;
    out->t = (double)y->count / (double)y->fs;
    out->on = rms >= y->min_rms && (found ? 1 : (best < 0.35 ? 1 : 0)) && clar >= 0.5;
    if (out->on) {
        f = (double)y->fs / period;
        /* The parabola over the difference function is a few cents sharp on a
         * short period. How far the first harmonic's phase moved over the last
         * hop says the frequency itself, to a hundredth of a cent. */
        {
            int H = y->hop < T ? y->hop : T;
            double span = (double)y->fs / (double)H, delta, inst, f_ref, k;

            delta = phase_at(x + H, W, 2.0 * PT_PI * f / (double)y->fs) - phase_at(x, W, 2.0 * PT_PI * f / (double)y->fs);
            if (delta > PT_PI)
                delta -= 2.0 * PT_PI;
            else if (delta <= -PT_PI)
                delta += 2.0 * PT_PI;
            inst = delta * span / (2.0 * PT_PI);
            k = pt_floor((f - inst) / span + 0.5);
            f_ref = inst + k * span;
            if (pt_fabs(f_ref - f) < 0.35 * span && f_ref > 0.0)
                f = f_ref;
        }
        out->fraw = f;
        midi_raw = 69.0 + 12.0 * pt_log(f / y->a4) * 1.44269504088896340736;
        y->med[y->nmed % 5] = midi_raw;
        y->nmed++;
        m = y->nmed < 5 ? midi_raw : median5(y->med);
        if (!y->have_smooth || pt_fabs(m - y->smooth) > 1.0)
            y->smooth = m;
        else
            y->smooth += 0.6 * (m - y->smooth);
        y->have_smooth = 1;
        out->midi = y->smooth;
        out->f = y->a4 * pt_exp((y->smooth - 69.0) * (0.69314718055994530942 / 12.0));
        out->midi_n = (int)pt_floor(y->smooth + 0.5);
        out->cents = (int)pt_floor(100.0 * (y->smooth - (double)out->midi_n) + 0.5);
        if (out->cents > 50)
            out->cents = 50;
        note_name(out->midi_n, out->note);
    } else {
        y->nmed = 0;
        y->have_smooth = 0;
        out->f = 0.0;
        out->fraw = 0.0;
        out->midi = 0.0;
        out->midi_n = 0;
        out->cents = 0;
        out->note[0] = '-';
        out->note[1] = 0;
    }
    out->clar = clar;
    out->rms = rms;
    out->peak = peak;
}

int yin_push(pt_yin_t *y, i16 s, pt_frame_t *out)
{
    double v = (double)s / 32768.0;

    if (y->dec > 1) {
        y->dec_acc += v;
        y->dec_n++;
        if (y->dec_n < y->dec)
            return 0;
        v = y->dec_acc / (double)y->dec;
        y->dec_acc = 0.0;
        y->dec_n = 0;
    }
    if (y->lp_a > 0.0) {
        y->lp_y += y->lp_a * (v - y->lp_y);
        v = y->lp_y;
    }
    if (y->hp_a > 0.0) {
        y->hp_y = y->hp_a * (y->hp_y + v - y->hp_x);
        y->hp_x = v;
        v = y->hp_y;
    }
    y->frame[y->nframe++] = (float)v;
    y->count++;
    if (y->nframe < y->hop)
        return 0;
    y->nframe = 0;
    yin_frame(y, out);
    return 1;
}

static void twiddles(void)
{
    int i;

    if (g_tw_ready)
        return;
    for (i = 0; i < PT_FFT_N; i++) {
        g_tw_cos[i] = (float)pt_cos(2.0 * PT_PI * (double)i / PT_FFT_N);
        g_tw_sin[i] = (float)pt_sin(2.0 * PT_PI * (double)i / PT_FFT_N);
        g_hann[i] = (float)(0.5 - 0.5 * pt_cos(2.0 * PT_PI * (double)i / (PT_FFT_N - 1)));
    }
    g_tw_ready = 1;
}

/* In-place radix-2 FFT, decimation in time. */
static void fft(float *re, float *im)
{
    int n = PT_FFT_N, i, j, len, k, half;

    for (i = 1, j = 0; i < n; i++) {
        int bit = n >> 1;
        for (; j & bit; bit >>= 1)
            j ^= bit;
        j ^= bit;
        if (i < j) {
            float t = re[i];
            re[i] = re[j];
            re[j] = t;
            t = im[i];
            im[i] = im[j];
            im[j] = t;
        }
    }
    for (len = 2; len <= n; len <<= 1) {
        int step = n / len;
        half = len >> 1;
        for (i = 0; i < n; i += len)
            for (k = 0; k < half; k++) {
                float wr = g_tw_cos[k * step], wi = -g_tw_sin[k * step];
                int a = i + k, b = a + half;
                float tr = re[b] * wr - im[b] * wi, ti = re[b] * wi + im[b] * wr;
                re[b] = re[a] - tr;
                im[b] = im[a] - ti;
                re[a] += tr;
                im[a] += ti;
            }
    }
}

/* Level, wave and bands over the newest samples in hist; the bands are made
 * 0..1 against the loudest band since the sound started (which fades). */
static void scope_frame(const float *x, int fs, int nbands, pt_frame_t *out)
{
    static double env = 0.0;
    float re[PT_FFT_N], im[PT_FFT_N];
    double p[PT_FFT_N / 2], fmax = (double)fs * 0.5, pmax = 0.0, b0, b1, sum, fc;
    int i, k, b, bin;

    twiddles();
    for (i = 0; i < PT_FFT_N; i++) {
        re[i] = x[PT_AN_N - PT_FFT_N + i] * g_hann[i];
        im[i] = 0.0f;
    }
    fft(re, im);
    for (k = 1; k < PT_FFT_N / 2; k++) {
        p[k] = (double)re[k] * re[k] + (double)im[k] * im[k];
        if (p[k] > pmax)
            pmax = p[k];
    }
    env = pmax > env ? pmax : env * 0.985;
    if (nbands > 32)
        nbands = 32;
    for (b = 0; b < nbands; b++) {
        b0 = 60.0 * pt_exp(pt_log(fmax * 0.98 / 60.0) * (double)b / (double)nbands);
        b1 = 60.0 * pt_exp(pt_log(fmax * 0.98 / 60.0) * (double)(b + 1) / (double)nbands);
        sum = 0.0;
        bin = 0;
        for (k = 1; k < PT_FFT_N / 2; k++) {
            double fk = (double)k * (double)fs / PT_FFT_N;
            if (fk >= b0 && fk < b1) {
                sum += p[k];
                bin = 1;
            }
        }
        if (!bin) { /* narrower than one bin: the power at the band's centre */
            fc = 0.5 * (b0 + b1) * PT_FFT_N / (double)fs;
            k = (int)fc;
            if (k < 1)
                k = 1;
            if (k > PT_FFT_N / 2 - 2)
                k = PT_FFT_N / 2 - 2;
            sum = p[k] + (p[k + 1] - p[k]) * (fc - (double)k);
        }
        out->band[b] = env > 1e-12 ? pt_sqrt(sum / env) : 0.0;
        if (out->band[b] > 1.0)
            out->band[b] = 1.0;
    }
    out->band_n = nbands;
    out->wave_n = 64;
    for (i = 0; i < 64; i++) {
        double v = 0.0;
        for (k = 0; k < 4; k++)
            v += x[PT_AN_N - 256 + i * 4 + k];
        v *= 0.25 * 127.0;
        if (v > 127.0)
            v = 127.0;
        else if (v < -127.0)
            v = -127.0;
        out->wave[i] = (int)v;
    }
}

/* The frame as the page reads it: the pitch fields, and the picture when
 * with_scope is set. */
static int frame_json(const pt_frame_t *f, int with_scope, char *buf, int cap)
{
    sb_t b;
    int i;

    b.p = buf;
    b.n = 0;
    b.cap = (u64)cap;
    b.p[0] = 0;
    sb_lit(&b, "{\"seq\":");
    sb_i(&b, f->seq);
    sb_lit(&b, ",\"t\":");
    sb_f(&b, f->t, 2);
    sb_lit(&b, ",\"on\":");
    sb_i(&b, f->on);
    sb_lit(&b, ",\"f\":");
    sb_f(&b, f->f, 2);
    sb_lit(&b, ",\"fraw\":");
    sb_f(&b, f->fraw, 2);
    sb_lit(&b, ",\"midi\":");
    sb_f(&b, f->midi, 2);
    sb_lit(&b, ",\"n\":");
    sb_i(&b, f->midi_n);
    sb_lit(&b, ",\"note\":\"");
    sb_lit(&b, f->note);
    sb_lit(&b, "\",\"cents\":");
    sb_i(&b, f->cents);
    sb_lit(&b, ",\"clar\":");
    sb_f(&b, f->clar, 2);
    sb_lit(&b, ",\"rms\":");
    sb_f(&b, f->rms, 4);
    sb_lit(&b, ",\"pk\":");
    sb_f(&b, f->peak, 3);
    if (with_scope) {
        sb_lit(&b, ",\"w\":[");
        for (i = 0; i < f->wave_n; i++) {
            if (i)
                sb_ch(&b, ',');
            sb_i(&b, f->wave[i]);
        }
        sb_lit(&b, "],\"b\":[");
        for (i = 0; i < f->band_n; i++) {
            if (i)
                sb_ch(&b, ',');
            sb_i(&b, (i64)(f->band[i] * 99.0 + 0.5));
        }
        sb_ch(&b, ']');
    }
    sb_ch(&b, '}');
    return (int)b.n;
}

/* Reads PCM from stdin until it ends; every `every` frames the state file
 * is rewritten, and with echo one JSON line goes to stdout as well. */
static int an_loop(pt_yin_t *y, int with_scope, int nbands, const char *state, int echo, int every)
{
    static pt_frame_t f;
    static char json[PT_JSON_MAX];
    i16 s;
    int n, hops;

    memset(&f, 0, sizeof(f));
    hops = with_scope ? (int)((double)y->fs * 0.025 / (double)y->hop + 0.5) : 1;
    if (hops < 1)
        hops = 1;
    while (io_s16(&s)) {
        if (!yin_push(y, s, &f))
            continue;
        if (with_scope && y->seq % hops != 0)
            continue;
        if (with_scope)
            scope_frame(y->hist, y->fs, nbands, &f);
        if (every > 1 && y->seq % every != 0)
            continue;
        n = frame_json(&f, with_scope, json, (int)sizeof(json));
        if (echo) {
            io_put(json, (u64)n);
            io_put("\n", 1);
        }
        if (state && state[0] && pt_state_write(state, json) < 0)
            return 4;
    }
    io_flush();
    return 0;
}

int an_pitch(void)
{
    static pt_yin_t y;

    yin_init(&y, (int)arg_num("r", PT_AN_FS), arg_num("min", 55.0),
             arg_num("max", 2000.0), arg_num("thr", 0.15),
             arg_num("rms", 0.004), arg_num("lp", 0.0),
             arg_num("hp", 70.0), arg_num("a4", 440.0));
    return an_loop(&y, 0, 0, arg_str("o", ""), (int)arg_num("echo", 0.0),
                   (int)arg_num("frame", 1.0));
}

int an_scope(void)
{
    static pt_yin_t y;

    yin_init(&y, (int)arg_num("r", PT_AN_FS), arg_num("min", 65.0),
             arg_num("max", 1200.0), arg_num("thr", 0.15),
             arg_num("rms", 0.004), arg_num("lp", 0.0),
             arg_num("hp", 70.0), arg_num("a4", 440.0));
    return an_loop(&y, 1, (int)arg_num("bands", 24.0), arg_str("o", ""), (int)arg_num("echo", 0.0),
                   (int)arg_num("frame", 1.0));
}
