/* pt_main.c: pentools' commands.
 *
 *   pentools pitch  r=16000 min=55 max=2000 thr=0.15 rms=0.004 lp=0 hp=70 a4=440 o=<state.json> echo=0
 *          The pitch of the S16 LE mono on stdin, for a tuner. Every 20 ms
 *          the state file is rewritten with {"seq","t","on","f","fraw","midi",
 *          "n","note","cents","clar","rms","pk"}.
 *   pentools scope  r=16000 bands=24 o=<state.json> echo=0
 *          The same, and every 25 ms also "w" (64 points of the wave) and "b"
 *          (the loudness of the bands, 0..99): what the scope pages draw.
 *   pentools synth tone|chord|scale  timbre= notes= midi= note= f= style= dur= vol= r= a4=
 *          S16 LE mono on stdout, for aplay. notes is "60,64,67" or "C4,E4,G4";
 *          style is block, strum or arp.
 *   pentools metro bpm=120 beats=4 sub=1 vol=0.9 r= cfg=<ctrl> o=<state.json>
 *          Until the control file says stop=1. It reads it for bpm, beats, sub
 *          and vol four times a second, and writes which beat it is on.
 *   pentools drone timbre=sine|organ|string|tanpura midi=45 vol=0.5 r= cfg=<ctrl>
 *          Until stop=1; the note and the volume can change while it sounds.
 *   pentools fx <character> [raw=0]
 *          A WAV on stdin becomes the same words in that character's voice.
 *   pentools fx-list
 *          The characters, as JSON.
 *   pentools selftest
 *          What the arithmetic gives for known inputs, as JSON lines.
 *
 * Arguments are key=value; one without a value is a flag (arg_has).
 */

#include "pt.h"

int g_argc = 1;
char **g_argv;
static char *g_noargs[] = { "pentools" };

int arg_streq(const char *a, const char *b)
{
    while (*a && *a == *b) {
        a++;
        b++;
    }
    return *a == *b;
}

int arg_atoi(const char *s)
{
    int neg = 0, v = 0;

    while (*s == ' ' || *s == '\t')
        s++;
    if (*s == '-') {
        neg = 1;
        s++;
    } else if (*s == '+') {
        s++;
    }
    while (*s >= '0' && *s <= '9')
        v = v * 10 + (*s++ - '0');
    return neg ? -v : v;
}

double arg_atof(const char *s)
{
    int neg = 0;
    double v = 0.0, scale = 0.1;
    int e = 0, eneg = 0;

    while (*s == ' ' || *s == '\t')
        s++;
    if (*s == '-') {
        neg = 1;
        s++;
    } else if (*s == '+') {
        s++;
    }
    while (*s >= '0' && *s <= '9')
        v = v * 10.0 + (double)(*s++ - '0');
    if (*s == '.') {
        s++;
        while (*s >= '0' && *s <= '9') {
            v += (double)(*s++ - '0') * scale;
            scale *= 0.1;
        }
    }
    if (*s == 'e' || *s == 'E') {
        s++;
        if (*s == '-') {
            eneg = 1;
            s++;
        } else if (*s == '+') {
            s++;
        }
        while (*s >= '0' && *s <= '9')
            e = e * 10 + (*s++ - '0');
        v *= pt_exp((double)(eneg ? -e : e) * 0.69314718055994530942);
    }
    return neg ? -v : v;
}

/* Where `key=` stands among the arguments, or -1. */
static int arg_find(const char *key)
{
    int i;
    u64 k = strlen(key);

    for (i = 2; i < g_argc; i++)
        if (memcmp(g_argv[i], key, k) == 0 && g_argv[i][k] == '=')
            return i;
    return -1;
}

int arg_has(const char *key)
{
    return arg_find(key) >= 0;
}

double arg_num(const char *key, double dflt)
{
    int i = arg_find(key);

    return i < 0 ? dflt : arg_atof(g_argv[i] + strlen(key) + 1);
}

const char *arg_str(const char *key, const char *dflt)
{
    int i = arg_find(key);

    return i < 0 ? dflt : g_argv[i] + strlen(key) + 1;
}

static int selftest(void)
{
    static const double xs[] = { 0.0, 0.5, 1.0, 1.5, 3.14159265358979, 6.28318530717959, 12.5,
                                 -2.75, 100.0, 1234.5 };
    static const double logs[] = { 0.001, 0.5, 1.0, 2.0, 10.0, 440.0, 1e6 };
    char line[256];
    u32 i;

    for (i = 0; i < 10; i++) {
        sb_t b;

        b.p = line;
        b.n = 0;
        b.cap = (u64)sizeof(line);
        b.p[0] = 0;
        sb_lit(&b, "{\"x\":");
        sb_f(&b, xs[i], 15);
        sb_lit(&b, ",\"sin\":");
        sb_f(&b, pt_sin(xs[i]), 14);
        sb_lit(&b, ",\"cos\":");
        sb_f(&b, pt_cos(xs[i]), 14);
        sb_lit(&b, ",\"exp\":");
        sb_f(&b, pt_exp(xs[i] * 0.02 - 8.0), 14); /* kept small enough to print */
        sb_lit(&b, ",\"sqrt\":");
        sb_f(&b, pt_sqrt(pt_fabs(xs[i])), 14);
        sb_lit(&b, ",\"tanh\":");
        sb_f(&b, pt_tanh(xs[i]), 14);
        sb_ch(&b, '}');
        io_put(line, b.n);
        io_put("\n", 1);
    }
    for (i = 0; i < 7; i++) {
        sb_t b;

        b.p = line;
        b.n = 0;
        b.cap = (u64)sizeof(line);
        b.p[0] = 0;
        sb_lit(&b, "{\"x\":");
        sb_f(&b, logs[i], 15);
        sb_lit(&b, ",\"log\":");
        sb_f(&b, pt_log(logs[i]), 14);
        sb_ch(&b, '}');
        io_put(line, b.n);
        io_put("\n", 1);
    }
    {
        sb_t b;

        b.p = line;
        b.n = 0;
        b.cap = (u64)sizeof(line);
        b.p[0] = 0;
        sb_lit(&b, "{\"atan2\":[");
        sb_f(&b, pt_atan2(1.0, 1.0), 14);
        sb_ch(&b, ',');
        sb_f(&b, pt_atan2(-1.0, 0.2), 14);
        sb_ch(&b, ',');
        sb_f(&b, pt_atan2(0.3, -2.0), 14);
        sb_ch(&b, ',');
        sb_f(&b, pt_atan2(-5.0, -0.5), 14);
        sb_ch(&b, ',');
        sb_f(&b, pt_atan2(9.0, 0.01), 14);
        sb_lit(&b, "],\"fmt\":[");
        sb_f(&b, 123.456789, 2);
        sb_ch(&b, ',');
        sb_f(&b, -0.004, 3);
        sb_ch(&b, ',');
        sb_f(&b, 0.999, 1);
        sb_ch(&b, ',');
        sb_f(&b, 7.0, 0);
        sb_ch(&b, ',');
        sb_f(&b, 440.0, 2);
        sb_ch(&b, ']');
        sb_ch(&b, '}');
        io_put(line, b.n);
    }
    io_put("\n", 1);
    io_flush();
    return 0;
}

int main(int argc, char **argv)
{
    const char *cmd;
    int rc;

    g_argc = argc;
    g_argv = argv && argv[0] ? argv : g_noargs;
    cmd = argc >= 2 && argv[1] ? argv[1] : "";
    if (arg_streq(cmd, "pitch"))
        rc = an_pitch();
    else if (arg_streq(cmd, "scope"))
        rc = an_scope();
    else if (arg_streq(cmd, "analyz") && argc >= 3 && arg_streq(argv[2], "hold"))
        rc = an_hold();
    else if (arg_streq(cmd, "analyz") && argc >= 3 && arg_streq(argv[2], "range"))
        rc = an_range();
    else if (arg_streq(cmd, "synth")) /* synth metro and synth drone keep their own loops */
        rc = argc < 3 ? 2
           : arg_streq(argv[2], "metro") ? metro_run()
           : arg_streq(argv[2], "drone") ? drone_run()
                                         : synth_run(argv[2]);
    else if (arg_streq(cmd, "metro"))
        rc = metro_run();
    else if (arg_streq(cmd, "drone"))
        rc = drone_run();
    else if (arg_streq(cmd, "fx"))
        rc = argc >= 3 ? fx_run(argv[2]) : 2;
    else if (arg_streq(cmd, "fx-list"))
        rc = fx_list();
    else if (arg_streq(cmd, "level"))
        rc = fx_level();
    else if (arg_streq(cmd, "info"))
        rc = fx_info();
    else if (arg_streq(cmd, "ts"))
        rc = ts_stream();
    else if (arg_streq(cmd, "selftest"))
        rc = selftest();
    else {
        const char *answer = arg_streq(cmd, "health")
                                 ? "{\"ok\":true,\"pentools\":\"" PT_VERSION "\"}\n"
                                 : "{\"ok\":false,\"error\":\"unknown_command\"}\n";

        io_put(answer, strlen(answer));
        rc = arg_streq(cmd, "health") ? 0 : 2;
    }
    io_flush();
    return rc;
}
