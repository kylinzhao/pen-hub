/* pt_synth.c: what pentools plays.
 *
 * Every sound is summed sample by sample from voices, soft-limited, and
 * written to stdout as S16 LE mono for aplay. The voices are small on purpose,
 * so that a Cortex-A35 makes them faster than real time and the code stays
 * short enough to read:
 *
 *   sine, organ, string   table lookups; the string is two PolyBLEP saws a
 *                         little apart behind a low-pass, the way a string
 *                         section shimmers
 *   pluck, tanpura        Karplus-Strong: a loop of noise the length of one
 *                         period, low-passed a little on every pass, so the
 *                         note rings and darkens like a plucked string
 *   saw, square, triangle the plain ones, for scales and toys
 *
 * The metronome and the drone do not end by themselves: they read a small
 * control file while they run, so the page can change the tempo through a
 * pen_cmd verb, and they stop when it says so or when the shell kills them.
 */

#include "pt.h"

#define PT_SIN_N 2048
#define PT_VOICES 32

static float g_sin[PT_SIN_N + 1];
static int g_sin_ready;
static u32 g_seed = 2463534242u;
static int g_fs = PT_AN_FS;
static double g_a4 = 440.0;

/* A voice is one note of one timbre. The plucked string is drawn as its
 * harmonics, each with its own phase and its own decay, as a plucked string
 * really is: the first harmonic rings for `ring` seconds to -60 dB and the
 * higher ones die sooner. That keeps every note exactly in tune and as loud as
 * the next, which a Karplus-Strong loop of noise does not. The tanpura is the
 * same with brighter harmonics, a second set a hair sharp, and a soft bend. */
#define PT_HARM 32

typedef struct {
    int on, timbre, nh;
    double f, amp, t, dur, rel, ph, ph2, lp, lp_a, gain;
    double hph[PT_HARM], henv[PT_HARM], hdec[PT_HARM], hamp[PT_HARM], hf[PT_HARM];
} voice_t;

static double rnd(void) /* -1..1 */
{
    g_seed ^= g_seed << 13;
    g_seed ^= g_seed >> 17;
    g_seed ^= g_seed << 5;
    return (double)(g_seed >> 8) / 8388608.0 - 1.0;
}

static void sin_init(void)
{
    int i;

    if (g_sin_ready)
        return;
    for (i = 0; i <= PT_SIN_N; i++)
        g_sin[i] = (float)pt_sin(2.0 * PT_PI * (double)i / PT_SIN_N);
    g_sin_ready = 1;
}

/* A sine from the table, linear between two points: about -70 dB of error. */
static double sine(double ph)
{
    double x = ph * (double)PT_SIN_N;
    int i = (int)x;

    return g_sin[i] + (g_sin[i + 1] - g_sin[i]) * (x - (double)i);
}

static double wrap(double ph)
{
    while (ph >= 1.0)
        ph -= 1.0;
    while (ph < 0.0)
        ph += 1.0;
    return ph;
}

static double blep(double t, double dt)
{
    if (t < dt) {
        t /= dt;
        return t + t - t * t - 1.0;
    }
    if (t > 1.0 - dt) {
        t = (t - 1.0) / dt;
        return t * t + t + t + 1.0;
    }
    return 0.0;
}

static double saw_wave(double *ph, double f)
{
    double dt = f / (double)g_fs, t = *ph, y = 2.0 * t - 1.0 - blep(t, dt);

    *ph = wrap(t + dt);
    return y;
}

static double square_wave(double *ph, double f)
{
    double dt = f / (double)g_fs, t = *ph;
    double y = (t < 0.5 ? 1.0 : -1.0) + blep(t, dt) - blep(wrap(t + 0.5), dt);

    *ph = wrap(t + dt);
    return y;
}

static double midi_hz(double midi)
{
    return g_a4 * pt_exp((midi - 69.0) * (0.69314718055994530942 / 12.0));
}

/* Below 0.7 the signal passes as it is; above, it bends towards 1. */
static double softlim(double x)
{
    double a = pt_fabs(x);

    if (a <= 0.7)
        return x;
    a = 0.7 + 0.3 * pt_tanh((a - 0.7) / 0.3);
    return x < 0.0 ? -a : a;
}

/* One harmonic: k times the note, amplitude ak, ringing for tau seconds. */
static void harm_add(voice_t *v, double k, double ak, double tau)
{
    int h = v->nh;

    if (h >= PT_HARM)
        return;
    v->hf[h] = k;
    v->hamp[h] = ak;
    v->hph[h] = 0.0;
    v->henv[h] = 1.0;
    v->hdec[h] = pt_exp(-1.0 / (tau * (double)g_fs));
    v->nh = h + 1;
}

static void string_start(voice_t *v, double ring)
{
    int tanpura = v->timbre == TB_TANPURA, maxh = (int)(0.45 * (double)g_fs / v->f), k;
    double fall = tanpura ? 0.75 : 1.1, sum = 0.0, ak, tau0 = tanpura ? 6.0 : ring;

    if (maxh > 15)
        maxh = 15;
    for (k = 1; k <= maxh; k++) {
        /* a string plucked a seventh of the way along loses some harmonics */
        ak = pt_exp(-fall * pt_log((double)k));
        if (!tanpura)
            ak *= pt_fabs(pt_sin(PT_PI * (double)k * 0.14)) + 0.2;
        /* the first harmonic rings tau0, the rest less and less */
        harm_add(v, (double)k, ak, tau0 / (1.0 + 0.7 * (double)(k - 1)));
        sum += ak;
    }
    if (tanpura) /* a second string a hair sharp: the shimmer */
        for (k = 1; k <= maxh && k <= 10; k++) {
            ak = 0.5 * pt_exp(-fall * pt_log((double)k));
            harm_add(v, (double)k * 1.004, ak, tau0 / (1.0 + 0.7 * (double)(k - 1)));
            sum += ak;
        }
    v->gain = sum > 0.0 ? 0.9 / sum : 1.0;
    v->dur = tanpura ? v->dur : v->dur + ring * 0.9;
}

/* hz > 0 names the frequency itself; else it is the note's, from a4. */
static void voice_start(voice_t *v, int midi, double hz, int timbre, double dur, double ring,
                        double amp)
{
    memset(v, 0, sizeof(*v));
    v->on = 1;
    v->timbre = timbre;
    v->f = hz > 0.0 ? hz : midi_hz((double)midi);
    v->dur = dur;
    v->amp = amp;
    if (timbre == TB_PLUCK || timbre == TB_TANPURA) {
        string_start(v, ring);
    } else if (timbre == TB_STRING) {
        v->ph2 = 0.37;
        v->lp_a = 1.0 - pt_exp(-2.0 * PT_PI * 3200.0 / (double)g_fs);
        v->rel = 0.35;
    } else if (timbre == TB_ORGAN) {
        v->rel = 0.12;
    } else {
        v->lp_a = 1.0 - pt_exp(-2.0 * PT_PI * 3000.0 / (double)g_fs);
        v->rel = 0.06;
    }
}

static double voice_sample(voice_t *v)
{
    double t = v->t, env, att, y, f = v->f;
    int k;

    v->t += 1.0 / (double)g_fs;
    if (v->timbre == TB_PLUCK || v->timbre == TB_TANPURA) {
        double left = v->dur - t;

        if (left <= 0.0) {
            v->on = 0;
            return 0.0;
        }
        env = t < 0.003 ? t / 0.003 : 1.0;
        if (left < 0.06)
            env *= left / 0.06;
        y = 0.0;
        for (k = 0; k < v->nh; k++) {
            y += v->hamp[k] * v->henv[k] * sine(v->hph[k]);
            v->hph[k] = wrap(v->hph[k] + v->hf[k] * f / (double)g_fs);
            v->henv[k] *= v->hdec[k];
        }
        y *= v->gain;
        if (v->timbre == TB_TANPURA)
            y = pt_tanh(y * 1.6) / 1.6;
        else if (t < 0.02) /* the pick */
            y += 0.12 * pt_exp(-t / 0.004) * rnd();
        return y * env;
    }
    att = v->timbre == TB_STRING ? 0.07 : (v->timbre == TB_ORGAN ? 0.02 : 0.006);
    env = t < att ? t / att : 1.0;
    if (t > v->dur) {
        env *= 1.0 - (t - v->dur) / v->rel;
        if (env <= 0.0) {
            v->on = 0;
            return 0.0;
        }
    }
    y = 0.0;
    if (v->timbre == TB_STRING || v->timbre == TB_ORGAN) {
        /* The vibrato comes in after the note has started. */
        double depth = v->timbre == TB_STRING ? 0.0035 : 0.0012;
        double rise = t < 0.15 ? 0.0 : (t < 0.5 ? (t - 0.15) / 0.35 : 1.0);

        f *= 1.0 + depth * rise * sine(wrap(5.2 * t));
    }
    switch (v->timbre) {
    case TB_ORGAN:
        y = 0.62 * sine(v->ph) + 0.26 * sine(wrap(v->ph * 2.0)) + 0.10 * sine(wrap(v->ph * 3.0)) +
            0.22 * sine(wrap(v->ph * 4.0)) + 0.08 * sine(wrap(v->ph * 6.0));
        v->ph = wrap(v->ph + f / (double)g_fs);
        break;
    case TB_STRING:
        y = 0.5 * (saw_wave(&v->ph, f * 1.00185) + saw_wave(&v->ph2, f * 0.99815));
        v->lp += v->lp_a * (y - v->lp);
        y = v->lp;
        break;
    case TB_SAW:
        y = saw_wave(&v->ph, f);
        break;
    case TB_SQUARE:
        y = square_wave(&v->ph, f);
        break;
    case TB_TRIANGLE:
        y = v->ph < 0.5 ? 4.0 * v->ph - 1.0 : 3.0 - 4.0 * v->ph;
        v->lp += v->lp_a * (y - v->lp);
        y = v->lp;
        v->ph = wrap(v->ph + f / (double)g_fs);
        break;
    default: /* sine */
        y = sine(v->ph);
        v->ph = wrap(v->ph + f / (double)g_fs);
        break;
    }
    return y * env;
}

/* The events, each with its voice, until the last one has rung out. A note
 * that sounds together with others is made quieter, so a chord is as loud as
 * one note and never only distortion. */
int synth_render(const ev_t *ev, int n, int timbre, double vol, double ring)
{
    static voice_t vo[PT_VOICES];
    int started[PT_VOICES], together[PT_VOICES], i, j;
    double total = 0.0, t, acc;
    u64 s, ns;

    sin_init();
    if (n > PT_VOICES)
        n = PT_VOICES;
    memset(vo, 0, sizeof(vo));
    memset(started, 0, sizeof(started));
    for (i = 0; i < n; i++) {
        double end = ev[i].t0 + ev[i].dur + (timbre == TB_PLUCK ? ring * 0.9 : 0.0) + 0.4;

        together[i] = 0;
        for (j = 0; j < n; j++)
            if (ev[j].t0 < ev[i].t0 + ev[i].dur && ev[i].t0 < ev[j].t0 + ev[j].dur)
                together[i]++;
        if (end > total)
            total = end;
    }
    ns = (u64)(total * (double)g_fs) + (u64)g_fs / 10;
    for (s = 0; s < ns; s++) {
        t = (double)s / (double)g_fs;
        acc = 0.0;
        for (i = 0; i < n; i++) {
            if (!started[i] && t >= ev[i].t0) {
                started[i] = 1;
                voice_start(&vo[i], ev[i].midi, ev[i].hz, timbre, ev[i].dur, ring,
                            1.0 / pt_sqrt((double)together[i]));
            }
            if (vo[i].on)
                acc += voice_sample(&vo[i]) * vo[i].amp;
        }
        io_samp(softlim(acc) * vol);
    }
    io_flush();
    return 0;
}

static int timbre_id(const char *s)
{
    static const char *const names[] = { "sine", "organ", "string", "pluck", "tanpura", "saw",
                                         "square", "triangle" };
    int i;

    for (i = 0; i < 8; i++)
        if (arg_streq(s, names[i]))
            return i;
    return TB_SINE;
}

/* "C4", "A#2", "Bb3", "F#5" to MIDI; -1 when it is not a note. */
static int note_midi(const char *s)
{
    static const int SEMI[7] = { 9, 11, 0, 2, 4, 5, 7 };
    int pc, oct = 4, i = 0;
    char c = s[0];

    if (c >= 'a' && c <= 'g')
        c = (char)(c - 'a' + 'A');
    if (c < 'A' || c > 'G')
        return -1;
    pc = SEMI[c - 'A'];
    if (s[1] == '#') {
        pc++;
        i = 2;
    } else if (s[1] == 'b' || s[1] == 'B') {
        pc--;
        i = 2;
    } else {
        i = 1;
    }
    if (s[i] >= '0' && s[i] <= '9') {
        oct = 0;
        while (s[i] >= '0' && s[i] <= '9') {
            oct = oct * 10 + (s[i] - '0');
            i++;
        }
    }
    return 12 * (oct + 1) + pc;
}

/* A list of notes, "60,64,67" or "C4,E4,G4", into MIDI numbers. */
static int parse_notes(const char *s, int *midi, int max)
{
    char tok[8];
    int n = 0, k = 0, v;

    for (;;) {
        char c = *s;

        if ((c >= '0' && c <= '9') || (c >= 'A' && c <= 'G') || (c >= 'a' && c <= 'g')) {
            if (k < (int)sizeof(tok) - 1)
                tok[k++] = c;
        } else {
            if (k > 0 && n < max) {
                tok[k] = 0;
                v = tok[0] >= '0' && tok[0] <= '9' ? (int)arg_atoi(tok) : note_midi(tok);
                if (v >= 0 && v <= 127)
                    midi[n++] = v;
                k = 0;
            }
            if (c == 0)
                break;
        }
        s++;
    }
    return n;
}

int synth_run(const char *cmd)
{
    static ev_t ev[PT_VOICES];
    static int notes[PT_VOICES];
    const char *style = arg_str("style", "block");
    double vol = arg_num("vol", 0.8), dur = arg_num("dur", 1.5), gap = arg_num("gap", 0.04), ring;
    int timbre, n, i, updown;

    g_fs = (int)arg_num("r", PT_AN_FS);
    if (g_fs < 4000 || g_fs > 48000)
        g_fs = PT_AN_FS;
    g_a4 = arg_num("a4", 440.0);
    timbre = timbre_id(arg_str("timbre", "sine"));
    ring = arg_num("ring", timbre == TB_TANPURA ? 8.0 : (timbre == TB_PLUCK ? 3.5 : 0.0));

    memset(ev, 0, sizeof(ev));
    if (arg_streq(cmd, "tone")) {
        ev[0].dur = dur;
        if (arg_has("f")) {
            ev[0].hz = arg_num("f", 440.0);
            ev[0].midi = 69;
        } else if (arg_has("midi")) {
            n = parse_notes(arg_str("midi", "69"), notes, 1);
            ev[0].midi = n == 1 ? notes[0] : 69;
        } else {
            n = parse_notes(arg_str("note", "A4"), notes, 1);
            ev[0].midi = n == 1 ? notes[0] : 69;
        }
        return synth_render(ev, 1, timbre, vol, ring);
    }
    n = parse_notes(arg_str("notes", ""), notes, PT_VOICES);
    if (n == 0)
        return 2;
    if (arg_streq(cmd, "scale") || arg_streq(cmd, "seq")) {
        updown = (int)arg_num("updown", 0.0);
        for (i = 0; i < n; i++) {
            ev[i].t0 = (double)i * (dur + gap);
            ev[i].dur = dur;
            ev[i].midi = notes[i];
        }
        if (updown && n > 1) {
            for (i = 1; i < n; i++) {
                if (n + i - 1 >= PT_VOICES)
                    break;
                ev[n + i - 1].t0 = (double)(n + i - 1) * (dur + gap);
                ev[n + i - 1].dur = dur;
                ev[n + i - 1].midi = notes[n - 1 - i];
            }
            n = n + n - 1;
            if (n > PT_VOICES)
                n = PT_VOICES;
        }
    } else if (arg_streq(style, "strum")) {
        double step = arg_num("step", 0.022);

        for (i = 0; i < n; i++) {
            ev[i].t0 = (double)i * step;
            ev[i].dur = dur;
            ev[i].midi = notes[i];
        }
    } else if (arg_streq(style, "arp")) {
        double step = arg_num("step", 0.32);

        for (i = 0; i < n; i++) {
            ev[i].t0 = (double)i * step;
            ev[i].dur = dur + step;
            ev[i].midi = notes[i];
        }
    } else {
        for (i = 0; i < n; i++) {
            ev[i].t0 = 0.0;
            ev[i].dur = dur;
            ev[i].midi = notes[i];
        }
    }
    return synth_render(ev, n, timbre, vol, ring);
}

/* A sound that does not end is made a little ahead of real time and no more:
 * pace is how many seconds may wait in the pipe. aplay starts about 100 ms
 * after the command, so the first part is written at once; after that each
 * sample is written when its time has come. So the state file is never far
 * ahead of what the speaker says, and stopping is prompt. */
typedef struct {
    i64 t0;
    u64 written;
    double fs, ahead;
} pacer_t;

static void pace_begin(pacer_t *p, double fs, double ahead_s)
{
    p->t0 = pt_mono_ns();
    p->written = 0;
    p->fs = fs;
    p->ahead = ahead_s;
}

static void pace_tick(pacer_t *p)
{
    double due;
    i64 now;

    p->written++;
    if (p->ahead <= 0.0 || (double)p->written < p->ahead * 0.5 * p->fs)
        return;
    due = ((double)p->written / p->fs - p->ahead) * 1e9;
    if (due <= 0.0)
        return;
    now = pt_mono_ns() - p->t0;
    if (now < due)
        pt_sleep_ns(due - now);
}

/* The metronome. Ticks are placed by sample count, so they never drift; the
 * control file is read four times a second and a new tempo starts at the next
 * beat. At every beat the state file says which beat of the bar it is. */
int metro_run(void)
{
    double bpm = arg_num("bpm", 120.0), vol = arg_num("vol", 0.9), check_at = 0.0, beat_len, tick_at,
               next_beat;
    int beats = (int)arg_num("beats", 4.0), sub = (int)arg_num("sub", 1.0), beat = 0, tick_k = 0, kind,
        left = 0, bar = 1, seq = 0, want_stop = 0;
    const char *cfg = arg_str("cfg", ""), *o = arg_str("o", "");
    char val[32];
    static char json[512];
    sb_t b;
    double n = 0.0, t, y, max_samples, click_len = 0.06;
    pacer_t pace;

    g_fs = (int)arg_num("r", PT_AN_FS);
    if (g_fs < 4000 || g_fs > 48000)
        g_fs = PT_AN_FS;
    pace_begin(&pace, (double)g_fs, arg_num("pace", 0.2));
    max_samples = arg_num("max", 0.0) > 0.0 ? (double)g_fs * arg_num("max", 0.0) : 1e18;
    if (bpm < 20.0)
        bpm = 20.0;
    if (bpm > 300.0)
        bpm = 300.0;
    if (beats < 1)
        beats = 1;
    if (beats > 16)
        beats = 16;
    if (sub < 1)
        sub = 1;
    if (sub > 4)
        sub = 4;
    sin_init();
    beat_len = (double)g_fs * 60.0 / bpm;
    tick_at = 0.0;
    next_beat = beat_len;

    for (;;) {
        t = n / (double)g_fs;
        if (t >= check_at) { /* four times a second */
            check_at = t + 0.25;
            if (pt_cfg(cfg, "stop", val, (int)sizeof(val)) && val[0] == '1')
                want_stop = 1;
            if (pt_cfg(cfg, "vol", val, (int)sizeof(val))) {
                double v = arg_atof(val);

                if (v >= 0.0 && v <= 1.0)
                    vol = v;
            }
        }
        if (tick_k >= sub && n >= next_beat) { /* the boundary of a beat */
            double v;

            beat++;
            if (beat >= beats) {
                beat = 0;
                bar++;
            }
            if (pt_cfg(cfg, "bpm", val, (int)sizeof(val))) {
                v = arg_atof(val);
                if (v >= 20.0 && v <= 300.0 && v != bpm) {
                    bpm = v;
                    beat_len = (double)g_fs * 60.0 / bpm;
                }
            }
            if (pt_cfg(cfg, "beats", val, (int)sizeof(val))) {
                int k = (int)arg_atof(val);

                if (k >= 1 && k <= 16)
                    beats = k;
            }
            if (pt_cfg(cfg, "sub", val, (int)sizeof(val))) {
                int k = (int)arg_atof(val);

                if (k >= 1 && k <= 4)
                    sub = k;
            }
            tick_k = 0;
            tick_at = next_beat;
            next_beat += beat_len;
            if (want_stop) { /* a whole bar's beat ends, then silence */
                io_flush();
                return 0;
            }
            if (o[0]) {
                b.p = json;
                b.n = 0;
                b.cap = (u64)sizeof(json);
                b.p[0] = 0;
                sb_lit(&b, "{\"seq\":");
                sb_i(&b, ++seq);
                sb_lit(&b, ",\"beat\":");
                sb_i(&b, beat);
                sb_lit(&b, ",\"bar\":");
                sb_i(&b, bar);
                sb_lit(&b, ",\"bpm\":");
                sb_f(&b, bpm, 1);
                sb_lit(&b, ",\"beats\":");
                sb_i(&b, beats);
                sb_lit(&b, ",\"sub\":");
                sb_i(&b, sub);
                sb_ch(&b, '}');
                pt_state_write(o, json);
            }
        }
        if (tick_k < sub && n >= tick_at) { /* a tick: the accent, a beat, or a subdivision */
            double room = 0.6 * beat_len / ((double)sub * (double)g_fs); /* shorter than the gap */

            kind = tick_k == 0 ? (beat == 0 ? 2 : 1) : 0;
            tick_k++;
            tick_at += beat_len / (double)sub;
            click_len = kind == 0 ? (room < 0.02 ? room : 0.02) : (room < 0.06 ? room : 0.06);
            left = (int)(click_len * (double)g_fs);
        }
        if (left > 0) {
            double since = click_len - (double)(left--) / (double)g_fs; /* time inside the tick */

            y = 0.0;
            if (kind == 2) {
                y = 0.95 * pt_exp(-since / 0.012) * sine(wrap(2200.0 * since)) +
                    0.60 * pt_exp(-since / 0.028) * sine(wrap(880.0 * since)) +
                    0.50 * pt_exp(-since / 0.003) * rnd();
            } else if (kind == 1) {
                y = 0.60 * pt_exp(-since / 0.010) * sine(wrap(2400.0 * since)) +
                    0.40 * pt_exp(-since / 0.020) * sine(wrap(1320.0 * since)) +
                    0.35 * pt_exp(-since / 0.002) * rnd();
            } else {
                y = 0.34 * pt_exp(-since / 0.006) * sine(wrap(3000.0 * since)) +
                    0.15 * pt_exp(-since / 0.0015) * rnd();
            }
            io_samp(y * vol);
        } else {
            io_samp(0.0);
        }
        pace_tick(&pace);
        n += 1.0;
        if (n >= max_samples) {
            io_flush();
            return 0;
        }
    }
}

/* A sustained sound to sing or tune against. It reads the control file twice
 * a second for the note, the volume and `stop=1`. */
int drone_run(void)
{
    static voice_t vo[6];
    static const int PAD[4] = { 0, 7, 12, 19 };
    static const int TANPURA[4] = { 7, 0, 0, -12 };
    const char *cfg = arg_str("cfg", "");
    char val[32];
    double vol = arg_num("vol", 0.5), check_at = 0.0, pluck_at = 0.0, t, acc;
    int midi = (int)arg_num("midi", 45.0), timbre, n = 0, i, k = 0, stop = 0;
    u64 s = 0, max_samples;
    pacer_t pace;

    g_fs = (int)arg_num("r", PT_AN_FS);
    if (g_fs < 4000 || g_fs > 48000)
        g_fs = PT_AN_FS;
    g_a4 = arg_num("a4", 440.0);
    sin_init();
    timbre = timbre_id(arg_str("timbre", "sine"));
    pace_begin(&pace, (double)g_fs, arg_num("pace", 0.2));
    max_samples = arg_num("max", 0.0) > 0.0 ? (u64)((double)g_fs * arg_num("max", 0.0))
                                            : 0xffffffffffffffffULL;
    memset(vo, 0, sizeof(vo));
    if (timbre == TB_TANPURA) {
        n = 4;
    } else {
        n = timbre == TB_SINE ? 1 : 4;
        for (i = 0; i < n; i++)
            voice_start(&vo[i], midi + PAD[i], 0.0, timbre, 1e9, 0.0, 1.0 / pt_sqrt((double)n));
    }
    for (;;) {
        t = (double)s / (double)g_fs;
        if (t >= check_at) {
            check_at = t + 0.5;
            if (pt_cfg(cfg, "stop", val, (int)sizeof(val)) && val[0] == '1')
                stop = 1;
            if (pt_cfg(cfg, "vol", val, (int)sizeof(val))) {
                double v = arg_atof(val);

                if (v >= 0.0 && v <= 1.0)
                    vol = v;
            }
            if (pt_cfg(cfg, "midi", val, (int)sizeof(val))) {
                int m = (int)arg_atof(val);

                if (m >= 21 && m <= 108 && m != midi) {
                    midi = m;
                    for (i = 0; i < n; i++) {
                        if (vo[i].on && timbre != TB_TANPURA)
                            vo[i].f = midi_hz((double)(midi + PAD[i]));
                    }
                }
            }
            if (stop) {
                io_flush();
                return 0;
            }
        }
        if (timbre == TB_TANPURA && t >= pluck_at) {
            /* Pa, Sa, Sa, low Sa: one pluck every 0.75 s, around and around. */
            for (i = 0; i < n; i++)
                if (!vo[i].on)
                    break;
            if (i < n)
                voice_start(&vo[i], midi + TANPURA[k & 3], 0.0, TB_TANPURA, 1.7, 0.0, 1.0);
            k++;
            pluck_at = t + 0.75;
        }
        acc = 0.0;
        for (i = 0; i < n; i++)
            if (vo[i].on)
                acc += voice_sample(&vo[i]) * vo[i].amp;
        io_samp(softlim(acc) * vol);
        pace_tick(&pace);
        if (++s >= max_samples) {
            io_flush();
            return 0;
        }
    }
}
