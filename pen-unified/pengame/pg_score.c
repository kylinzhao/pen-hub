/* pg_score.c: the score of a round, read and checked.
 *
 * A score is one JSON line (games.md §3):
 *   {"v":1,"id":"...","kind":"lanes","name":"...","bpm":112,"bpb":4,"countin":4,
 *    "len":64,"notes":[[t,d,l,m,v,w,f],...],"phases":[[0,"countin"],...]}
 * Every key is known and everything in it is checked before a sound is made:
 * the version, the kind, the lanes, the flags, that every note lies within
 * len, that the notes are in the order of their times, and that the phases
 * run from the first click to done. A score that fails any check is refused
 * with exit 2 and no sound, as synth seq refuses a bad key.
 *
 * The notes are kept in seconds of the sound from the first sample, so the
 * round never computes a beat again.
 */

#include "pg.h"

const char *const pg_phase_name[5] = { "countin", "listen", "answer", "play", "done" };

/* games.md numbers the waves 0 sine, 1 organ, 2 string, 3 piano, 4 pluck, 5
 * guitar, 6 wood, 7 tanpura; pt.h's enum has tanpura before wood. */
static const int WAVES[8] = { TB_SINE, TB_ORGAN, TB_STRING, TB_PIANO, TB_PLUCK, TB_GUITAR, TB_WOOD,
                              TB_TANPURA };

static const char *jp; /* where the reading is */

static void jws(void) /* the space between things */
{
    while (*jp == ' ' || *jp == '\t' || *jp == '\n' || *jp == '\r')
        jp++;
}

static int jchar(char c)
{
    jws();
    if (*jp != c)
        return 0;
    jp++;
    return 1;
}

static int digit(char c)
{
    return c >= '0' && c <= '9';
}

/* The JSON number at jp, and jp after it; 0 when there is none. */
static int jnum(double *out)
{
    const char *s;

    jws();
    s = jp;
    if (*jp == '-')
        jp++;
    if (!digit(*jp))
        return 0;
    while (digit(*jp))
        jp++;
    if (*jp == '.' && digit(jp[1])) {
        jp++;
        while (digit(*jp))
            jp++;
    }
    if (*jp == 'e' || *jp == 'E') {
        jp++;
        if (*jp == '-' || *jp == '+')
            jp++;
        if (!digit(*jp))
            return 0;
        while (digit(*jp))
            jp++;
    }
    *out = arg_atof(s);
    return 1;
}

/* A number after a comma, 0 when there is none. */
static int jnext(double *out)
{
    if (!jchar(','))
        return 0;
    return jnum(out);
}

/* Between two things of a list: 1 after a comma, 0 at the list's end (which is
 * read), -1 anywhere else. */
static int jsep(void)
{
    jws();
    if (*jp == ',') {
        jp++;
        return 1;
    }
    if (*jp == ']') {
        jp++;
        return 0;
    }
    return -1;
}

/* A whole number after a comma, from lo to hi. */
static int jint(double *out, int lo, int hi)
{
    return jnext(out) && *out == (double)(int)*out && *out >= (double)lo && *out <= (double)hi;
}

/* The JSON string at jp into out (at most cap - 1 bytes of it), and jp after
 * its closing quote; 0 when there is none. An escape is kept as it is written. */
static int jstring(char *out, int cap)
{
    int n = 0;

    if (!jchar('"'))
        return 0;
    while (*jp && *jp != '"') {
        if (*jp == '\\' && jp[1])
            jp++;
        if (n < cap - 1)
            out[n++] = *jp;
        jp++;
    }
    out[n] = 0;
    return jchar('"');
}

/* The index of a phase's name, or -1. */
static int phase_id(const char *name)
{
    int i;

    for (i = 0; i < 5; i++)
        if (arg_streq(name, pg_phase_name[i]))
            return i;
    return -1;
}

/* The seven numbers of one note, [t,d,l,m,v,w,f], into e; 0 when the line is
 * not a note's. t and d are beats here and become seconds further down. */
static int read_note(pg_note_t *e)
{
    double v;

    if (!jnum(&e->beat) || !jnext(&e->dur) || !jint(&v, 0, 2))
        return 0;
    e->lane = (int)v;
    if (!jint(&v, 0, 127))
        return 0;
    e->midi = (int)v;
    if (!jnext(&e->vel) || !jint(&v, 0, 7))
        return 0;
    e->wave = WAVES[(int)v];
    if (!jint(&v, 0, 31))
        return 0;
    e->flags = (int)v;
    return 1;
}

/* Whether the bits of a note mean something: 1 is judged, 2 is a demo, 4 sounds
 * only when hit, 8 (with 4) sounds softly when missed, 16 is a cue that always
 * sounds; none of 1, 2 and 4 is backing. */
static int flags_ok(int f)
{
    if (f & 16)
        return f == 16; /* a cue always sounds: it is neither judged nor hit-sounded */
    if ((f & 1) && (f & 2))
        return 0; /* judged, and a demo that is never judged */
    if ((f & 4) && (f & 2))
        return 0; /* a demo does not wait for a hit */
    if ((f & 8) && !(f & 4))
        return 0; /* soft when missed is said of a note that sounds when hit */
    return 1;
}

int pg_score_load(const char *path, pg_score_t *sc)
{
    static char text[PG_TEXT];
    char key[16], name[256];
    double v, ver = 0.0, bpm = 0.0, countin = 0.0, len = 0.0, seen = 0.0;
    long got;
    int i, j, kind = -1, bpb = 4, crash = 0, together;

    got = pg_read_file(path, text, (u64)sizeof(text) - 1);
    if (got < 0)
        return 2;
    text[got] = 0;
    memset(sc, 0, sizeof(*sc));
    sc->bpb = 4;
    jp = text;
    if (!jchar('{'))
        return 2;
    for (;;) {
        jws();
        if (*jp == 0)
            return 2;
        if (*jp == '}') {
            jp++;
            break;
        }
        if (!jstring(key, (int)sizeof(key)) || !jchar(':'))
            return 2;
        if (arg_streq(key, "v")) {
            if (!jnum(&ver))
                return 2;
            seen += 1.0;
        } else if (arg_streq(key, "kind")) {
            if (!jstring(name, (int)sizeof(name)))
                return 2;
            kind = arg_streq(name, "lanes") ? PK_LANES
                     : arg_streq(name, "echo") ? PK_ECHO : arg_streq(name, "line") ? PK_LINE : -2;
            seen += 2.0;
        } else if (arg_streq(key, "bpm")) {
            if (!jnum(&bpm))
                return 2;
            seen += 4.0;
        } else if (arg_streq(key, "bpb")) {
            if (!jnum(&v) || v < 1.0 || v > 32.0 || v != (double)(int)v)
                return 2;
            bpb = (int)v;
        } else if (arg_streq(key, "countin")) {
            if (!jnum(&countin))
                return 2;
            seen += 8.0;
        } else if (arg_streq(key, "len")) {
            if (!jnum(&len))
                return 2;
            seen += 16.0;
        } else if (arg_streq(key, "crash")) {
            if (!jnum(&v) || (v != 0.0 && v != 1.0))
                return 2;
            crash = (int)v;
        } else if (arg_streq(key, "id") || arg_streq(key, "name")) {
            if (!jstring(name, (int)sizeof(name)))
                return 2;
        } else if (arg_streq(key, "notes")) {
            if (!jchar('['))
                return 2;
            for (;;) {
                jws();
                if (*jp == ']') { /* no note at all */
                    jp++;
                    break;
                }
                if (!jchar('[') || sc->nnotes >= PG_EVENTS || !read_note(&sc->ev[sc->nnotes]))
                    return 2;
                if (!jchar(']'))
                    return 2;
                sc->nnotes++;
                i = jsep();
                if (i < 0)
                    return 2;
                if (i == 0)
                    break;
            }
            seen += 32.0;
        } else if (arg_streq(key, "phases")) {
            if (!jchar('['))
                return 2;
            for (;;) {
                pg_phase_t *p;

                jws();
                if (*jp == ']') {
                    jp++;
                    break;
                }
                if (!jchar('[') || sc->nphases >= PG_PHASES)
                    return 2;
                p = &sc->phase[sc->nphases];
                if (!jnum(&p->beat) || !jchar(','))
                    return 2;
                if (!jstring(name, (int)sizeof(name)) || (p->phase = phase_id(name)) < 0 || !jchar(']'))
                    return 2;
                sc->nphases++;
                i = jsep();
                if (i < 0)
                    return 2;
                if (i == 0)
                    break;
            }
            seen += 64.0;
        } else {
            return 2; /* a key this engine does not know */
        }
        jws();
        if (*jp == ',') {
            jp++;
            continue;
        }
        if (*jp == '}') {
            jp++;
            break;
        }
        return 2;
    }
    jws();
    if (*jp != 0)
        return 2; /* something after the object */

    /* What the numbers mean. */
    if (seen != 127.0 || ver != 1.0 || kind < 0)
        return 2;
    if (bpm < 20.0 || bpm > 400.0 || bpb < 1 || bpb > 32 || countin < 0.0 || countin > 1024.0 ||
        countin != (double)(int)countin || len <= 0.0 || countin + len > 100000.0)
        return 2;
    for (i = 0; i < sc->nnotes; i++) {
        const pg_note_t *e = &sc->ev[i];

        if (e->beat < 0.0 || e->dur < 0.0 || e->vel < 0.0 || e->vel > 1.0 ||
            e->beat + e->dur > len + 1e-6 || !flags_ok(e->flags))
            return 2;
        if (i > 0 && e->beat < sc->ev[i - 1].beat - 1e-9)
            return 2; /* the notes are in the order of their times */
    }
    if (sc->nphases < 2 || sc->phase[0].beat != 0.0)
        return 2;
    for (i = 0; i < sc->nphases; i++) {
        if (i > 0 && sc->phase[i].beat < sc->phase[i - 1].beat)
            return 2;
        if (sc->phase[i].phase == PH_DONE && i + 1 < sc->nphases)
            return 2; /* done is the last phase */
        if (sc->phase[i].phase == PH_COUNTIN && i > 0)
            return 2; /* countin is the first */
    }
    if (countin > 0.0 && sc->phase[0].phase != PH_COUNTIN)
        return 2;
    if (sc->phase[sc->nphases - 1].phase != PH_DONE ||
        sc->phase[sc->nphases - 1].beat != countin + len)
        return 2;

    sc->kind = kind;
    sc->crash = crash;
    sc->bpb = bpb;
    sc->countin = (int)countin;
    sc->bpm = bpm;
    sc->len = len;
    sc->beat_len = 60.0 / bpm;
    for (i = 0; i < sc->nnotes; i++) {
        pg_note_t *e = &sc->ev[i];

        e->t = ((double)sc->countin + e->beat) * sc->beat_len;
        e->dur *= sc->beat_len;
        e->verdict = -1;
        if (e->flags & PF_HIT) {
            e->verdict = 0;
            sc->judged[sc->njudged++] = i;
        }
    }
    /* Notes that sound together are made quieter, as synth seq does it: a
     * chord is as loud as one note and never only distortion. */
    for (i = 0; i < sc->nnotes; i++) {
        pg_note_t *e = &sc->ev[i];

        together = 0;
        for (j = 0; j < sc->nnotes; j++)
            if (sc->ev[j].t < e->t + e->dur + 0.05 && e->t < sc->ev[j].t + sc->ev[j].dur + 0.05)
                together++;
        e->amp = e->vel / pt_sqrt((double)together);
    }
    return 0;
}
