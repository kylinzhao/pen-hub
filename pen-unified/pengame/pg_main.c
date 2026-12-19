/* pg_main.c: pengame's commands.
 *
 *   pengame health
 *          {"ok":true,"pengame":"0.1"}
 *   pengame run score=FILE [keys=adc] [adc=PATH] [grab=1] [latency=456] [o=STATE]
 *            [r=16000] [pace=0.2] [pw=60] [gw=140] [quit_ms=1000] [hold_ms=1500]
 *            [events=FILE] [fast=1]
 *          A round: the score's sound on stdout for aplay, the keys read, the
 *          state file rewritten while it runs. Exit 2 and no sound when the
 *          score is refused or there is nothing to read the keys with.
 *   pengame calib [bpm=100] [seconds=10] [latency=456] [keys=adc] [adc=PATH] [grab=1]
 *            [o=STATE] [events=FILE] [fast=1]
 *          Clicks for the calibration; at the end the state says how far the
 *          presses were from the beats.
 *
 * Arguments are key=value after the command, as pentools takes them: one
 * without a value is a flag (arg_has).
 */

#include "pg.h"

int g_argc = 1;
char **g_argv;
static char *g_noargs[] = { "pengame" };
int pg_fast;

/* arg_streq, arg_atoi and arg_atof are pt_main.c's: the smallest copy of them,
 * because pt_synth.c, compiled into pg_game.c, calls them and pt_main.c, with
 * pentools' own main, is not linked. */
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

int main(int argc, char **argv)
{
    const char *cmd;
    int rc;

    g_argc = argc;
    g_argv = argv && argv[0] ? argv : g_noargs;
    cmd = argc >= 2 && argv[1] ? argv[1] : "";
    pg_fast = arg_num("fast", 0.0) > 0.5;
    if (arg_streq(cmd, "health")) {
        const char *answer = "{\"ok\":true,\"pengame\":\"" PG_VERSION "\"}\n";

        io_put(answer, strlen(answer));
        io_flush();
        return 0;
    }
    if (arg_streq(cmd, "run"))
        rc = argc >= 3 ? game_run() : 2;
    else if (arg_streq(cmd, "calib"))
        rc = argc >= 3 ? calib_run() : 2;
    else {
        const char *answer = "{\"ok\":false,\"error\":\"unknown_command\"}\n";

        io_put(answer, strlen(answer));
        io_flush();
        rc = 2;
    }
    return rc;
}
