/* pt_io.c: stdin and stdout as the shell pipelines see them, and text.
 *
 * pentools is a filter. What it hears comes in on stdin as S16 LE mono, from
 * arecord or from the radio pipeline; what it plays goes out on stdout the same
 * way, to aplay. A state file is how it talks to the screen while it runs: the
 * page polls it through the hook, so every write is whole (a temporary name
 * and a rename) and no reader ever sees half a file.
 */

#include "pt.h"

static u8 in_buf[16384];
static int in_pos, in_len, in_eof;
static u8 out_buf[16384];
static int out_len;

int io_byte(void)
{
    long r;

    if (in_pos >= in_len) {
        if (in_eof)
            return -1;
        r = pt_read(0, in_buf, (u64)sizeof(in_buf));
        if (r <= 0) {
            in_eof = 1;
            return -1;
        }
        in_len = (int)r;
        in_pos = 0;
    }
    return in_buf[in_pos++];
}

int io_s16(i16 *out)
{
    int a = io_byte(), b;

    if (a < 0)
        return 0;
    b = io_byte();
    if (b < 0)
        return 0;
    *out = (i16)((u16)a | ((u16)b << 8));
    return 1;
}

u64 io_all(u8 *dst, u64 cap)
{
    u64 n = 0;
    int c;

    while (n < cap) {
        c = io_byte();
        if (c < 0)
            break;
        dst[n++] = (u8)c;
    }
    return n;
}

void io_flush(void)
{
    if (out_len > 0) {
        /* A reader that went away (aplay stopped) ends the program quietly. */
        if (pt_write(1, out_buf, (u64)out_len) < 0)
            pt_exit(0);
        out_len = 0;
    }
}

void io_put(const void *p, u64 n)
{
    const u8 *s = p;

    while (n--) {
        out_buf[out_len++] = *s++;
        if (out_len == (int)sizeof(out_buf))
            io_flush();
    }
}

/* One sample from -1 to 1, clipped and written as S16 LE. */
void io_samp(double v)
{
    u8 b[2];
    i16 s;

    v *= 32767.0;
    if (v > 32767.0)
        v = 32767.0;
    else if (v < -32768.0)
        v = -32768.0;
    s = (i16)(v >= 0.0 ? v + 0.5 : v - 0.5);
    b[0] = (u8)((u16)s & 0xff);
    b[1] = (u8)(((u16)s >> 8) & 0xff);
    io_put(b, 2);
}

int pt_state_write(const char *path, const char *text)
{
    char tmp[600];
    u64 n, i;
    int fd;
    long rc;

    if (!path || !path[0])
        return 0;
    n = strlen(path);
    if (n + 5 >= (u64)sizeof(tmp))
        return -1;
    for (i = 0; i <= n; i++)
        tmp[i] = path[i];
    tmp[n] = '.';
    tmp[n + 1] = 't';
    tmp[n + 2] = 'm';
    tmp[n + 3] = 'p';
    tmp[n + 4] = 0;
    fd = pt_open_new(tmp);
    if (fd < 0)
        return -1;
    rc = pt_write(fd, text, strlen(text));
    pt_close(fd);
    if (rc < 0)
        return -1;
    return pt_rename(tmp, path);
}

void sb_ch(sb_t *b, char c)
{
    if (b->n + 1 < b->cap)
        b->p[b->n++] = c;
    b->p[b->n] = 0;
}

void sb_lit(sb_t *b, const char *s)
{
    while (*s)
        sb_ch(b, *s++);
}

void sb_i(sb_t *b, i64 v)
{
    char rev[24];
    u64 m;
    int n = 0, i;

    if (v < 0) {
        sb_ch(b, '-');
        m = (u64)(-(v + 1)) + 1; /* the absolute value, also for the smallest i64 */
    } else {
        m = (u64)v;
    }
    if (m == 0)
        rev[n++] = '0';
    while (m > 0 && n < (int)sizeof(rev)) {
        rev[n++] = (char)('0' + (int)(m % 10));
        m /= 10;
    }
    for (i = n - 1; i >= 0; i--)
        sb_ch(b, rev[i]);
}

/* A double with dec places after the point; a value that is not a number is 0. */
void sb_f(sb_t *b, double v, int dec)
{
    double scale = 1.0;
    char digits[18];
    i64 ip, fr;
    int i;

    if (!(v == v) || v > 1e15 || v < -1e15) {
        sb_lit(b, "0");
        return;
    }
    if (v < 0.0) {
        sb_ch(b, '-');
        v = -v;
    }
    if (dec > (int)sizeof(digits))
        dec = (int)sizeof(digits);
    for (i = 0; i < dec; i++)
        scale *= 10.0;
    v += 0.5 / scale;
    ip = (i64)v;
    fr = dec > 0 ? (i64)((v - (double)ip) * scale) : 0;
    if (fr >= (i64)scale) { /* the fraction rounded up to a whole number */
        fr = 0;
        ip += 1;
    }
    sb_i(b, ip);
    if (dec <= 0)
        return;
    sb_ch(b, '.');
    for (i = dec - 1; i >= 0; i--) {
        digits[i] = (char)('0' + (int)(fr % 10));
        fr /= 10;
    }
    for (i = 0; i < dec; i++)
        sb_ch(b, digits[i]);
}

void sb_hex2(sb_t *b, u8 v)
{
    static const char hex[] = "0123456789abcdef";

    sb_ch(b, hex[v >> 4]);
    sb_ch(b, hex[v & 15]);
}

/* The value of `key=value` in a small control file, one entry a line. The page
 * cannot write: it asks a pen_cmd verb to change the file, and the sound that
 * is running picks the change up at its next beat. */
int pt_cfg(const char *path, const char *key, char *out, int cap)
{
    static char text[4096];
    u64 klen, i, n;
    long got;
    int fd;

    out[0] = 0;
    if (!path || !path[0] || cap < 1)
        return 0;
    fd = pt_open_read(path);
    if (fd < 0)
        return 0;
    got = pt_read(fd, text, (u64)sizeof(text) - 1);
    pt_close(fd);
    if (got <= 0)
        return 0;
    n = (u64)got;
    text[n] = 0;
    klen = strlen(key);
    for (i = 0; i + klen < n; i++) {
        if ((i == 0 || text[i - 1] == '\n') && memcmp(text + i, key, klen) == 0 &&
            text[i + klen] == '=') {
            u64 j = i + klen + 1, o = 0;

            while (j < n && text[j] != '\n' && text[j] != '\r' && o + 1 < (u64)cap)
                out[o++] = text[j++];
            out[o] = 0;
            return 1;
        }
    }
    return 0;
}
