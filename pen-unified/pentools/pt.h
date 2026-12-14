/* pt.h: what every part of pentools shares.
 *
 * pentools is the audio engine of the music plays: one program on the pen that
 * measures pitch, draws what it hears, makes tones, keeps time and changes
 * voices. The pen has no compiler and the Mac has no cross toolchain, so it is
 * built like libqthook.so, with no target headers and no libraries at all
 * (build.sh): the types come from the compiler's own macros, and the
 * arithmetic, the system calls and the string helpers are written here. The
 * same sources build on a Mac with PT_HOST for the tests; there pt_sys.c calls
 * the system's own functions instead of the raw Linux ones.
 */

#ifndef PT_H
#define PT_H

typedef __INT8_TYPE__ i8;
typedef __UINT8_TYPE__ u8;
typedef __INT16_TYPE__ i16;
typedef __UINT16_TYPE__ u16;
typedef __INT32_TYPE__ i32;
typedef __UINT32_TYPE__ u32;
typedef __INT64_TYPE__ i64;
typedef __UINT64_TYPE__ u64;

#define NULL ((void *)0)
#define PT_PI 3.14159265358979323846
#define PT_VERSION "0.2"

/* pt_math.c: no libm on the pen, so the arithmetic is here. */
double pt_sin(double x);
double pt_cos(double x);
double pt_sqrt(double x);
double pt_exp(double x);
double pt_log(double x);
double pt_tanh(double x);
double pt_floor(double x);
double pt_fabs(double x);
double pt_fmod(double a, double b);
double pt_atan2(double y, double x);

/* pt_libc.c: only in the pen build, where there is no libc to call. */
#ifdef PT_PEN
void *memcpy(void *dst, const void *src, u64 n);
void *memset(void *dst, int c, u64 n);
void *memmove(void *dst, const void *src, u64 n);
int memcmp(const void *a, const void *b, u64 n);
u64 strlen(const char *s);
#else
#include <string.h>
#endif

/* pt_sys.c: the few things pentools asks of the operating system. */
long pt_read(int fd, void *buf, u64 n);
long pt_write(int fd, const void *buf, u64 n);
int pt_open_read(const char *path); /* -1 when the file is missing */
int pt_open_new(const char *path); /* -1 when it cannot be written */
int pt_close(int fd);
int pt_rename(const char *from, const char *to); /* 0 when it worked */
i64 pt_mono_ns(void);
int pt_sleep_ns(i64 ns);
int pt_on_term(void (*on_term)(void)); /* SIGTERM (and SIGINT on a Mac) calls it */
void pt_exit(int code) __attribute__((noreturn));

/* pt_io.c: stdin and stdout as the shell pipelines see them, plus text. */
int io_byte(void); /* -1 at end of file */
int io_s16(i16 *out); /* one little-endian sample; 0 at end of file */
u64 io_all(u8 *dst, u64 cap); /* the whole of stdin, at most cap bytes */
void io_put(const void *p, u64 n);
void io_flush(void);
void io_samp(double v); /* one sample, clipped and written as S16 LE */
int pt_state_write(const char *path, const char *text); /* tmp file, then rename */
/* The value of `key=` in a small text file; 1 when found ("" for an empty one). */
int pt_cfg(const char *path, const char *key, char *out, int cap);

typedef struct {
    char *p;
    u64 n, cap;
} sb_t;
void sb_lit(sb_t *b, const char *s);
void sb_ch(sb_t *b, char c);
void sb_i(sb_t *b, i64 v);
void sb_f(sb_t *b, double v, int dec);
void sb_hex2(sb_t *b, u8 v);

/* A text of at most this many bytes is what a state file or an answer holds. */
#define PT_JSON_MAX 8192

/* pt_an.c: what pentools hears. */
#define PT_AN_FS 16000 /* analysis runs at this rate; faster input is averaged */
#define PT_AN_WIN 1024
#define PT_AN_TMAX 400
#define PT_AN_CHROMA 2048 /* the newest samples the scope reads for its chroma */
#define PT_AN_N (PT_AN_CHROMA + PT_AN_TMAX)

typedef struct {
    int seq;
    double t; /* seconds since the first sample */
    int on; /* 1 when a pitched, loud enough sound was found */
    double f; /* Hz, smoothed; 0 when off */
    double fraw; /* Hz as this frame measured it */
    double midi; /* 69 is A4 = a4 Hz */
    double midi_raw; /* the same before any smoothing */
    int midi_n; /* the nearest note */
    int cents; /* -50 to 50 from that note */
    char note[4]; /* "A2", "C#4" */
    double clar; /* 0 to 1, how periodic the sound is */
    double clar_half; /* the same for the octave above, when there was one */
    double rms;
    double peak;
    /* scope: the last 64 points of the wave and the loudness of the bands */
    int wave_n;
    int wave[64];
    int band_n;
    double band[32];
} pt_frame_t;

typedef struct {
    int fs, win, tmax, tmin, hop;
    double thr, min_rms, a4;
    double lp_a, hp_a; /* pre-filter coefficients, 0 when off */
    int dec, dec_n;
    double dec_acc, lp_y, hp_y, hp_x;
    float frame[PT_AN_N];
    int nframe;
    float hist[PT_AN_N];
    int nhist;
    u64 count;
    int seq;
    double med[5];
    int nmed;
    double smooth;
    int have_smooth;
    double d[PT_AN_TMAX + 1];
} pt_yin_t;

void yin_init(pt_yin_t *y, int fs, double min_hz, double max_hz, double thr, double min_rms,
              double lp_hz, double hp_hz, double a4);
int yin_push(pt_yin_t *y, i16 s, pt_frame_t *out); /* 1 when out holds a new frame */

/* pt_synth.c: what pentools plays. Every timbre is a table of harmonics. */
enum { TB_SINE, TB_ORGAN, TB_STRING, TB_PIANO, TB_PLUCK, TB_GUITAR, TB_TANPURA, TB_WOOD };
typedef struct {
    double t0; /* seconds from the start */
    double dur; /* seconds held */
    double hz; /* the frequency itself when > 0, else the note's */
    double vel; /* 0 to 1; 0 means the usual 0.8 */
    int midi;
} ev_t;
int synth_run(const char *cmd);
int metro_run(void);
int drone_run(void);
int arg_streq(const char *a, const char *b); /* the same text */
int arg_atoi(const char *s);
double arg_atof(const char *s);

/* pt_fx.c: the voice changer. */
int fx_list(void);
int fx_run(const char *name);
int fx_level(void);
int ts_stream(void); /* a transport stream in, its elementary stream out */
int fx_info(void);

int an_pitch(void);
int an_scope(void);
int an_hold(void);
int an_range(void);

/* pt_main.c: every command is `pentools <name> key=value ...`, and reads its
 * arguments from the program's own argv. */
extern int g_argc;
extern char **g_argv;
int main(int argc, char **argv);
double arg_num(const char *key, double dflt);
const char *arg_str(const char *key, const char *dflt);
int arg_has(const char *key);

#endif
