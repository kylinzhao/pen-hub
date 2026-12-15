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

#define PT_FFT_N 512 /* the window: 32 ms */
#define PT_SPEC_N 4096 /* the spectrum it is spread over: 3.9 Hz a bin */
#define PT_CHROMA_N 2048 /* the window of the chroma: 128 ms, a semitone wide at C4 */

static float g_tw_cos[PT_SPEC_N], g_tw_sin[PT_SPEC_N], g_hann[PT_FFT_N], g_hann_long[PT_CHROMA_N];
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
    double sum, run, s0, s1, s2, den, shift, period, f, clar, rms = 0.0, older, peak = 0.0, best = 2.0, midi_raw,
           m;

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
    out->clar_half = 0.0;
    if (est / 2 >= y->tmin)
        out->clar_half = 1.0 - y->d[est / 2]; /* the octave above, if it read better */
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
    /* both halves of the window must carry the sound: while a note is entering
     * or leaving, the older or the newer half is still quiet, and the period
     * read from half a window is not to be trusted */
    older = 0.0;
    for (i = 0; i < W / 2; i++)
        older += (double)x[i] * x[i];
    older = pt_sqrt(older / (double)(W / 2));

    out->seq = ++y->seq;
    out->t = (double)y->count / (double)y->fs;
    out->on = older >= y->min_rms && (found ? 1 : (best < 0.35 ? 1 : 0)) && clar >= 0.5;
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
        out->midi_raw = midi_raw;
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
        out->midi_raw = 0.0;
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

#define PT_B 32
#define PT_CH 12
#define PT_HIST 80

/* Krumhansl and Schmuckler's profiles, for the key the chroma suggests. */
static const double PROFILE_MAJ[PT_CH] = { 6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88 };
static const double PROFILE_MIN[PT_CH] = { 6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17 };

typedef struct {
    double env; /* the loudest band since the sound began, fading */
    double band[PT_B], peak[PT_B];
    double level; /* the smoothed amplitude, fast to rise and slow to fall */
    double db_last[2]; /* the level of the two frames before, in dB */
    int hits, quiet; /* onsets so far, and frames since the last one */
    double hist_at; /* when the history was last written */
    double slow[PT_CH]; /* the chroma as it was over the last two seconds */
    /* this frame's answer */
    double db, peakdb, chroma[PT_CH], cent, conf;
    int root, minor, wave[64];
    int hist[PT_HIST]; /* 80 tenths of a second, in dB */
} scope_t;

static scope_t g_scope;

static void twiddles(void)
{
    int i;

    if (g_tw_ready)
        return;
    for (i = 0; i < PT_SPEC_N; i++) {
        g_tw_cos[i] = (float)pt_cos(2.0 * PT_PI * (double)i / PT_SPEC_N);
        g_tw_sin[i] = (float)pt_sin(2.0 * PT_PI * (double)i / PT_SPEC_N);
    }
    for (i = 0; i < PT_FFT_N; i++)
        g_hann[i] = (float)(0.5 - 0.5 * pt_cos(2.0 * PT_PI * (double)i / (PT_FFT_N - 1)));
    for (i = 0; i < PT_CHROMA_N; i++)
        g_hann_long[i] = (float)(0.5 - 0.5 * pt_cos(2.0 * PT_PI * (double)i / (PT_CHROMA_N - 1)));
    g_tw_ready = 1;
}

/* In-place radix-2 FFT, decimation in time. */
static void fft(float *re, float *im)
{
    int n = PT_SPEC_N, i, j, len, k, half;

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

static double to_db(double amplitude)
{
    return amplitude > 1e-6 ? 20.0 * pt_log(amplitude) * 0.4342944819032518277 : -120.0;
}

/* The picture of one frame, for the scope page: level in dB, 32 bands and
 * their falling caps (0..99), 12 chroma, the key they suggest, the centroid,
 * the wave, onsets, and eight seconds of level history. x is the newest
 * PT_AN_N samples of the signal. gain is the page's sensitivity, in dB. */
static void scope_frame(const float *x, int fs, const pt_frame_t *f, double a4, double gain)
{
    scope_t *s = &g_scope;
    static float re[PT_SPEC_N], im[PT_SPEC_N];
    static double power[PT_SPEC_N / 2], long_power[PT_SPEC_N / 2];
    double fmax = (double)fs * 0.5, pmax = 0.0, b0, b1, sum, fc, amp, tot = 0.0, wsum = 0.0, cmax = 0.0;
    double mean, sd, best = -2.0, frame = 1.0 / 25.0, k_up = 1.0 - pt_exp(-frame / 0.1), k_down = 1.0 - pt_exp(-frame / 0.35);
    int i, k, b, bin;

    twiddles();
    for (i = 0; i < PT_FFT_N; i++) {
        re[i] = x[PT_AN_N - PT_FFT_N + i] * g_hann[i];
        im[i] = 0.0f;
    }
    for (; i < PT_SPEC_N; i++) { /* zero padding: the same resolution, read more finely */
        re[i] = 0.0f;
        im[i] = 0.0f;
    }
    fft(re, im);
    for (k = 1; k < PT_SPEC_N / 2; k++) {
        power[k] = (double)re[k] * re[k] + (double)im[k] * im[k];
        if (power[k] > pmax)
            pmax = power[k];
    }
    /* the level: quick to rise (100 ms) and slow to fall (350 ms) */
    amp = pt_sqrt(pmax);
    s->level += (amp > s->level ? k_up : k_down) * (amp - s->level);
    s->db = to_db(f->rms);
    s->peakdb = to_db(f->rms) > s->peakdb ? to_db(f->rms) : s->peakdb - 0.4; /* falls 10 dB a second */
    /* onsets: 8 dB above the quietest of the two frames before, then 120 ms of rest */
    if (s->quiet >= 3 && s->db - (s->db_last[0] < s->db_last[1] ? s->db_last[0] : s->db_last[1]) > 8.0) {
        s->hits++;
        s->quiet = 0;
    } else {
        s->quiet++;
    }
    s->db_last[1] = s->db_last[0];
    s->db_last[0] = s->db;
    /* bands, log-spaced from 60 Hz to the top, against the loudest since the start */
    s->env = pmax > s->env ? pmax : s->env * 0.985;
    for (b = 0; b < PT_B; b++) {
        b0 = 60.0 * pt_exp(pt_log(fmax * 0.98 / 60.0) * (double)b / (double)PT_B);
        b1 = 60.0 * pt_exp(pt_log(fmax * 0.98 / 60.0) * (double)(b + 1) / (double)PT_B);
        sum = 0.0;
        bin = 0;
        for (k = 1; k < PT_FFT_N / 2; k++) {
            double fk = (double)k * (double)fs / PT_SPEC_N;

            if (fk >= b0 && fk < b1) {
                sum += power[k];
                bin = 1;
            }
        }
        if (!bin) { /* narrower than one bin: the power at the band's centre */
            fc = 0.5 * (b0 + b1) * PT_SPEC_N / (double)fs;
            k = (int)fc;
            if (k < 1)
                k = 1;
            if (k > PT_SPEC_N / 2 - 2)
                k = PT_SPEC_N / 2 - 2;
            sum = power[k] + (power[k + 1] - power[k]) * (fc - (double)k);
        }
        amp = s->env > 1e-12 ? pt_sqrt(sum / s->env) : 0.0;
        amp *= pt_exp(gain * 0.11512925464970227); /* 10^(gain/20) in dB terms */
        if (amp > 1.0)
            amp = 1.0;
        s->band[b] = amp > s->band[b] ? amp : s->band[b] * 0.80; /* up at once, down in 180 ms */
        s->peak[b] = s->band[b] > s->peak[b] - 0.02 ? s->band[b] : s->peak[b] - 0.02;
    }
    for (k = 1; k < PT_SPEC_N / 2; k++) {
        tot += power[k];
        wsum += power[k] * (double)k;
    }
    /* chroma: the power of every bin on its pitch class, from a window four
     * times as long, because a semitone at C4 is 15 Hz and the short window's
     * main lobe is twice that */
    for (i = 0; i < PT_CHROMA_N; i++) {
        re[i] = x[PT_AN_N - PT_CHROMA_N + i] * g_hann_long[i];
        im[i] = 0.0f;
    }
    for (; i < PT_SPEC_N; i++) {
        re[i] = 0.0f;
        im[i] = 0.0f;
    }
    fft(re, im);
    for (i = 0; i < PT_CH; i++)
        s->chroma[i] = 0.0;
    for (k = 1; k < PT_SPEC_N / 2; k++) {
        double midi = 69.0 + 12.0 * pt_log((double)k * (double)fs / PT_SPEC_N / a4) * 1.44269504088896340736;
        int pc = ((int)pt_floor(midi + 0.5) % PT_CH + PT_CH) % PT_CH;

        long_power[k] = (double)re[k] * re[k] + (double)im[k] * im[k];
        s->chroma[pc] += long_power[k];
    }
    for (i = 0; i < PT_CH; i++)
        if (s->chroma[i] > cmax)
            cmax = s->chroma[i];
    if (cmax <= 0.0)
        cmax = 1.0;
    for (i = 0; i < PT_CH; i++) {
        s->chroma[i] /= cmax; /* 0..1: the share of the loudest class */
        s->slow[i] += 0.06 * (s->chroma[i] - s->slow[i]); /* what has sounded: two thirds of a second */
    }
    /* the key: which rotation of which profile best fits what has sounded, and
     * a share for the triad that is sounding now (a bare chord leaves the
     * profiles of its relative keys nearly equal) */
    mean = sd = 0.0;
    for (i = 0; i < PT_CH; i++)
        mean += s->slow[i];
    mean /= (double)PT_CH;
    for (i = 0; i < PT_CH; i++)
        sd += (s->slow[i] - mean) * (s->slow[i] - mean);
    sd = pt_sqrt(sd);
    s->conf = 0.0;
    if (sd > 1e-12) {
        for (int minor = 0; minor < 2; minor++) {
            const double *profile = minor ? PROFILE_MIN : PROFILE_MAJ;
            int third = minor ? 3 : 4;

            for (int root = 0; root < PT_CH; root++) {
                double pm = 0.0, ps = 0.0, r = 0.0;

                for (i = 0; i < PT_CH; i++)
                    pm += profile[(i + PT_CH - root) % PT_CH];
                pm /= (double)PT_CH;
                for (i = 0; i < PT_CH; i++)
                    ps += (profile[(i + PT_CH - root) % PT_CH] - pm) * (profile[(i + PT_CH - root) % PT_CH] - pm);
                for (i = 0; i < PT_CH; i++)
                    r += (s->slow[i] - mean) * (profile[(i + PT_CH - root) % PT_CH] - pm);
                r = r / (sd * pt_sqrt(ps)) + 0.25 * (s->chroma[root] + s->chroma[(root + third) % PT_CH] +
                                                      s->chroma[(root + 7) % PT_CH]);
                if (r > best) {
                    best = r;
                    s->root = root;
                    s->minor = minor;
                }
            }
        }
        s->conf = 0.5 * (best + 1.0);
        if (s->conf > 1.0)
            s->conf = 1.0;
    }
    s->cent = tot > 1e-12 ? pt_log((wsum / tot) * (double)fs / PT_SPEC_N / 60.0) / pt_log(fmax / 60.0) : 0.0;
    if (s->cent < 0.0)
        s->cent = 0.0;
    if (s->cent > 1.0)
        s->cent = 1.0;
    for (i = 0; i < 64; i++) {
        double v = 0.0;

        for (k = 0; k < 4; k++)
            v += x[PT_AN_N - 256 + i * 4 + k];
        v *= 0.25 * 127.0;
        if (v > 127.0)
            v = 127.0;
        else if (v < -127.0)
            v = -127.0;
        s->wave[i] = (int)v;
    }
    if (f->t >= s->hist_at + 0.1) { /* ten times a second, the last eight seconds */
        for (i = PT_HIST - 1; i > 0; i--)
            s->hist[i] = s->hist[i - 1];
        s->hist[0] = (int)(s->db < -60.0 ? -60.0 : s->db);
        s->hist_at = f->t;
    }
}

/* The k-th smallest of n values: quickselect, in place. */
static double kth(double *a, int n, int k)
{
    int lo = 0, hi = n - 1;

    for (;;) {
        if (lo >= hi)
            return a[lo];
        double pivot = a[(lo + hi) / 2];
        int i = lo, j = hi;

        while (i <= j) {
            while (a[i] < pivot)
                i++;
            while (a[j] > pivot)
                j--;
            if (i <= j) {
                double t = a[i];
                a[i] = a[j];
                a[j] = t;
                i++;
                j--;
            }
        }
        if (k <= j)
            hi = j;
        else if (k >= i)
            lo = i;
        else
            return a[k];
    }
}

static double median_of(const double *v, int n) /* of a copy: v is left as it is */
{
    static double scratch[3200];
    int i;

    if (n <= 0)
        return 0.0;
    if (n > 3200)
        n = 3200;
    for (i = 0; i < n; i++)
        scratch[i] = v[i];
    return 0.5 * (kth(scratch, n, (n - 1) / 2) + kth(scratch, n, n / 2));
}

/* A held note, for the long-tone page: its frames so far and what they add
 * up to (docs/research/plays/octave.md, 3.2). */
#define PT_HOLD_N 3000 /* frames of one note: a minute at fifty frames a second */
#define PT_LIVE 100 /* the frames of the live readouts: two seconds */

typedef struct {
    double t, cents; /* seconds since the start; cents from the note aimed at */
    float rms, clar, clar_half;
} hpt_t;

typedef struct {
    hpt_t pt[PT_HOLD_N];
    int n, target, settled; /* frames so far; the note aimed at; whether it is fixed */
    double quiet; /* seconds without a sound */
    int phase; /* 0 idle, 1 a note is being sung, 2 a note has just ended */
    double off, wob, drift, vib_hz, vib, dur;
    int score, stars;
} hold_t;

static double g_line[PT_HOLD_N], g_res[PT_HOLD_N];

/* What the frames [from, to) of a note add up to. The first 100 ms of a note
 * are left out: the detector's window is still filling. */
static void hold_measure(hold_t *h, int from, int to, double *off, double *wob, double *drift, double *vib_hz,
                         double *vib)
{
    static double tt[PT_HOLD_N];
    int n, i, f, best_f = 0;
    double t0, a, b, m1, m2, t1 = 0.0, t2 = 0.0, mad, best_p = 0.0, amp = 0.0, phase = 0.0;

    *off = *wob = *drift = *vib_hz = *vib = 0.0;
    if (to - from > 10)
        from += 5;
    t0 = h->pt[from].t;
    n = to - from;
    if (n < 5)
        return;
    for (i = 0; i < n; i++) {
        g_line[i] = h->pt[from + i].cents;
        tt[i] = h->pt[from + i].t - t0;
    }
    b = median_of(g_line, n);
    /* the vibrato: the one sine between 3.5 and 8 Hz that fits what is left
     * around the note. It takes half a second to tell a vibrato from a wobble,
     * and under three cents it is only jitter. */
    for (i = 0; i < n; i++)
        g_res[i] = g_line[i] - b;
    if (n >= 25) {
        for (f = 0; f <= 18; f++) {
            double hz = 3.5 + 0.25 * (double)f, cs = 0.0, sn = 0.0, cr = 1.0, ci = 0.0;
            double wr = pt_cos(2.0 * PT_PI * hz * 0.02), wi = pt_sin(2.0 * PT_PI * hz * 0.02), nr, p;

            for (i = 0; i < n; i++) {
                cs += g_res[i] * cr;
                sn += g_res[i] * ci;
                nr = cr * wr - ci * wi;
                ci = cr * wi + ci * wr;
                cr = nr;
            }
            p = cs * cs + sn * sn;
            if (p > best_p) {
                best_p = p;
                best_f = f;
                phase = pt_atan2(cs, sn); /* the note ~ amp sin(w t + phase) */
            }
        }
        amp = 2.0 * pt_sqrt(best_p) / (double)n;
        *vib = amp * 0.70710678118654752440;
        *vib_hz = 3.5 + 0.25 * (double)best_f;
        if (*vib < 3.0) {
            *vib_hz = 0.0;
            *vib = 0.0;
            amp = 0.0;
        }
        for (i = 0; i < n; i++)
            g_res[i] -= amp * pt_sin(2.0 * PT_PI * (3.5 + 0.25 * (double)best_f) * tt[i] + phase);
    }
    /* the line through what is left, by its two halves: a few frames that the
     * detector misread move a median far less than a mean */
    m1 = median_of(g_res, n / 2);
    m2 = median_of(g_res + n / 2, n - n / 2);
    for (i = 0; i < n / 2; i++)
        t1 += tt[i];
    for (; i < n; i++)
        t2 += tt[i];
    t1 /= (double)(n / 2);
    t2 /= (double)(n - n / 2);
    a = t2 > t1 ? (m2 - m1) / (t2 - t1) : 0.0;
    *off = b + 0.5 * (m1 + m2);
    *drift = a * 60.0;
    /* the wobble: what is left of the note once its line and its vibrato are gone */
    for (i = 0; i < n; i++)
        g_res[i] -= 0.5 * (m1 + m2) + a * (tt[i] - 0.5 * (t1 + t2));
    mad = median_of(g_res, n);
    for (i = 0; i < n; i++)
        g_res[i] = pt_fabs(g_res[i] - mad);
    *wob = 1.4826 * median_of(g_res, n);
}

/* The score of a held note: the length never counts against it, only how far
 * it sat from its note, how much it wobbled and how far it wandered. The
 * vibrato is reported and never counted. */
static void hold_rate(hold_t *h, double off, double wob, double drift)
{
    double s = 100.0;

    s -= 2.0 * pt_fabs(off) > 40.0 ? 40.0 : 2.0 * pt_fabs(off);
    s -= 1.5 * wob > 30.0 ? 30.0 : 1.5 * wob;
    s -= 0.5 * pt_fabs(drift) > 20.0 ? 20.0 : 0.5 * pt_fabs(drift);
    h->score = (int)pt_floor(s + 0.5);
    if (h->score < 0)
        h->score = 0;
    h->stars = h->score >= 90 ? 3 : (h->score >= 75 ? 2 : (h->score >= 60 ? 1 : 0));
}

static void hold_update(hold_t *h, const pt_frame_t *f)
{
    static double midi[PT_HOLD_N];
    int on = f->on && f->rms > 0.0079, i;

    if (!on) {
        h->quiet += 0.02;
        if (h->phase == 1 && h->quiet > 0.5) { /* the note has ended: its last word */
            h->phase = 2;
            if (h->dur >= 2.0) {
                hold_measure(h, 0, h->n, &h->off, &h->wob, &h->drift, &h->vib_hz, &h->vib);
                hold_rate(h, h->off, h->wob, h->drift);
            }
        } else if (h->phase == 2 && h->quiet > 4.0) {
            h->phase = 0;
        }
        return;
    }
    if (h->phase != 1) { /* a new note */
        h->n = 0;
        h->target = f->midi_n;
        h->settled = 0;
        h->score = 0;
        h->stars = 0;
        h->phase = 1;
    }
    h->quiet = 0.0;
    if (h->n < PT_HOLD_N && f->clar >= 0.9) { /* the frames the detector was sure of */
        h->pt[h->n].t = f->t;
        h->pt[h->n].rms = (float)f->rms;
        midi[h->n] = f->midi_raw; /* as measured: the smoothed note would blunt a vibrato */
        h->n++;
    }
    if (h->n > 0)
        h->dur = h->pt[h->n - 1].t - h->pt[0].t;
    /* the note aimed at follows the median of the pitch until the note has lasted two seconds */
    if (!h->settled) {
        for (i = 0; i < h->n; i++)
            g_line[i] = midi[i];
        h->target = (int)pt_floor(median_of(g_line, h->n) + 0.5);
        if (h->n >= PT_LIVE)
            h->settled = 1;
    }
    for (i = 0; i < h->n; i++)
        h->pt[i].cents = (midi[i] - (double)h->target) * 100.0;
    if (h->n < 5)
        return;
    /* the readouts are the last two seconds; every tenth frame the score is of the whole note */
    hold_measure(h, h->n > PT_LIVE ? h->n - PT_LIVE : 0, h->n, &h->off, &h->wob, &h->drift, &h->vib_hz, &h->vib);
    if (h->dur >= 2.0 && h->n % 10 == 0) {
        double o, w, d, vh, v;

        hold_measure(h, 0, h->n, &o, &w, &d, &vh, &v);
        hold_rate(h, o, w, d);
    }
}
/* The range of a voice, for the range page (octave.md 3.3): a semitone counts
 * once it has been held for 0.3 s, and three kinds of mistake are thrown out. */
typedef struct {
    double acc[128], best[128], quiet[128]; /* seconds on a semitone, its best clarity, its silence */
    int reg[128], frames[128], low[128], half[128];
    int lo, hi;
} range_t;

static void range_recheck(range_t *r)
{
    int m, h, again = 1;

    while (again) {
        again = 0;
        for (m = 0; m < 128; m++) {
            int drop = 0;

            if (!r->reg[m])
                continue;
            if (r->low[m] >= r->frames[m] && r->frames[m] > 0)
                drop = 1; /* only ever breath: under -38 dBFS */
            if (r->half[m] >= r->frames[m] && r->frames[m] > 0)
                drop = 1; /* the octave above was always the better reading */
            if (r->acc[m] < 0.5)
                for (h = m + 12; h < 128; h++) /* a shadow of a clearer note above */
                    if (r->reg[h] && r->best[h] >= r->best[m] + 0.05)
                        drop = 1;
            if (drop) {
                r->reg[m] = 0;
                again = 1;
            }
        }
    }
    r->lo = r->hi = 0;
    for (m = 0; m < 128; m++)
        if (r->reg[m]) {
            if (r->lo == 0 || m < r->lo)
                r->lo = m;
            if (m > r->hi)
                r->hi = m;
        }
}

static void range_update(range_t *r, const pt_frame_t *f)
{
    int m = f->midi_n, on = f->on && f->rms > 0.0079 && f->clar > 0.6;

    if (!on || m < 0 || m > 127)
        return;
    if (f->t - r->quiet[m] > 0.2)
        r->acc[m] = 0.0; /* a gap: the holding starts again */
    r->quiet[m] = f->t;
    r->acc[m] += 0.02;
    r->frames[m]++;
    if (f->rms < 0.0126)
        r->low[m]++;
    if (f->clar_half > f->clar)
        r->half[m]++;
    if (f->clar > r->best[m])
        r->best[m] = f->clar;
    if (r->acc[m] >= 0.3 && !r->reg[m]) {
        r->reg[m] = 1;
        range_recheck(r);
    }
}

static const char *range_voice(const range_t *r)
{
    int l = r->lo, s = r->hi - r->lo;

    if (r->lo == 0 || s < 7)
        return "";
    if (l <= 40)
        return "男低音";
    if (l <= 55)
        return s >= 26 ? "男高音" : "男中音";
    if (l <= 64)
        return s >= 24 ? "女高音" : (s >= 20 ? "女中音" : "女低音");
    return "童声";
}

static hold_t g_hold;
static range_t g_range;

/* The frame as the page reads it: the pitch fields, then the picture, the
 * long tone or the range, by what was asked for. */
static int frame_json(const pt_frame_t *f, int kind, char *buf, int cap)
{
    sb_t b;
    int i, from;
    scope_t *s = &g_scope;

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
    if (kind == 1) {
        sb_lit(&b, ",\"db\":");
        sb_f(&b, s->db, 1);
        sb_lit(&b, ",\"peakdb\":");
        sb_f(&b, s->peakdb, 1);
        sb_lit(&b, ",\"b\":[");
        for (i = 0; i < PT_B; i++) {
            if (i)
                sb_ch(&b, ',');
            sb_i(&b, (i64)(s->band[i] * 99.0 + 0.5));
        }
        sb_lit(&b, "],\"p\":[");
        for (i = 0; i < PT_B; i++) {
            if (i)
                sb_ch(&b, ',');
            sb_i(&b, (i64)(s->peak[i] * 99.0 + 0.5));
        }
        sb_lit(&b, "],\"w\":[");
        for (i = 0; i < 64; i++) {
            if (i)
                sb_ch(&b, ',');
            sb_i(&b, s->wave[i]);
        }
        sb_lit(&b, "],\"c\":[");
        for (i = 0; i < PT_CH; i++) {
            if (i)
                sb_ch(&b, ',');
            sb_i(&b, (i64)(s->chroma[i] * 99.0 + 0.5));
        }
        sb_lit(&b, "],\"root\":");
        sb_i(&b, s->root);
        sb_lit(&b, ",\"minor\":");
        sb_i(&b, s->minor);
        sb_lit(&b, ",\"conf\":");
        sb_f(&b, s->conf, 2);
        sb_lit(&b, ",\"cent\":");
        sb_f(&b, s->cent, 2);
        sb_lit(&b, ",\"hit\":");
        sb_i(&b, s->hits);
        sb_lit(&b, ",\"h\":[");
        for (i = 0; i < PT_HIST; i++) {
            if (i)
                sb_ch(&b, ',');
            sb_i(&b, s->hist[i]);
        }
        sb_ch(&b, ']');
    } else if (kind == 2) {
        static const char *const PHASE[3] = { "idle", "sing", "done" };

        sb_lit(&b, ",\"phase\":\"");
        sb_lit(&b, PHASE[g_hold.phase]);
        sb_lit(&b, "\",\"dur\":");
        sb_f(&b, g_hold.dur, 2);
        sb_lit(&b, ",\"off\":");
        sb_f(&b, g_hold.off, 1);
        sb_lit(&b, ",\"wob\":");
        sb_f(&b, g_hold.wob, 1);
        sb_lit(&b, ",\"drift\":");
        sb_f(&b, g_hold.drift, 1);
        sb_lit(&b, ",\"vib_hz\":");
        sb_f(&b, g_hold.vib_hz, 1);
        sb_lit(&b, ",\"vib\":");
        sb_f(&b, g_hold.vib, 1);
        sb_lit(&b, ",\"score\":");
        sb_i(&b, g_hold.score);
        sb_lit(&b, ",\"stars\":");
        sb_i(&b, g_hold.stars);
        sb_lit(&b, ",\"track\":[");
        from = g_hold.n > 120 ? g_hold.n - 120 : 0;
        for (i = from; i < g_hold.n; i++) {
            if (i > from)
                sb_ch(&b, ',');
            sb_ch(&b, '[');
            sb_f(&b, g_hold.pt[i].t, 2);
            sb_ch(&b, ',');
            sb_i(&b, (i64)pt_floor(g_hold.pt[i].cents + 0.5));
            sb_ch(&b, ']');
        }
        sb_ch(&b, ']');
    } else if (kind == 3) {
        int cur = f->on && f->rms > 0.0079 ? f->midi_n : 0;

        sb_lit(&b, ",\"lo\":");
        sb_i(&b, g_range.lo);
        sb_lit(&b, ",\"hi\":");
        sb_i(&b, g_range.hi);
        sb_lit(&b, ",\"span\":");
        sb_i(&b, g_range.hi - g_range.lo);
        sb_lit(&b, ",\"cur\":");
        sb_i(&b, cur);
        sb_lit(&b, ",\"hold\":");
        if (cur > 0 && cur < 128) {
            double h = g_range.reg[cur] ? 1.0 : g_range.acc[cur] / 0.3;

            sb_f(&b, h > 1.0 ? 1.0 : h, 2);
        } else {
            sb_ch(&b, '0');
        }
        sb_lit(&b, ",\"voice\":\"");
        sb_lit(&b, range_voice(&g_range));
        sb_ch(&b, '"');
    }
    sb_ch(&b, '}');
    return (int)b.n;
}

/* Reads PCM from stdin until it ends; the state file is rewritten with what
 * each frame says (every `every` frames for the tuner), and with echo one
 * JSON line goes to stdout as well. kind: 0 pitch, 1 scope, 2 hold, 3 range. */
static int an_loop(int kind, const char *state, int echo, int every)
{
    static pt_frame_t y_frame;
    static char json[PT_JSON_MAX];
    static pt_yin_t y;
    double min_hz = kind == 1 ? 65.0 : (kind == 0 ? arg_num("min", 55.0) : 60.0);
    double max_hz = kind == 0 ? arg_num("max", 2000.0) : 1100.0, a4 = arg_num("a4", 440.0), gain = 0.0;
    int hops, rc = 0;
    i16 s;

    if (kind == 0) {
        min_hz = arg_num("min", 55.0);
        max_hz = arg_num("max", 2000.0);
    }
    memset(&y_frame, 0, sizeof(y_frame));
    memset(&g_hold, 0, sizeof(g_hold));
    memset(&g_range, 0, sizeof(g_range));
    memset(&g_scope, 0, sizeof(g_scope));
    g_scope.peakdb = -120.0;
    for (hops = 0; hops < PT_HIST; hops++)
        g_scope.hist[hops] = -60; /* silence, until something has sounded */
    g_scope.quiet = 3; /* a sound that is there from the first frame is an onset too */
    g_scope.db_last[0] = -120.0;
    g_scope.db_last[1] = -120.0;
    gain = arg_num("gain", 0.0);
    yin_init(&y, (int)arg_num("r", PT_AN_FS), min_hz, max_hz, arg_num("thr", 0.15), arg_num("rms", 0.004),
             kind == 0 ? arg_num("lp", 0.0) : 0.0, arg_num("hp", 70.0), a4);
    hops = kind == 1 ? 2 : 1; /* the scope draws 25 times a second */
    while (io_s16(&s)) {
        if (!yin_push(&y, s, &y_frame))
            continue;
        if (y_frame.seq % hops != 0)
            continue;
        if (every > 1 && y_frame.seq % every != 0)
            continue;
        if (kind == 1)
            scope_frame(y.hist, y.fs, &y_frame, a4, gain);
        else if (kind == 2)
            hold_update(&g_hold, &y_frame);
        else if (kind == 3)
            range_update(&g_range, &y_frame);
        frame_json(&y_frame, kind, json, (int)sizeof(json));
        if (echo) {
            io_put(json, strlen(json));
            io_put("\n", 1);
        }
        if (state && state[0] && pt_state_write(state, json) < 0)
            rc = 4;
    }
    io_flush();
    return rc;
}

int an_pitch(void)
{
    return an_loop(0, arg_str("o", ""), (int)arg_num("echo", 0.0), (int)arg_num("frame", 1.0));
}

int an_scope(void)
{
    return an_loop(1, arg_str("o", ""), (int)arg_num("echo", 0.0), (int)arg_num("frame", 1.0));
}

int an_hold(void)
{
    return an_loop(2, arg_str("o", ""), (int)arg_num("echo", 0.0), (int)arg_num("frame", 1.0));
}

int an_range(void)
{
    return an_loop(3, arg_str("o", ""), (int)arg_num("echo", 0.0), (int)arg_num("frame", 1.0));
}
