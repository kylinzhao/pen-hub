/* pg_game.c: a round: the sound, the judging and the state file.
 *
 * Time. The sound goes out in blocks of 20 ms, each written when its time has
 * come pace seconds ahead of the speaker, as the metronome keeps it; for every
 * block the engine keeps the pair (monotonic ms m, sample n) of its writing.
 * A key that goes down at monotonic k is at the sample n + (k - m) rate / 1000,
 * and the ear hears latency milliseconds behind the writing: so the press is
 * judged at that sample's time in the sound minus latency, in beats after the
 * count-in. What the ear hears while a block is written is that block's time
 * minus latency; a note is a miss once the ear is gw past it. A block is made
 * in pieces of 5 ms with the keys read between them, so a press is dated
 * while the block is still being made, and the note it hits sounds from the
 * next piece.
 *
 * fast=1 keeps the same clock without waiting: the monotonic time of sample n
 * is n / rate - pace, the events file is the time, and every block is written
 * at once. The verdicts are those of a run in real time.
 *
 * The end. The done phase and half a second of tail: ended "ok". SIGTERM, both
 * keys down for quit_ms, either key down for hold_ms (the two keys of this pen
 * sit on one resistive ladder, so two of them down may read as a third
 * voltage: one key held long is the way out a hand can always take), or a
 * reader of the sound that went away: 60 ms of fade and ended "quit". A miss
 * in a score that says crash:1: the same fade and ended "crash".
 */

#include "pg.h"

/* pt_synth.c's voices, its sine table and its pacer are static, and pentools
 * must stay byte for byte what it is: its source is compiled here, where the
 * round's sound is made, instead of being linked; build.sh drops from the
 * binary what pengame does not call of it. */
#include "../pentools/pt_synth.c"

#define PG_GAIN 0.9 /* a piece's gain, as synth seq */
#define PG_TAIL 0.5 /* seconds of sound after the done phase */
#define PG_FADE 0.06 /* seconds a quit, a crash or a SIGTERM fades out */
#define PG_END_FADE 0.02 /* the last of a round's sound never ends on a click */
#define PG_STATE_MS 33.0 /* the state file is rewritten at least this often */
#define PG_DEAD_MS 20.0 /* nearer than this to its note, a press is neither early nor late */
#define PG_HITS 12 /* the beats of the last hits, kept for the page */
#define PG_PIECE_MS 5 /* a block is made in pieces of this many ms */

typedef struct {
    int note;
    double amp;
} pend_t;

typedef struct {
    pg_score_t *sc; /* the score, its verdicts written into it; a calibration has one with no notes */
    void (*press)(int lane, double k, double at); /* what a key that goes down does */
    void (*state)(double at); /* what the state file says */
    double beat_len, latency, pw, gw; /* seconds */
    double quit_ms;
    int fs, piece, block; /* samples */
    u64 total, end_fade; /* samples: the whole round, the end's fade */
    double m; /* the newest block: written at m ms, from sample n */
    u64 n;
    int next; /* the first event of the score that has not sounded */
    int click, clicks, bpb; /* the clicks before the notes: the next, how many, the beats in a bar */
    pend_t pend[64]; /* the voices that start with the next piece */
    int npend;
    int down[2]; /* 音量减 and 音量加: 1 while down */
    double both_since; /* when both went down, -1 while not both */
    double hold_ms; /* a key held this long ends the round; 0: never */
    double held_since[2]; /* when each key went down, -1 while up */
    int seq, combo, max_combo, perfect, good, miss, early, late;
    i64 score;
    int last_i, last_j; /* among the judged notes: the one judged last, and how */
    double last_d; /* ms, + late */
    double hits[PG_HITS]; /* beats, the oldest first */
    int nhits;
    double x; /* the line's place, beats */
    int x_still; /* 0 while the line moves; it stands still from the first state after the end */
    char ended; /* 0 while it runs; then o (ok), q (quit) or c (crash) */
    int fade_left, fade_n; /* samples left in a fade, and how many it had */
    double written; /* the ms of the last state file */
    double sum, sumsq; /* a calibration: the presses' distances from the beats, ms */
    int presses;
} game_t;

static game_t g;
static pacer_t pace; /* where the round's time starts, and how far ahead it writes */
static const char *g_state;

static double now_ms(void) /* monotonic ms from the start of the round */
{
    return pg_fast ? g.m : (double)(pt_mono_ns() - pace.t0) / 1e6;
}

/* The monotonic ms at which the block from sample n0 is due; in a fast run
 * it is also when that block is said to be written. */
static double block_ms(u64 n0)
{
    return (double)n0 * 1000.0 / (double)g.fs - pace.ahead * 1000.0;
}

/* Where a key that went down at monotonic ms k is in the sound, in seconds
 * from the first sample: at k the engine is writing the sample
 * n + (k - m) rate / 1000, and the ear hears latency behind the writing. */
static double heard(double at)
{
    return ((double)g.n + (at - g.m) * (double)g.fs / 1000.0) / (double)g.fs - g.latency;
}

static int phase_at(double beat) /* the phase the round is in at a beat from the first click */
{
    int i;

    for (i = 0; i + 1 < g.sc->nphases && g.sc->phase[i + 1].beat <= beat + 1e-9; i++)
        ;
    return g.sc->phase[i].phase;
}

/* The line's place in beats: it does not move before the notes or past done. */
static double line_x(double beat)
{
    double x = beat - (double)g.sc->countin;

    if (x < 0.0)
        x = 0.0;
    if (x > g.sc->len)
        x = g.sc->len;
    return x;
}

/* A number as a state file prints it: never -0 when it is within a step of 0. */
static double tidy(double v, double step)
{
    return v > -step && v < 0.0 ? 0.0 : v;
}

static int multiplier(int combo)
{
    return 1 + (combo > 30 ? 3 : combo / 10);
}

/* The state file of a round, one line, in the order of games.md §4: what the
 * ear hears at `at`, and how the round stands. acc and grade come once it has
 * ended. */
static void round_state(double at)
{
    static char json[PT_JSON_MAX];
    const pg_score_t *sc = g.sc;
    char ended = g.ended;
    sb_t b;
    double beat = heard(at) / g.beat_len, acc, x = 0.0;
    const char *grade = "D";
    int i, mult = sc->kind == PK_LANES ? multiplier(g.combo) : 1;
    i64 score = g.score;

    if (sc->kind == PK_LINE) {
        if (!g.x_still) { /* the line moves until the round ends, and then stands where it ended */
            g.x = line_x(beat);
            g.x_still = ended != 0;
        }
        x = g.x;
        score = (i64)x; /* the beats travelled */
    }
    b.p = json;
    b.n = 0;
    b.cap = (u64)sizeof(json);
    b.p[0] = 0;
    sb_lit(&b, "{\"seq\":");
    sb_i(&b, ++g.seq);
    sb_lit(&b, ",\"t\":");
    sb_f(&b, tidy(beat - (double)sc->countin, 0.0005), 3);
    sb_lit(&b, ",\"w\":");
    sb_i(&b, pg_wall_ms());
    sb_lit(&b, ",\"phase\":\"");
    sb_lit(&b, pg_phase_name[phase_at(beat)]);
    sb_lit(&b, "\",\"notes\":\"");
    for (i = 0; i < sc->njudged; i++)
        sb_ch(&b, (char)('0' + sc->ev[sc->judged[i]].verdict));
    sb_lit(&b, "\",\"combo\":");
    sb_i(&b, g.combo);
    sb_lit(&b, ",\"max_combo\":");
    sb_i(&b, g.max_combo);
    sb_lit(&b, ",\"score\":");
    sb_i(&b, score);
    sb_lit(&b, ",\"mult\":");
    sb_i(&b, mult);
    sb_lit(&b, ",\"perfect\":");
    sb_i(&b, g.perfect);
    sb_lit(&b, ",\"good\":");
    sb_i(&b, g.good);
    sb_lit(&b, ",\"miss\":");
    sb_i(&b, g.miss);
    sb_lit(&b, ",\"early\":");
    sb_i(&b, g.early);
    sb_lit(&b, ",\"late\":");
    sb_i(&b, g.late);
    sb_lit(&b, ",\"last\":{\"i\":");
    sb_i(&b, g.last_i);
    sb_lit(&b, ",\"j\":");
    sb_i(&b, g.last_j);
    sb_lit(&b, ",\"d\":");
    sb_f(&b, tidy(g.last_d, 0.5), 0);
    sb_lit(&b, "},\"hits\":[");
    for (i = 0; i < g.nhits; i++) {
        if (i)
            sb_ch(&b, ',');
        sb_f(&b, g.hits[i], 3);
    }
    sb_lit(&b, "],\"x\":");
    sb_f(&b, tidy(x, 0.0005), 3);
    sb_lit(&b, ",\"ended\":\"");
    if (ended == 'o')
        sb_lit(&b, "ok");
    else if (ended == 'q')
        sb_lit(&b, "quit");
    else if (ended == 'c')
        sb_lit(&b, "crash");
    sb_lit(&b, "\",\"total\":");
    sb_i(&b, sc->njudged);
    if (ended) {
        acc = sc->njudged > 0 ? ((double)g.perfect + (double)g.good * 0.5) / (double)sc->njudged : 0.0;
        acc = pt_floor(acc * 1000.0 + 0.5) / 1000.0; /* as printed, so the grade is read off the number */
        grade = acc >= 0.95 ? "S" : acc >= 0.90 ? "A" : acc >= 0.80 ? "B" : acc >= 0.65 ? "C" : "D";
        sb_lit(&b, ",\"acc\":");
        sb_f(&b, acc, 3);
        sb_lit(&b, ",\"grade\":\"");
        sb_lit(&b, grade);
        sb_ch(&b, '"');
    }
    sb_ch(&b, '}');
    pt_state_write(g_state, json);
    g.written = at;
}

/* The state file of a calibration: how many presses there were and how far
 * they were from the beats, while it runs and done at the end. */
static void calib_state(double at)
{
    static char json[160];
    sb_t b;
    double mean = g.presses > 0 ? g.sum / (double)g.presses : 0.0,
           var = g.presses > 0 ? g.sumsq / (double)g.presses - mean * mean : 0.0;

    b.p = json;
    b.n = 0;
    b.cap = (u64)sizeof(json);
    b.p[0] = 0;
    sb_lit(&b, "{\"ok\":true,\"done\":");
    sb_lit(&b, g.ended ? "true" : "false");
    sb_lit(&b, ",\"n\":");
    sb_i(&b, g.presses);
    sb_lit(&b, ",\"mean\":");
    sb_f(&b, tidy(mean, 0.05), 1);
    sb_lit(&b, ",\"sd\":");
    sb_f(&b, var > 0.0 ? pt_sqrt(var) : 0.0, 1);
    sb_ch(&b, '}');
    pt_state_write(g_state, json);
    g.written = at;
}

static void start(int note, double amp)
{
    const pg_note_t *e = &g.sc->ev[note];

    voice_start(voice_take(), e->midi, 0.0, e->wave, e->dur, amp);
}

/* A note that sounds from the next piece on: a hit, or a soft miss. */
static void pend(int note, double amp)
{
    if (g.npend < (int)(sizeof(g.pend) / sizeof(g.pend[0]))) {
        g.pend[g.npend].note = note;
        g.pend[g.npend].amp = amp;
        g.npend++;
    }
}

/* A key that went down at monotonic k in its lane. Of the open notes of the
 * lane (2 takes either key) whose window holds the press, the first in the
 * score takes it: 1 (perfect) within pw of its time, else 2 (good). A press
 * in no window is nothing: no count changes and last says j 0. A note with
 * bit 4 sounds from the next piece. */
static void judge(int lane, double k, double at)
{
    pg_score_t *sc = g.sc;
    double pos = heard(k), eps = 0.5 / (double)g.fs, d;
    pg_note_t *e = NULL;
    int i, hit = -1;

    for (i = 0; i < sc->njudged; i++) {
        pg_note_t *o = &sc->ev[sc->judged[i]];

        if (o->verdict != 0)
            continue;
        if (o->t - g.gw > pos + eps)
            break; /* the notes that follow are later still */
        if (o->lane != 2 && o->lane != lane)
            continue;
        if (pos <= o->t + g.gw + eps) {
            hit = sc->judged[i];
            e = o;
            break;
        }
    }
    if (hit < 0) {
        g.last_i = -1;
        g.last_j = 0;
        g.last_d = 0.0;
        g.state(at);
        return;
    }
    d = pos - e->t;
    e->verdict = pt_fabs(d) <= g.pw + eps ? 1 : 2;
    g.combo++;
    if (g.combo > g.max_combo)
        g.max_combo = g.combo;
    if (e->verdict == 1)
        g.perfect++;
    else
        g.good++;
    g.last_i = i;
    g.last_j = e->verdict;
    g.last_d = d * 1000.0;
    if (g.last_d < -PG_DEAD_MS - 1e-6)
        g.early++;
    else if (g.last_d > PG_DEAD_MS + 1e-6)
        g.late++;
    if (sc->kind == PK_LANES)
        g.score += (e->verdict == 1 ? 100 : 50) * multiplier(g.combo);
    else if (sc->kind == PK_ECHO)
        g.score += e->verdict == 1 ? 2 : 1;
    if (g.nhits == PG_HITS) { /* the oldest gives way */
        for (i = 1; i < PG_HITS; i++)
            g.hits[i - 1] = g.hits[i];
        g.nhits--;
    }
    g.hits[g.nhits++] = e->beat;
    if (e->flags & PF_ONHIT)
        pend(hit, e->amp);
    g.state(at);
}

/* The open notes whose window the ear has left at the heard position pos, in
 * seconds of the sound: misses. While the round runs (`live`) one that sounds
 * when hit sounds at a third of its velocity now, and in a score that says
 * crash the first of them ends the round. */
static void misses(double pos, double at, int live)
{
    pg_score_t *sc = g.sc;
    double eps = 0.5 / (double)g.fs;
    int i, any = 0;

    for (i = 0; i < sc->njudged; i++) {
        pg_note_t *e = &sc->ev[sc->judged[i]];

        if (e->verdict != 0)
            continue;
        if (e->t + g.gw > pos + eps)
            break;
        e->verdict = 3;
        g.combo = 0;
        g.miss++;
        g.last_i = i;
        g.last_j = 3;
        g.last_d = 0.0;
        if (live && (e->flags & PF_ONHIT) && (e->flags & PF_SOFT))
            pend(sc->judged[i], e->amp / 3.0);
        any = 1;
        if (live && sc->crash) {
            g.ended = 'c';
            break;
        }
    }
    if (any)
        g.state(at);
}

/* A key event of the source. Only the two volume keys have a lane; the other
 * keys of the pen change nothing. A key that is down already is not pressed
 * again (a repeat of a held key is 2), and a release that was not pressed is
 * nothing. */
static void on_key(double k, int code, int value)
{
    int lane = code == 114 ? 0 : code == 115 ? 1 : -1;

    if (lane < 0 || (value != 0 && value != 1) || g.ended)
        return;
    if (value == 1) {
        if (g.down[lane])
            return;
        g.down[lane] = 1;
        g.held_since[lane] = k;
        if (g.down[0] && g.down[1])
            g.both_since = k;
        g.press(lane, k, pg_fast ? k : now_ms());
    } else if (g.down[lane]) {
        g.down[lane] = 0;
        g.held_since[lane] = -1.0;
        g.both_since = -1.0;
    }
}

/* When the round is to end because a key is held: the nearest of the two. */
static double held_until(void)
{
    double until = 1e18;

    if (g.hold_ms <= 0.0)
        return until;
    for (int lane = 0; lane < 2; lane++)
        if (g.held_since[lane] >= 0.0 && g.held_since[lane] + g.hold_ms < until)
            until = g.held_since[lane] + g.hold_ms;
    return until;
}

/* Every key event read so far, in its turn; 1 once both keys have been down
 * for quit_ms, or one key for hold_ms. */
static int drain(double now)
{
    double k;
    int code, value;

    while (pg_keys_next(&k, &code, &value))
        on_key(k, code, value);
    if (g.both_since >= 0.0 && now - g.both_since >= g.quit_ms - 1e-6)
        return 1;
    return held_until() <= now + 1e-6;
}

/* Real time until the block from n0 is due: the keys are read as they come,
 * and the round ends when SIGTERM or the two keys say so. */
static void wait_for(u64 n0)
{
    double due = block_ms(n0);

    for (;;) {
        double now = now_ms(), until = due;

        pg_keys_pump(now);
        if (drain(now) || g_stop) {
            g.ended = 'q';
            return;
        }
        if (g.both_since >= 0.0 && g.both_since + g.quit_ms < until)
            until = g.both_since + g.quit_ms;
        if (held_until() < until)
            until = held_until();
        if (now >= until)
            return;
        pg_keys_wait(now, until);
    }
}

/* The samples n0 .. n0 + count into out as S16 LE. The voices that waited for
 * a piece start with it, then every click and every event at its sample's
 * time; the sum is limited, gained and faded. */
static void mix(u64 n0, int count, u8 *out)
{
    const pg_score_t *sc = g.sc;
    int i, s;

    for (i = 0; i < g.npend; i++)
        start(g.pend[i].note, g.pend[i].amp);
    g.npend = 0;
    for (s = 0; s < count; s++) {
        u64 n = n0 + (u64)s;
        double t = (double)n / (double)g.fs, acc = 0.0, fade = 1.0, y;
        u16 v;

        if (g.fade_left == 0) { /* while a fade runs nothing new starts */
            while (g.click < g.clicks && (double)g.click * g.beat_len <= t) {
                voice_start(voice_take(), 69, 0.0, TB_WOOD, 0.0, g.click % g.bpb == 0 ? 1.0 : 0.6);
                g.click++;
            }
            while (g.next < sc->nnotes && sc->ev[g.next].t <= t) {
                if (!(sc->ev[g.next].flags & PF_ONHIT))
                    start(g.next, sc->ev[g.next].amp);
                g.next++;
            }
        }
        for (i = 0; i < PT_VOICES; i++)
            if (g_voice[i].on)
                acc += voice_sample(&g_voice[i]);
        if (g.fade_left > 0)
            fade = (double)(g.fade_left - 1) / (double)g.fade_n;
        else if (g.total - n <= g.end_fade)
            fade = (double)(g.total - 1 - n) / (double)g.end_fade;
        y = softlim(acc) * PG_GAIN * fade;
        y *= 32767.0;
        if (y > 32767.0)
            y = 32767.0;
        else if (y < -32768.0)
            y = -32768.0;
        v = (u16)(i16)(y >= 0.0 ? y + 0.5 : y - 0.5);
        out[s * 2] = (u8)(v & 0xff);
        out[s * 2 + 1] = (u8)((v >> 8) & 0xff);
        if (g.fade_left > 0)
            g.fade_left--;
    }
}

/* One block out, in pieces with the keys read between them, so that a press
 * is dated while the block is still being made; when the round ends between
 * two pieces the block ends there. The pair of the block is kept for the
 * judging of what comes next. How many samples went out, or -1 when the
 * reader is gone. */
static int put_block(u64 n0, int count)
{
    static u8 out[(48000 / 50) * 2];
    int off;

    for (off = 0; off < count; off += g.piece) {
        int c = count - off < g.piece ? count - off : g.piece;
        double now = pg_fast ? block_ms(n0 + (u64)off) : now_ms();

        if (g.fade_left == 0 && now - g.written >= PG_STATE_MS) /* the page is told at least every 33 ms */
            g.state(now);
        mix(n0 + (u64)off, c, out + off * 2);
        if (pg_fast || g.fade_left > 0) /* a fade runs its course */
            continue;
        pg_keys_pump(now);
        if (!g.ended && (drain(now) || g_stop))
            g.ended = 'q';
        if (g.ended)
            break;
    }
    g.m = pg_fast ? block_ms(n0) : now_ms();
    g.n = n0;
    return pt_write(1, out, (u64)off * 2) == (long)off * 2 ? off : -1;
}

/* The end of a quit or a crash: the last state first, then 60 ms of fade, then
 * the last state again, so that it is there whatever happens to the reader. */
static void fade_out(u64 n0)
{
    int count;

    g.npend = 0;
    g.state(now_ms());
    g.fade_n = g.fade_left = (int)(PG_FADE * (double)g.fs);
    while (g.fade_left > 0) {
        count = g.fade_left < g.block ? g.fade_left : g.block;
        if (put_block(n0, count) < 0)
            break;
        n0 += (u64)g.block;
    }
    g.state(now_ms());
}

/* A round or a calibration begins here: the rate, the clocks, the windows,
 * and the two things that tell them apart. */
static void begin(pg_score_t *sc, void (*press)(int, double, double), void (*state)(double))
{
    memset(&g, 0, sizeof(g));
    g.sc = sc;
    g.press = press;
    g.state = state;
    g.fs = g_fs;
    g.piece = g_fs / (1000 / PG_PIECE_MS);
    g.block = g_fs / 50;
    g.latency = arg_num("latency", 456.0) / 1000.0;
    g.pw = arg_num("pw", 60.0) / 1000.0;
    g.gw = arg_num("gw", 140.0) / 1000.0;
    g.quit_ms = arg_num("quit_ms", 1000.0);
    if (g.latency < -1.0)
        g.latency = -1.0;
    if (g.latency > 2.0)
        g.latency = 2.0;
    if (g.pw < 0.0)
        g.pw = 0.0;
    if (g.pw > 1.0)
        g.pw = 1.0;
    if (g.gw < g.pw)
        g.gw = g.pw;
    if (g.gw > 5.0)
        g.gw = 5.0;
    if (g.quit_ms < 100.0)
        g.quit_ms = 100.0;
    g.hold_ms = arg_num("hold_ms", 1500.0);
    if (g.hold_ms < 0.0)
        g.hold_ms = 0.0;
    g.held_since[0] = g.held_since[1] = -1.0;
    g.end_fade = (u64)(PG_END_FADE * (double)g.fs);
    g.both_since = -1.0;
    g_stop = 0;
    (void)pt_on_term(on_term);
    (void)pg_ignore_pipe();
    pace_begin(&pace, (double)g.fs, arg_num("pace", 0.2));
    g.m = pg_fast ? block_ms(0) : 0.0; /* until the first block is out, sample 0 is being written */
    g.n = 0;
}

/* The round itself: block by block until the sound is out or the round ends.
 * It always ends with a last state, and exits 0. */
static int round_loop(void)
{
    double now;
    u64 n0 = 0;
    int count, gone = 0;

    g.state(now_ms()); /* the first line, before any sound */
    while (n0 < g.total && !g.ended) {
        if (pg_fast) {
            now = block_ms(n0); /* the clock of a fast run is the file's */
            pg_keys_pump(now);
            if (drain(now) || g_stop)
                g.ended = 'q';
        } else {
            wait_for(n0);
            now = now_ms();
        }
        if (g.ended)
            break;
        misses((double)n0 / (double)g.fs - g.latency, now, 1);
        if (g.ended)
            break;
        count = g.total - n0 < (u64)g.block ? (int)(g.total - n0) : g.block;
        count = put_block(n0, count);
        if (count < 0) { /* aplay stopped first */
            gone = 1;
            g.ended = 'q';
            break;
        }
        n0 += (u64)count;
    }
    if (!g.ended) { /* the tail is out: a note still open was never hit */
        g.ended = 'o';
        misses(1e9, now_ms(), 0);
        g.state(now_ms());
        return 0;
    }
    if (gone) {
        g.state(now_ms());
        return 0;
    }
    fade_out(n0);
    return 0;
}

int game_run(void)
{
    static pg_score_t score;
    const char *path = arg_str("score", "");

    g_state = arg_str("o", "");
    if (!path[0] || pg_score_load(path, &score) != 0 || pg_keys_open() != 0)
        return 2; /* refused: no sound */
    setup();
    begin(&score, judge, round_state);
    g.beat_len = score.beat_len;
    g.clicks = score.countin;
    g.bpb = score.bpb;
    g.total = (u64)((((double)score.countin + score.len) * score.beat_len + PG_TAIL) * (double)g.fs + 0.5);
    return round_loop();
}

/* A press of the calibration: how far it is from the nearest beat, in ms. */
static void calib_press(int lane, double k, double at)
{
    double b = heard(k) / g.beat_len, d = (b - pt_floor(b + 0.5)) * g.beat_len * 1000.0;

    (void)lane;
    g.presses++;
    g.sum += d;
    g.sumsq += d * d;
    g.state(at);
}

int calib_run(void)
{
    static pg_score_t no_score; /* only the clicks */
    double bpm = arg_num("bpm", 100.0), seconds = arg_num("seconds", 10.0);

    g_state = arg_str("o", "");
    if (pg_keys_open() != 0)
        return 2;
    setup();
    begin(&no_score, calib_press, calib_state);
    if (bpm < 20.0)
        bpm = 20.0;
    if (bpm > 400.0)
        bpm = 400.0;
    if (seconds < 1.0)
        seconds = 1.0;
    if (seconds > 120.0)
        seconds = 120.0;
    g.beat_len = 60.0 / bpm;
    g.clicks = (int)(seconds / g.beat_len + 1e-6);
    g.bpb = 4;
    g.total = (u64)(seconds * (double)g.fs + 0.5);
    return round_loop();
}
