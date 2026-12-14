/* pt_synth.c: what pentools plays.
 *
 * Every timbre is a table of harmonics: for each one its multiple of the note,
 * its amplitude and how long it rings (zero rings for as long as the note is
 * held). A voice sums the harmonics of one note, each with its own phase; a
 * piece sums its voices, soft-limits them, and writes S16 LE mono to stdout
 * for aplay. The tables make the timbres with multiplies and one sine table,
 * so a Cortex-A35 is faster than real time by a wide margin:
 *
 *   sine, organ, string   held notes; the organ is two ranks a hair apart and
 *                         the string three, with a vibrato that comes in late
 *   piano, pluck, guitar  plucked: the first harmonic rings longest
 *   tanpura               plucked and bright, two strings, with a soft bend
 *   wood                  the metronome's and the ear training's short block
 *
 * The metronome and the drone do not end by themselves. They read a small
 * control file while they run, so the page can change the tempo through a
 * pen_cmd verb; they are paced to real time, so they never run ahead of the
 * speaker; and they fade out when the control file or SIGTERM says stop.
 */

#include "pt.h"

#define PT_SIN_N 2048
#define PT_HARM 48 /* harmonics of all the sets of one voice */
#define PT_VOICES 64 /* voices sounding at once; a new one takes the oldest */
#define PT_EVENTS 512 /* events of one piece */

static float g_sin[PT_SIN_N + 1];
static int g_sin_ready;
static u32 g_seed = 2463534242u;
static int g_fs = PT_AN_FS;
static double g_a4 = 440.0, g_ring = 1.0; /* ring scales the ring of a plucked string */
static volatile int g_stop;

typedef struct {
    int k; /* the multiple of the note */
    double a; /* amplitude */
} hspec_t;

typedef struct {
    const char *name;
    const hspec_t *h;
    int nh;
    double att, rel; /* attack and release, seconds */
    double ring60; /* a plucked timbre: seconds to -60 dB; 0 for a held note */
    double ring_k; /* a higher harmonic rings less: ring60 / (1 + ring_k (k-1)) */
    int sets; /* detuned copies of the table */
    double cents[3], sgain[3];
    double vib_hz, vib_cents, vib_delay;
    double drive; /* 0 is plain; more bends the sum, as a loud string does */
} timbre_t;

typedef struct {
    int on, timbre, plucked, nh;
    double f, amp, t, dur, att, rel, drive, gain, vib_hz, vib_cents, vib_delay;
    double hph[PT_HARM], henv[PT_HARM], hdec[PT_HARM], hamp[PT_HARM], hf[PT_HARM];
} voice_t;

static const hspec_t H_SINE[] = { { 1, 1.0 } };
static const hspec_t H_ORGAN[] = { { 1, 1.0 }, { 2, 0.5 }, { 3, 0.35 }, { 4, 0.2 }, { 8, 0.1 } };
static const hspec_t H_STRING[] = { { 1, 1.0 }, { 2, 0.5 },  { 3, 0.333 }, { 4, 0.25 }, { 5, 0.2 },
                                    { 6, 0.167 }, { 7, 0.143 }, { 8, 0.125 }, { 9, 0.111 }, { 10, 0.1 } };
static const hspec_t H_PIANO[] = { { 1, 1.0 }, { 2, 0.5 }, { 3, 0.333 }, { 4, 0.25 }, { 5, 0.2 }, { 6, 0.167 } };
static const hspec_t H_PLUCK[] = { { 1, 1.0 }, { 2, 0.707 }, { 3, 0.577 }, { 4, 0.5 }, { 5, 0.447 } };
/* The guitar's amplitudes fall as a string's does when it is plucked a seventh of the way along. */
static const hspec_t H_GUITAR[] = { { 1, 1.0 },  { 2, 0.37 }, { 3, 0.34 }, { 4, 0.12 }, { 5, 0.27 },
                                    { 6, 0.11 }, { 7, 0.05 }, { 8, 0.18 }, { 9, 0.17 }, { 10, 0.08 },
                                    { 11, 0.15 }, { 12, 0.03 }, { 13, 0.13 }, { 14, 0.06 }, { 15, 0.11 } };
static const hspec_t H_TANPURA[] = { { 1, 1.0 }, { 2, 0.45 }, { 3, 0.28 }, { 4, 0.18 }, { 5, 0.10 } };
static const hspec_t H_WOOD[] = { { 1, 1.0 } };

static const timbre_t TIMBRES[] = {
    { "sine", H_SINE, 1, 0.006, 0.06, 0.0, 0.0, 1, { 0.0 }, { 1.0 }, 0.0, 0.0, 0.0, 0.0 },
    { "organ", H_ORGAN, 5, 0.02, 0.12, 0.0, 0.0, 2, { -1.5, 1.5 }, { 0.5, 0.5 }, 0.0, 0.0, 0.0, 0.0 },
    { "string", H_STRING, 10, 0.12, 0.35, 0.0, 0.0, 3, { -6.0, 0.0, 6.0 }, { 0.333, 0.333, 0.333 }, 4.5, 4.0, 1.0, 0.0 },
    { "piano", H_PIANO, 6, 0.003, 0.08, 1.6, 0.5, 1, { 0.0 }, { 1.0 }, 0.0, 0.0, 0.0, 0.0 },
    { "pluck", H_PLUCK, 5, 0.003, 0.06, 0.7, 0.6, 1, { 0.0 }, { 1.0 }, 0.0, 0.0, 0.0, 0.0 },
    { "guitar", H_GUITAR, 15, 0.003, 0.08, 3.5, 0.14, 1, { 0.0 }, { 1.0 }, 0.0, 0.0, 0.0, 0.0 },
    { "tanpura", H_TANPURA, 5, 0.004, 0.08, 1.2, 0.5, 2, { -1.5, 1.5 }, { 0.5, 0.5 }, 0.0, 0.0, 0.0, 1.6 },
    { "wood", H_WOOD, 1, 0.0005, 0.004, 0.004, 0.0, 1, { 0.0 }, { 1.0 }, 0.0, 0.0, 0.0, 0.0 },
};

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

static void on_term(void)
{
    g_stop = 1;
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

/* The output rate is r= when it is a sane one, else 16000; A4 from a4=. */
static void setup(void)
{
    int fs = (int)arg_num("r", (double)PT_AN_FS);

    g_fs = (fs >= 4000 && fs <= 48000) ? fs : PT_AN_FS;
    g_a4 = arg_num("a4", 440.0);
    g_ring = arg_num("ring", 1.0);
    sin_init();
}

static int timbre_id(const char *s)
{
    int i;

    for (i = 0; i < 8; i++)
        if (arg_streq(s, TIMBRES[i].name))
            return i;
    return TB_SINE;
}

/* hz > 0 names the frequency itself; else it is the note's, from a4. */
static void voice_start(voice_t *v, int midi, double hz, int timbre, double dur, double amp)
{
    const timbre_t *t = &TIMBRES[timbre];
    double f = hz > 0.0 ? hz : midi_hz((double)midi), sq = 0.0;
    int maxh = timbre == TB_WOOD ? 1 : (int)(0.45 * (double)g_fs / f), s, i, h = 0;

    if (maxh < 1)
        maxh = 1;
    memset(v, 0, sizeof(*v));
    v->on = 1;
    v->timbre = timbre;
    v->f = timbre == TB_WOOD ? 1800.0 : f; /* a woodblock is always itself */
    v->amp = amp;
    v->att = t->att;
    v->rel = t->rel;
    v->drive = t->drive;
    v->dur = dur;
    v->vib_hz = t->vib_hz;
    v->vib_cents = t->vib_cents;
    v->vib_delay = t->vib_delay;
    v->plucked = t->ring60 > 0.0;
    for (s = 0; s < t->sets; s++) {
        double det = pt_exp(t->cents[s] * (0.69314718055994530942 / 1200.0));

        for (i = 0; i < t->nh && h < PT_HARM; i++) {
            double ring;

            if (t->h[i].k > maxh)
                break;
            ring = t->ring60 * g_ring / (1.0 + t->ring_k * (double)(t->h[i].k - 1));
            v->hf[h] = (double)t->h[i].k * det;
            v->hamp[h] = t->h[i].a * t->sgain[s];
            v->hph[h] = 0.0;
            v->henv[h] = 1.0;
            /* what is left of a harmonic after one sample, to be 60 dB down after its ring */
            v->hdec[h] = ring > 0.0 ? pt_exp(-6.9077552789821370519 / (ring * (double)g_fs)) : 1.0;
            sq += v->hamp[h] * v->hamp[h];
            h++;
        }
    }
    v->nh = h;
    /* As loud as a sine of amplitude one (RMS 0.45): so a plucked chord and a
     * held one sound as loud, and the start of a pluck is all that ever bends. */
    v->gain = sq > 0.0 ? 0.45 / pt_sqrt(0.5 * sq) : 1.0;
    if (v->plucked) {
        v->dur = 1e9; /* it ends when it has rung out */
        v->att = 0.003;
    }
}

static double voice_sample(voice_t *v)
{
    double t = v->t, f = v->f, env, y = 0.0;
    int h;

    v->t += 1.0 / (double)g_fs;
    if (v->plucked && v->henv[0] < 1e-3) { /* 60 dB down: rung out */
        v->on = 0;
        return 0.0;
    }
    env = t < v->att ? t / v->att : 1.0;
    if (t > v->dur) {
        env *= 1.0 - (t - v->dur) / v->rel;
        if (env <= 0.0) {
            v->on = 0;
            return 0.0;
        }
    }
    if (v->vib_hz > 0.0 && t > v->vib_delay)
        f *= 1.0 + pt_exp(v->vib_cents * (0.69314718055994530942 / 1200.0) * sine(wrap(v->vib_hz * t)) *
                          (t - v->vib_delay < 0.5 ? (t - v->vib_delay) / 0.5 : 1.0));
    for (h = 0; h < v->nh; h++) {
        y += v->hamp[h] * v->henv[h] * sine(v->hph[h]);
        v->hph[h] = wrap(v->hph[h] + v->hf[h] * f / (double)g_fs);
        v->henv[h] *= v->hdec[h];
    }
    y *= v->gain;
    if (v->drive > 0.0)
        y = pt_tanh(y * v->drive) / v->drive;
    if (v->timbre == TB_WOOD) /* the tone of the block, and the tick of the stick */
        y += 0.6 * pt_exp(-t / 0.0015) * rnd();
    return y * env * v->amp;
}

static voice_t g_voice[PT_VOICES];
static ev_t g_sorted[PT_EVENTS];

/* A voice slot for a new note: one that is off, the one off the longest. */
static voice_t *voice_take(void)
{
    int i, best = -1;

    for (i = 0; i < PT_VOICES; i++)
        if (!g_voice[i].on && (best < 0 || g_voice[i].t > g_voice[best].t))
            best = i;
    if (best < 0) { /* everything sounds: the voice that started earliest gives way */
        best = 0;
        for (i = 1; i < PT_VOICES; i++)
            if (g_voice[i].t > g_voice[best].t)
                best = i;
    }
    memset(&g_voice[best], 0, sizeof(voice_t));
    return &g_voice[best];
}

/* The events, each starting its voice in its time, until the last one has
 * ended. Notes that sound together are made quieter, so a chord is as loud as
 * one note and never only distortion. */
static int render(const ev_t *ev, int n, int timbre, double vol)
{
    static int together[PT_EVENTS];
    int next = 0, i, j;
    double total = 0.0, t, acc, amp;
    u64 s, ns;

    if (n > PT_EVENTS)
        n = PT_EVENTS;
    /* in order of their start: insertion sort, a few hundred events at the most */
    memcpy(g_sorted, ev, (u64)n * sizeof(ev_t));
    for (i = 1; i < n; i++) {
        ev_t e = g_sorted[i];

        for (j = i - 1; j >= 0 && g_sorted[j].t0 > e.t0; j--)
            g_sorted[j + 1] = g_sorted[j];
        g_sorted[j + 1] = e;
    }
    memset(g_voice, 0, sizeof(g_voice));
    for (i = 0; i < n; i++) {
        double end = g_sorted[i].t0 + g_sorted[i].dur +
                     (TIMBRES[timbre].ring60 > 0.0 ? TIMBRES[timbre].ring60 * g_ring + 0.25 : 0.5);

        together[i] = 0;
        for (j = 0; j < n; j++)
            if (g_sorted[j].t0 < g_sorted[i].t0 + g_sorted[i].dur + 0.05 &&
                g_sorted[i].t0 < g_sorted[j].t0 + g_sorted[j].dur + 0.05)
                together[i]++;
        if (end > total)
            total = end;
    }
    ns = (u64)(total * (double)g_fs);
    for (s = 0; s < ns; s++) {
        t = (double)s / (double)g_fs;
        acc = 0.0;
        while (next < n && t >= g_sorted[next].t0) {
            amp = (g_sorted[next].vel > 0.0 ? g_sorted[next].vel : 0.8) / pt_sqrt((double)together[next]);
            voice_start(voice_take(), g_sorted[next].midi, g_sorted[next].hz, timbre, g_sorted[next].dur, amp);
            next++;
        }
        for (i = 0; i < PT_VOICES; i++)
            if (g_voice[i].on)
                acc += voice_sample(&g_voice[i]);
        io_samp(softlim(acc) * vol);
    }
    io_flush();
    return 0;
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

/* A list of notes, "60,64,67" or "C4,E4,G4", "A#2" or "Bb3", into MIDI numbers.
 * A note's name may carry one sharp or one flat and an octave; anything else
 * separates one note from the next. */
static int parse_notes(const char *s, int *midi, int max)
{
    char tok[8];
    int n = 0, k = 0, v;

    for (; *s; s++) {
        char c = *s;
        int digit = c >= '0' && c <= '9';
        int letter = (c >= 'A' && c <= 'G') || (c >= 'a' && c <= 'g');
        int keep;

        if (k == 0) {
            if (!digit && !letter)
                continue;
        } else if (tok[0] >= '0' && tok[0] <= '9') {
            if (!digit) { /* the number is over: this character may start the next */
                v = arg_atoi(tok);
                if (v >= 0 && v <= 127 && n < max)
                    midi[n++] = v;
                k = 0;
                s--;
                continue;
            }
        } else {
            keep = digit || (k == 1 && (c == '#' || c == 'b' || c == 'B'));
            if (!keep) {
                tok[k] = 0;
                v = note_midi(tok);
                if (v >= 0 && v <= 127 && n < max)
                    midi[n++] = v;
                k = 0;
                s--;
                continue;
            }
        }
        if (k < (int)sizeof(tok) - 1)
            tok[k++] = c;
    }
    if (k > 0 && n < max) {
        tok[k] = 0;
        v = tok[0] >= '0' && tok[0] <= '9' ? arg_atoi(tok) : note_midi(tok);
        if (v >= 0 && v <= 127)
            midi[n++] = v;
    }
    return n;
}

/* The JSON of synth seq: {"rate":16000,"wave":"piano","gain":0.9,
 * "events":[[start_s,midi,dur_s,vel],...]}. Just what a page sends: every key
 * is known and anything else is refused, so nothing reaches a shell. */
static const char *jp;

static void jws(void) /* the space between things, commas included */
{
    while (*jp == ' ' || *jp == '\t' || *jp == '\n' || *jp == '\r' || *jp == ',')
        jp++;
}

static double jnum(void) /* the number at jp, and jp after it */
{
    double v = arg_atof(jp);

    while (*jp && *jp != ',' && *jp != ']' && *jp != '}' && *jp != ' ' && *jp != '\n' && *jp != '\r')
        jp++;
    return v;
}

static double jnext(void)
{
    jws();
    return jnum();
}

/* The quoted string at jp, ended in place with a zero; jp after its quote. */
static const char *jstring(void)
{
    char *s;

    if (*jp != '"')
        return "";
    jp++;
    s = (char *)jp;
    while (*jp && *jp != '"')
        jp++;
    if (*jp == '"') {
        *(char *)jp = 0; /* the text is ours to end */
        jp++;
    }
    return s;
}

static int parse_seq(char *text, ev_t *ev, int *count, double *rate, double *gain, const char **wave)
{
    const char *key;
    int n = 0;

    jp = text;
    jws();
    if (*jp != '{')
        return 2;
    jp++;
    for (;;) {
        jws();
        if (*jp == '}' || *jp == 0)
            break;
        key = jstring();
        jws();
        if (*jp != ':')
            return 2;
        jp++;
        jws();
        if (arg_streq(key, "rate")) {
            *rate = jnum();
        } else if (arg_streq(key, "gain")) {
            *gain = jnum();
        } else if (arg_streq(key, "wave")) {
            *wave = jstring();
        } else if (arg_streq(key, "events")) {
            if (*jp != '[')
                return 2;
            jp++;
            for (;;) {
                jws();
                if (*jp == ']') {
                    jp++;
                    break;
                }
                if (*jp != '[' || n >= PT_EVENTS)
                    return 2;
                jp++;
                ev[n].t0 = jnext();
                ev[n].midi = (int)jnext();
                ev[n].dur = jnext();
                jws();
                ev[n].vel = *jp == ']' ? 0.8 : jnum();
                jws();
                if (*jp != ']')
                    return 2;
                jp++;
                if (ev[n].midi < 0 || ev[n].midi > 127 || ev[n].t0 < 0.0 || ev[n].dur < 0.0)
                    return 2;
                n++;
            }
        } else {
            return 2;
        }
    }
    *count = n;
    return 0;
}

int synth_run(const char *cmd)
{
    static ev_t ev[PT_EVENTS];
    static int notes[PT_EVENTS];
    static char text[65536];
    const char *style = arg_str("style", "block");
    double vol = arg_num("vol", 0.8), dur = arg_num("dur", 1.5), gap = arg_num("gap", 0.04), step;
    int timbre, n, i, total;

    setup();
    timbre = timbre_id(arg_str("timbre", "sine"));
    memset(ev, 0, sizeof(ev));
    if (arg_streq(cmd, "seq")) {
        const char *wave = "piano";
        double gain = 0.9, rate = 0.0;

        text[io_all((u8 *)text, (u64)sizeof(text) - 1)] = 0;
        if (parse_seq(text, ev, &n, &rate, &gain, &wave) != 0 || n < 1 || ev[n - 1].t0 > 60.0)
            return 2;
        timbre = timbre_id(wave);
        if (!arg_has("r") && rate >= 4000.0 && rate <= 48000.0)
            g_fs = (int)rate;
        return render(ev, n, timbre, arg_has("vol") ? vol : gain);
    }
    if (arg_streq(cmd, "tone")) {
        ev[0].dur = dur;
        if (arg_has("f")) {
            ev[0].hz = arg_num("f", 440.0);
            ev[0].midi = 69;
        } else if (arg_has("midi") || arg_has("note")) {
            n = parse_notes(arg_str("midi", arg_str("note", "A4")), notes, 1);
            ev[0].midi = n == 1 ? notes[0] : 69;
        } else {
            ev[0].midi = 69;
        }
        return render(ev, 1, timbre, vol);
    }
    n = parse_notes(arg_str("notes", ""), notes, PT_EVENTS);
    if (n == 0)
        return 2;
    for (i = 0; i < n; i++) {
        ev[i].dur = dur;
        ev[i].midi = notes[i];
    }
    if (arg_streq(cmd, "scale")) {
        for (i = 0; i < n; i++)
            ev[i].t0 = (double)i * (dur + gap);
        if (arg_num("updown", 0.0) > 0.5 && n > 1) { /* back down to the tonic, the top note once */
            total = n;
            for (i = n - 2; i >= 0 && total < PT_EVENTS; i--) {
                ev[total].t0 = (double)total * (dur + gap);
                ev[total].dur = dur;
                ev[total].midi = notes[i];
                total++;
            }
            n = total;
        }
    } else if (arg_streq(style, "strum")) {
        step = arg_num("step", 0.022);
        for (i = 0; i < n; i++)
            ev[i].t0 = (double)i * step;
    } else if (arg_streq(style, "arp")) {
        step = arg_num("step", 0.32);
        for (i = 0; i < n; i++) {
            ev[i].t0 = (double)i * step;
            ev[i].dur = dur + step; /* the tails overlap */
        }
        if (arg_num("updown", 0.0) > 0.5 && n > 2) { /* up, then back down */
            total = n;
            for (i = n - 2; i >= 0 && total < PT_EVENTS; i--) {
                ev[total].t0 = (double)total * step;
                ev[total].dur = dur + step;
                ev[total].midi = notes[i];
                total++;
            }
            n = total;
        }
    } else {
        for (i = 0; i < n; i++)
            ev[i].t0 = 0.0;
    }
    return render(ev, n, timbre, vol);
}

/* The time signatures: beats a bar, whether the beat is a dotted quarter, and
 * the accent of each beat: S strong, M medium, W weak. 7/8 counts eighths. */
static const struct {
    const char *name;
    int beats, dotted;
    const char *accents;
} SIGS[] = {
    { "2/4", 2, 0, "SW" },    { "3/4", 3, 0, "SWW" },  { "4/4", 4, 0, "SWMW" },
    { "5/4", 5, 0, "SWWMW" }, { "6/8", 2, 1, "SW" },   { "7/8", 7, 0, "SWMWSWW" },
    { "12/8", 4, 1, "SWMW" },
};

static void sig_lookup(const char *name, int *beats, int *dotted, const char **accents)
{
    unsigned i;

    for (i = 0; i < sizeof(SIGS) / sizeof(SIGS[0]); i++)
        if (arg_streq(name, SIGS[i].name)) {
            *beats = SIGS[i].beats;
            *dotted = SIGS[i].dotted;
            *accents = SIGS[i].accents;
            return;
        }
    *beats = 4; /* 4/4 is what a name this engine does not know means */
    *dotted = 0;
    *accents = "SWMW";
}

/* Seconds in a beat at bpm, for the signature's beat. */
static double beat_seconds(double bpm, int beats, int dotted)
{
    return 60.0 / bpm * (dotted ? 1.5 : (beats == 7 ? 0.5 : 1.0));
}

/* One tick: kind 3 strong, 2 medium, 1 weak, 0 a subdivision, `since` seconds
 * after it began. Medium is 0.7 of the strong one, weak 0.5, a subdivision 0.3
 * and lower; none of them reaches the clip. */
static double click_sample(int kind, double since)
{
    if (kind == 3)
        return 0.60 * pt_exp(-since / 0.012) * sine(wrap(2200.0 * since)) +
               0.45 * pt_exp(-since / 0.028) * sine(wrap(880.0 * since)) +
               0.20 * pt_exp(-since / 0.003) * rnd();
    if (kind == 2)
        return 0.45 * pt_exp(-since / 0.012) * sine(wrap(1800.0 * since)) +
               0.27 * pt_exp(-since / 0.024) * sine(wrap(1100.0 * since)) +
               0.15 * pt_exp(-since / 0.002) * rnd();
    if (kind == 1)
        return 0.20 * pt_exp(-since / 0.010) * sine(wrap(2000.0 * since)) +
               0.17 * pt_exp(-since / 0.020) * sine(wrap(1320.0 * since)) +
               0.06 * pt_exp(-since / 0.002) * rnd();
    return 0.12 * pt_exp(-since / 0.008) * sine(wrap(800.0 * since)) +
           0.05 * pt_exp(-since / 0.0015) * rnd();
}

/* The length of a tick: its own, or a little less than the gap to the next. */
static double click_length(int kind, double beat_len, int sub)
{
    double room = 0.6 * beat_len / ((double)sub * (double)g_fs), own = kind == 0 ? 0.02 : 0.06;

    return room < own ? room : own;
}

/* The metronome. Ticks are placed by sample count, so they never drift; the
 * control file is read four times a second (a new tempo, bar or subdivision
 * starts at the next beat), and at every beat the state file says which beat
 * of the bar it is. SIGTERM, or stop=1, fades out in 60 ms and exits 0. */
int metro_run(void)
{
    static char json[512];
    const char *cfg = arg_str("cfg", ""), *o = arg_str("o", "");
    char sig[8], val[32];
    const char *accents;
    double bpm = arg_num("bpm", 120.0), vol = arg_num("vol", 0.9), check_at = 0.0, beat_len, tick_at, next_beat,
           n = 0.0, t, y, click_len = 0.06, fade = 1.0;
    int beats, dotted, sub = (int)arg_num("sub", 1.0), beat = 0, tick_k = 0, kind = 3, left = 0, bar = 1, seq = 0,
        fade_left = 0;
    long max_samples;
    i64 i;
    pacer_t pace;
    sb_t b;

    setup();
    g_stop = 0;
    (void)pt_on_term(on_term);
    for (i = 0; i + 1 < (i64)sizeof(sig) && arg_str("sig", "4/4")[i]; i++)
        sig[i] = arg_str("sig", "4/4")[i];
    sig[i] = 0;
    sig_lookup(sig, &beats, &dotted, &accents);
    if (bpm < 20.0)
        bpm = 20.0;
    if (bpm > 300.0)
        bpm = 300.0;
    if (sub < 1)
        sub = 1;
    if (sub > 4)
        sub = 4;
    beat_len = beat_seconds(bpm, beats, dotted) * (double)g_fs;
    tick_at = 0.0;
    next_beat = beat_len;
    pace_begin(&pace, (double)g_fs, arg_num("pace", 0.2));
    max_samples = arg_num("max", 0.0) > 0.0 ? (long)((double)g_fs * arg_num("max", 0.0)) : 0x7fffffff;

    for (;;) {
        t = n / (double)g_fs;
        if (t >= check_at) { /* four times a second */
            check_at = t + 0.25;
            if (((pt_cfg(cfg, "stop", val, (int)sizeof(val)) && val[0] == '1') || g_stop) && !fade_left)
                fade_left = (int)(0.06 * (double)g_fs);
            if (pt_cfg(cfg, "vol", val, (int)sizeof(val))) {
                double v = arg_atof(val);

                if (v >= 0.0 && v <= 1.0)
                    vol = v;
            }
        }
        if (tick_k >= sub && n >= next_beat) { /* the boundary of a beat */
            if (pt_cfg(cfg, "bpm", val, (int)sizeof(val))) {
                double v = arg_atof(val);

                if (v >= 20.0 && v <= 300.0)
                    bpm = v;
            }
            if (pt_cfg(cfg, "sig", val, (int)sizeof(val))) {
                int nb, nd;
                const char *na;

                sig_lookup(val, &nb, &nd, &na);
                beats = nb;
                dotted = nd;
                accents = na;
            }
            if (pt_cfg(cfg, "sub", val, (int)sizeof(val))) {
                int k = (int)arg_atof(val);

                if (k >= 1 && k <= 4)
                    sub = k;
            }
            beat_len = beat_seconds(bpm, beats, dotted) * (double)g_fs;
            beat++;
            if (beat >= beats) {
                beat = 0;
                bar++;
            }
            tick_k = 0;
            tick_at = next_beat;
            next_beat += beat_len;
            if (o[0] && !fade_left) {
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
                sb_lit(&b, ",\"beats\":");
                sb_i(&b, beats);
                sb_lit(&b, ",\"sub\":");
                sb_i(&b, sub);
                sb_lit(&b, ",\"bpm\":");
                sb_f(&b, bpm, 1);
                sb_lit(&b, ",\"t\":");
                sb_f(&b, n / (double)g_fs, 3);
                sb_ch(&b, '}');
                pt_state_write(o, json);
            }
        }
        if (tick_k < sub && n >= tick_at) { /* a tick: the beat's accent, or a subdivision */
            kind = tick_k == 0 ? (accents[beat] == 'S' ? 3 : (accents[beat] == 'M' ? 2 : 1)) : 0;
            tick_k++;
            tick_at += beat_len / (double)sub;
            click_len = click_length(kind, beat_len, sub);
            left = (int)(click_len * (double)g_fs);
        }
        y = 0.0;
        if (left > 0) {
            left--;
            y = click_sample(kind, click_len - (double)left / (double)g_fs);
        }
        if (fade_left > 0) {
            fade_left--;
            fade = (double)fade_left / (0.06 * (double)g_fs);
            if (fade_left == 0) {
                io_flush();
                return 0;
            }
        }
        io_samp(y * vol * fade);
        pace_tick(&pace);
        n += 1.0;
        if ((long)n >= max_samples) {
            io_flush();
            return 0;
        }
    }
}

/* A drone to sing or tune against: the root, its fifth and its octave, or for
 * the tanpura three plucked strings. It fades in over 0.2 s, reads the control
 * file twice a second for the note, the volume and stop=1, and fades out over
 * 0.4 s on stop or SIGTERM. */
int drone_run(void)
{
    static const int PAD[3] = { 0, 7, 1.0 };
    static const int TANPURA[3] = { 7, 0, 1.0 }; /* Pa, Sa, the high Sa */
    const char *cfg = arg_str("cfg", "");
    char val[32];
    voice_t *held[3];
    double vol = arg_num("vol", 0.5), check_at = 0.0, pluck_at = 0.0, cycle = 0.0, t, acc, fade = 1.0;
    int midi = (int)arg_num("midi", 45.0), timbre, i, k = 0, fade_left = 0;
    long s = 0, max_samples;
    pacer_t pace;

    setup();
    g_stop = 0;
    (void)pt_on_term(on_term);
    timbre = timbre_id(arg_str("timbre", "sine"));
    pace_begin(&pace, (double)g_fs, arg_num("pace", 0.2));
    max_samples = arg_num("max", 0.0) > 0.0 ? (long)((double)g_fs * arg_num("max", 0.0)) : 0x7fffffff;
    memset(g_voice, 0, sizeof(g_voice));
    for (i = 0; i < 3; i++) {
        held[i] = voice_take();
        if (timbre == TB_TANPURA)
            held[i]->on = 0; /* the tanpura's strings are plucked in their time */
        else
            voice_start(held[i], midi + PAD[i], 0.0, timbre, 1e9,
                        (i == 2 ? (timbre == TB_SINE ? 0.06 : 0.6) : (i == 1 ? 0.7 : 1.0)) / 2.1);
    }
    for (;;) {
        t = (double)s / (double)g_fs;
        if (t >= check_at) {
            check_at = t + 0.5;
            if (((pt_cfg(cfg, "stop", val, (int)sizeof(val)) && val[0] == '1') || g_stop) && !fade_left)
                fade_left = (int)(0.4 * (double)g_fs);
            if (pt_cfg(cfg, "vol", val, (int)sizeof(val))) {
                double v = arg_atof(val);

                if (v >= 0.0 && v <= 1.0)
                    vol = v;
            }
            if (pt_cfg(cfg, "midi", val, (int)sizeof(val))) {
                int m = (int)arg_atof(val);

                if (m >= 21 && m <= 108 && m != midi) {
                    midi = m;
                    for (i = 0; i < 3; i++)
                        if (timbre != TB_TANPURA)
                            held[i]->f = midi_hz((double)(midi + PAD[i])); /* in tune, without a click */
                }
            }
        }
        if (timbre == TB_TANPURA && t >= pluck_at) {
            voice_start(voice_take(), midi + TANPURA[k % 3], 0.0, TB_TANPURA, 1.0, 0.8);
            k++;
            pluck_at = (k % 3) == 0 ? cycle + 0.7 : cycle + 0.233 * (k % 3);
            if ((k % 3) == 0)
                cycle += 0.7;
        }
        acc = 0.0;
        for (i = 0; i < PT_VOICES; i++)
            if (g_voice[i].on)
                acc += voice_sample(&g_voice[i]);
        fade = s < (long)(0.2 * (double)g_fs) ? (double)s / (0.2 * (double)g_fs) : 1.0;
        if (fade_left > 0) {
            fade_left--;
            fade = (double)fade_left / (0.4 * (double)g_fs);
            if (fade_left == 0) {
                io_flush();
                return 0;
            }
        }
        io_samp(softlim(acc) * vol * fade);
        pace_tick(&pace);
        if (++s >= max_samples) {
            io_flush();
            return 0;
        }
    }
}
