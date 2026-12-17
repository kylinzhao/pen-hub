/* pg.h: what every part of pengame shares.
 *
 * pengame is the second freestanding program beside pentools: it plays a round
 * of one of the rhythm games (docs/research/plays/games.md §4). It is built the
 * way pentools is (build.sh) and uses the engine's arithmetic, memory helpers,
 * system calls and text; pt_synth.c's voices it compiles into pg_game.c,
 * because there they are static.
 */

#ifndef PG_H
#define PG_H

#include "../pentools/pt.h"

#define PG_VERSION "0.1"

/* What one score holds at the most. */
#define PG_EVENTS 1024 /* notes */
#define PG_PHASES 64 /* phases */
#define PG_TEXT 65536 /* bytes of a score's file, or of an events file */

/* The bits of a note's f (games.md §3). */
enum { PF_HIT = 1, PF_DEMO = 2, PF_ONHIT = 4, PF_SOFT = 8, PF_CUE = 16 };

/* The kinds of a round. */
enum { PK_LANES, PK_ECHO, PK_LINE };

/* The phases, in the order games.md writes them. */
enum { PH_COUNTIN, PH_LISTEN, PH_ANSWER, PH_PLAY, PH_DONE };
extern const char *const pg_phase_name[5];

typedef struct {
    double t; /* seconds in the sound: where it starts */
    double beat; /* the score's own time: beats after the count-in */
    double dur; /* seconds */
    double vel; /* 0 to 1 */
    double amp; /* the velocity over the square root of the notes that sound with it */
    int midi, lane, wave, flags; /* wave is one of pt.h's TB_ */
    int verdict; /* a judged note: 0 open, 1 perfect, 2 good, 3 miss; any other note: -1 */
} pg_note_t;

typedef struct {
    double beat; /* where the phase begins, from the first count-in click */
    int phase; /* PH_ */
} pg_phase_t;

typedef struct {
    int kind, crash; /* crash: a miss ends the run */
    int countin, bpb; /* beats of clicks first; beats in a bar */
    double bpm, len; /* beats a minute; the length of the scored part */
    double beat_len; /* seconds */
    int nnotes, njudged, nphases;
    pg_note_t ev[PG_EVENTS]; /* in the order of their times */
    int judged[PG_EVENTS]; /* the judged notes' indexes, in the score's order */
    pg_phase_t phase[PG_PHASES];
} pg_score_t;

/* pg_sys.c: what pengame asks of the system beyond pt_sys.c. */
i64 pg_wall_ms(void); /* CLOCK_REALTIME, as the page's Date.now() */
int pg_open_nb(const char *path); /* read-only and not blocking; -1 when it cannot be opened */
long pg_pread(int fd, void *buf, u64 n); /* from the start of the file, without moving; -1 when it failed */
int pg_grab(int fd); /* EVIOCGRAB on an event device: 0 when this program holds it */
int pg_poll(int fd, int timeout_ms); /* 1 when there is something to read, 0 at the end of the time */
int pg_ignore_pipe(void); /* a reader that went away is an error from write, not a signal */
long pg_read_file(const char *path, char *buf, u64 cap); /* the whole of a small file; -1 missing, -2 too big */

/* pg_keys.c: the two side keys, from whatever source, as key events. */
extern int pg_fast; /* fast=1: no waiting, the events file is the clock */
int pg_keys_open(void); /* 0, or -1 when there is nothing to read the keys with */
void pg_keys_wait(double now_ms, double until_ms); /* real time: until a key comes, or until */
void pg_keys_pump(double now_ms); /* reads what came by now and queues it */
int pg_keys_next(double *ms, int *code, int *value); /* the next event: when (monotonic ms from the
                                                     * start), which key (114 or 115), 1 down or 0 up */

/* pg_score.c: the score of a round. */
int pg_score_load(const char *path, pg_score_t *sc); /* 0, or 2 when the score is refused */

/* pg_game.c: a round, and the calibration. */
int game_run(void);
int calib_run(void);

#endif
