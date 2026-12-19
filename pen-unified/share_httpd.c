/* share_httpd.c: the share server of the recorder on the TR205 pen.
 *
 *   sharehttpd <ipv4> <port> <token> <recordings-dir> <page.html> [idle-seconds]
 *
 * A phone on the pen's Wi-Fi opens http://<ip>:<port>/<token>/ and plays and
 * downloads the recordings on the pen. Everything it can ask for is in
 * docs/research/recorder.md section 4, and tests/test_share_httpd.py and
 * tests/test_share_api.py hold this program to it on the computer's own build.
 *
 * Built for the pen (aarch64 Linux) from macOS with Apple clang and rust-lld,
 * the way pen-unified/build.sh builds libqthook.so: no target headers, no libc,
 * no start files. pen-unified/share_build.sh does it. The same source builds on
 * a Mac with `cc -DPT_HOST`, where libc's calls sit behind the same names.
 *
 * The parent does one thing, accept, and gives each connection a child: a child
 * answers one request and exits, so a browser's idle second connection holds
 * nobody up. The idle rule lives in the parent alone. The program prints
 * nothing, and writes a file only when a phone asks it to delete a recording:
 * the index is replaced whole, through a temporary name and a rename.
 */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;
typedef long i64;

/* An IPv4 socket address as the wire has it: family, port, address, padding. */
struct sockaddr_in_x {
    u16 family;
    u16 port;
    u32 addr;
    u8 zero[8];
};

#ifdef PT_HOST

#include <errno.h>
#include <netinet/in.h>
#include <stdio.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

extern char **environ;

#else

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT 0100
#define O_TRUNC 01000
#define SEEK_SET 0
#define SEEK_END 2
#define AF_INET 2
#define SOCK_STREAM 1
#define SOCK_CLOEXEC 0x80000
#define SOL_SOCKET 1
#define SO_REUSEADDR 2
#define SO_RCVTIMEO 20
#define POLLIN 1
#define POLLOUT 4
#define WNOHANG 1
#define SIGPIPE 13
#define SIGTERM 15
#define SIGCHLD 17
#define EINTR 4
#define EAGAIN 11
#define F_GETFL 3
#define F_SETFL 4
#define O_NONBLOCK_X 04000
#define SA_RESTORER 0x04000000
#define CLOCK_MONOTONIC 1

struct timeval_x {
    i64 sec;
    i64 usec;
};

struct timespec_x {
    i64 sec;
    i64 nsec;
};

struct pollfd_x {
    int fd;
    short events;
    short revents;
};

struct sigaction_x {
    u64 handler;
    u64 flags;
    u64 restorer;
    u64 mask;
};

/* Linux aarch64, the numbers of asm-generic/unistd.h. */
static long sc(long nr, long a, long b, long c, long d, long e, long f)
{
    register long x8 __asm__("x8") = nr;
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    register long x5 __asm__("x5") = f;

    __asm__ volatile ("svc #0"
                      : "+r"(x0)
                      : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5)
                      : "memory", "cc");
    return x0;
}

/* The compiler asks for these even with -fno-builtin. */
void *memset(void *d, int c, unsigned long n)
{
    unsigned char *p = d;
    while (n--)
        *p++ = (unsigned char)c;
    return d;
}

void *memcpy(void *d, const void *s, unsigned long n)
{
    unsigned char *p = d;
    const unsigned char *q = s;
    while (n--)
        *p++ = *q++;
    return d;
}

static long s_read(int fd, void *buf, u64 n)
{
    return sc(63, fd, (long)buf, (long)n, 0, 0, 0);
}

static long s_write(int fd, const void *buf, u64 n)
{
    return sc(64, fd, (long)buf, (long)n, 0, 0, 0);
}

static int s_open_read(const char *path)
{
    return (int)sc(56, AT_FDCWD, (long)path, O_RDONLY, 0, 0, 0);
}

static int s_open_new(const char *path)
{
    return (int)sc(56, AT_FDCWD, (long)path, O_WRONLY | O_CREAT | O_TRUNC, 0644, 0, 0);
}

static int s_open_lock(const char *path)
{
    int fd = (int)sc(56, AT_FDCWD, (long)path, O_WRONLY | O_CREAT, 0644, 0, 0);
    if (fd >= 0 && sc(32, fd, 2, 0, 0, 0, 0) != 0) { /* flock(LOCK_EX) */
        sc(57, fd, 0, 0, 0, 0, 0);
        return -1;
    }
    return fd;
}

static int s_close(int fd)
{
    return (int)sc(57, fd, 0, 0, 0, 0, 0);
}

static i64 s_lseek(int fd, i64 off, int whence)
{
    return sc(62, fd, off, whence, 0, 0, 0);
}

static int s_unlink(const char *path)
{
    return (int)sc(35, AT_FDCWD, (long)path, 0, 0, 0, 0);
}

static int s_rename(const char *from, const char *to)
{
    return (int)sc(38, AT_FDCWD, (long)from, AT_FDCWD, (long)to, 0, 0);
}

static int s_socket(void)
{
    return (int)sc(198, AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0, 0, 0, 0);
}

static int s_reuse(int fd)
{
    int one = 1;
    return (int)sc(105, fd, SOL_SOCKET, SO_REUSEADDR, (long)&one, 4, 0);
}

static int s_bind(int fd, const struct sockaddr_in_x *addr)
{
    return (int)sc(200, fd, (long)addr, sizeof(*addr), 0, 0, 0);
}

static int s_listen(int fd)
{
    return (int)sc(201, fd, 8, 0, 0, 0, 0);
}

static int s_accept(int fd)
{
    return (int)sc(242, fd, 0, 0, 0, 0, 0);
}

static int s_connect(int fd, const struct sockaddr_in_x *addr)
{
    return (int)sc(203, fd, (long)addr, sizeof(*addr), 0, 0, 0);
}

static int s_timeout(int fd, int seconds)
{
    struct timeval_x tv;
    tv.sec = seconds;
    tv.usec = 0;
    return (int)sc(105, fd, SOL_SOCKET, SO_RCVTIMEO, (long)&tv, sizeof(tv), 0);
}

/* Whether a poll that returned nothing was only interrupted by a child that ended. */
static int s_eintr(long ready)
{
    return ready == -EINTR;
}

/* aarch64 has no poll, only ppoll: the timeout is a timespec, not a count of
 * milliseconds. On the real pen the first build passed the count where the
 * kernel wanted an address, poll failed at once and the parent never accepted. */
static int s_send_timeout(int fd, int seconds)
{
    struct timeval_x tv;
    tv.sec = seconds;
    tv.usec = 0;
    return (int)sc(105, fd, SOL_SOCKET, 21 /* SO_SNDTIMEO */, (long)&tv, sizeof(tv), 0);
}

/* Whether the socket can take more, after at most `ms`: over 0 when it can. */
/* A non-blocking socket, and back: a file is sent without ever waiting inside
 * a write. */
static int s_nonblock(int fd, int on)
{
    long flags = sc(25, fd, F_GETFL, 0, 0, 0, 0);
    if (flags < 0)
        return -1;
    return (int)sc(25, fd, F_SETFL, on ? flags | O_NONBLOCK_X : flags & ~O_NONBLOCK_X, 0, 0, 0);
}

static int s_would_block(long wrote)
{
    return wrote == -EAGAIN;
}

static long s_wait_writable(int fd, int ms)
{
    struct pollfd_x p;
    struct timespec_x ts;
    p.fd = fd;
    p.events = POLLOUT;
    p.revents = 0;
    ts.sec = ms / 1000;
    ts.nsec = (i64)(ms % 1000) * 1000000;
    return sc(73, (long)&p, 1, (long)&ts, 0, 0, 0);
}

static long s_poll(int fd, int ms)
{
    struct pollfd_x p;
    struct timespec_x ts;
    p.fd = fd;
    p.events = POLLIN;
    p.revents = 0;
    ts.sec = ms / 1000;
    ts.nsec = (i64)(ms % 1000) * 1000000;
    return sc(73, (long)&p, 1, (long)&ts, 0, 0, 0);
}

static void s_sleep_ms(int ms)
{
    struct timespec_x ts;
    ts.sec = ms / 1000;
    ts.nsec = (i64)(ms % 1000) * 1000000;
    sc(101, (long)&ts, 0, 0, 0, 0, 0);
}

static u64 s_now_ms(void)
{
    struct timespec_x ts;
    sc(113, CLOCK_MONOTONIC, (long)&ts, 0, 0, 0, 0);
    return (u64)ts.sec * 1000 + (u64)ts.nsec / 1000000;
}

static int s_fork(void)
{
    return (int)sc(220, 17 /* SIGCHLD */, 0, 0, 0, 0, 0);
}

static long s_wait_any(void)
{
    int status = 0;
    return sc(260, -1, (long)&status, WNOHANG, 0, 0, 0);
}

static int s_alive(int pid)
{
    return sc(129, pid, 0, 0, 0, 0, 0) == 0;
}

static int s_pid(void)
{
    return (int)sc(172, 0, 0, 0, 0, 0, 0);
}

static void s_exit(int code)
{
    for (;;)
        sc(94, code, 0, 0, 0, 0, 0);
}

/* The room left on the recordings directory: Linux's struct statfs, every
 * field a long on aarch64. f_bsize is the second field, f_bavail the fifth. */
static long s_free_bytes(const char *path)
{
    long buf[16];
    if (sc(43, (long)path, (long)buf, 0, 0, 0, 0) != 0)
        return -1;
    return buf[1] * buf[4];
}

void term_restorer(void); /* defined below in assembly */
__asm__(".global term_restorer\n"
        "term_restorer:\n"
        "    mov x8, #139\n" /* rt_sigreturn */
        "    svc #0");

static void s_on_term(void (*handler)(int))
{
    struct sigaction_x sa;
    /* aarch64 hands the return from a handler to a restorer the caller names. */
    sa.handler = (u64)handler;
    sa.flags = SA_RESTORER;
    sa.restorer = (u64)term_restorer;
    sa.mask = 0;
    sc(134, SIGTERM, (long)&sa, 0, 8, 0, 0);
    /* A browser that goes away in the middle of a file must not kill the child. */
    sa.handler = 1; /* SIG_IGN */
    sc(134, SIGPIPE, (long)&sa, 0, 8, 0, 0);
    /* A child that ends breaks the parent's poll, so a finished child is gathered
     * at once and its place is free for the next connection. */
    sa.handler = (u64)handler;
    sc(134, SIGCHLD, (long)&sa, 0, 8, 0, 0);
}

#endif /* not PT_HOST */

#ifdef PT_HOST

static long s_read(int fd, void *buf, u64 n)
{
    return read(fd, buf, n);
}

static long s_write(int fd, const void *buf, u64 n)
{
    return write(fd, buf, n);
}

static int s_open_read(const char *path)
{
    return open(path, O_RDONLY);
}

static int s_open_new(const char *path)
{
    return open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
}

static int s_open_lock(const char *path)
{
    int fd = open(path, O_WRONLY | O_CREAT, 0644);
    if (fd >= 0 && flock(fd, LOCK_EX) != 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static int s_close(int fd)
{
    return close(fd);
}

static i64 s_lseek(int fd, i64 off, int whence)
{
    return lseek(fd, off, whence);
}

static int s_unlink(const char *path)
{
    return unlink(path);
}

static int s_rename(const char *from, const char *to)
{
    return rename(from, to);
}

static int s_socket(void)
{
    return socket(AF_INET, SOCK_STREAM, 0);
}

static int s_reuse(int fd)
{
    int one = 1;
    return setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
}

static int s_bind(int fd, const struct sockaddr_in_x *addr)
{
    struct sockaddr_in in;
    memset(&in, 0, sizeof(in));
    in.sin_family = AF_INET;
    in.sin_port = addr->port;
    in.sin_addr.s_addr = addr->addr;
    return bind(fd, (struct sockaddr *)&in, sizeof(in));
}

static int s_listen(int fd)
{
    return listen(fd, 8);
}

static int s_accept(int fd)
{
    return accept(fd, 0, 0);
}

static int s_connect(int fd, const struct sockaddr_in_x *addr)
{
    struct sockaddr_in in;
    memset(&in, 0, sizeof(in));
    in.sin_family = AF_INET;
    in.sin_port = addr->port;
    in.sin_addr.s_addr = addr->addr;
    return connect(fd, (struct sockaddr *)&in, sizeof(in));
}

static int s_timeout(int fd, int seconds)
{
    struct timeval tv;
    tv.tv_sec = seconds;
    tv.tv_usec = 0;
    return setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
}

static int s_send_timeout(int fd, int seconds)
{
    struct timeval tv;
    tv.tv_sec = seconds;
    tv.tv_usec = 0;
    return setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
}

#define O_NONBLOCK_X 0x0004

static int s_nonblock(int fd, int on)
{
    int flags = fcntl(fd, F_GETFL, 0);
    if (flags < 0)
        return -1;
    return fcntl(fd, F_SETFL, on ? flags | O_NONBLOCK_X : flags & ~O_NONBLOCK_X);
}

static int s_would_block(long wrote)
{
    return wrote < 0 && errno == EAGAIN;
}

static long s_wait_writable(int fd, int ms)
{
    struct pollfd p;
    p.fd = fd;
    p.events = POLLOUT;
    p.revents = 0;
    return poll(&p, 1, ms);
}

static long s_poll(int fd, int ms)
{
    struct pollfd p;
    p.fd = fd;
    p.events = POLLIN;
    p.revents = 0;
    return poll(&p, 1, ms);
}

static void s_sleep_ms(int ms)
{
    struct timespec ts;
    ts.tv_sec = ms / 1000;
    ts.tv_nsec = (long)(ms % 1000) * 1000000;
    nanosleep(&ts, 0);
}

static u64 s_now_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (u64)ts.tv_sec * 1000 + (u64)ts.tv_nsec / 1000000;
}

static int s_fork(void)
{
    return (int)fork();
}

static long s_wait_any(void)
{
    int status = 0;
    return wait4(-1, &status, WNOHANG, 0);
}

static int s_alive(int pid)
{
    return kill(pid, 0) == 0;
}

static int s_pid(void)
{
    return (int)getpid();
}

static void s_exit(int code)
{
    _exit(code);
}

static long s_free_bytes(const char *path)
{
    struct statvfs v;
    if (statvfs(path, &v) != 0)
        return -1;
    return (long)v.f_bsize * (long)v.f_bavail;
}

static int s_eintr(long ready)
{
    return ready < 0 && errno == EINTR;
}

static void s_on_term(void (*handler)(int))
{
    signal(SIGTERM, handler);
    signal(SIGPIPE, SIG_IGN);
    signal(SIGCHLD, handler); /* its return is empty: it only breaks the poll */
}

#endif /* PT_HOST */

/* From here on both builds are one program. */

#define HEAD_MAX 8192
#define BODY_MAX 512
#define FILE_BUF 32768
#define INDEX_MAX (1024 * 1024)
#define PAGE_MAX (1024 * 1024)
#define ROWS_MAX 200
#define SIGTERM_VALUE 15
#define KIDS_MAX 12  /* connections served at once: a browser opens six, a guesser opens more */
#define DIGITS_MAX 20 /* a number in the table is read only as long as one that fits */
#define ID_MAX 64
#define NAME_MAX_X 255
#define PATH_MAX_X 1024
#define REQUEST_SECONDS 5000
#ifndef STALL_SECONDS /* thirty on the pen; the tests build it short */
#define STALL_SECONDS 30
#endif
#define WRONG_TOKEN_MS 1000
#define POLL_MS 1000
#define HOOK_PORT 18791        /* the hook's loopback server, inside the stock app; HOOK_PORT in the
                                 * environment names another, for the tests on a Mac */
#define HOOK_MS 10000          /* how long a verb may take: lib-add reads the file's tag */
#define HOOK_MAX 8192          /* the hook answers at most this (qt_load_hook.c: out[8192]) */
#define UPLOAD_MAX (32ull * 1024 * 1024) /* the largest file api/upload takes */
#define UPLOAD_FREE (20ull * 1024 * 1024) /* room that must stay after it */
#define UPLOAD_SECONDS 600     /* a phone on Wi-Fi: 32 MB in ten minutes is slow enough */
#define PART_NAME "abcdefgh"   /* a part's name: eight of a-z0-9 */

static char g_dir[PATH_MAX_X];
static char g_music[PATH_MAX_X];   /* the library's folder (MUSIC_DIR), "" when the server has none */
static long g_hook_port = HOOK_PORT;
static char g_page_path[PATH_MAX_X];
static char g_work[PATH_MAX_X];
static char g_index[PATH_MAX_X + 32];
static char g_base[80];
static char g_head[HEAD_MAX + BODY_MAX];
static char g_index_buf[INDEX_MAX];
static char g_table[INDEX_MAX];
static char g_page_buf[PAGE_MAX];
static char g_file_buf[FILE_BUF];
static char g_json[ROWS_MAX * (ID_MAX + NAME_MAX_X + 128) + 128]; /* a row is 41 marks and three numbers */
static char g_hook[HOOK_MAX];  /* the hook's last answer, as its body */
#define UPLOAD_NAME_MAX 1024
static char g_upload_name[UPLOAD_NAME_MAX]; /* the file's name on the phone, as X-Filename of an upload, decoded */

static u64 xlen(const char *s)
{
    u64 n = 0;
    while (s[n])
        n++;
    return n;
}

static int xsame(const char *a, const char *b, u64 n)
{
    u64 i;
    for (i = 0; i < n; i++)
        if (a[i] != b[i])
            return 0;
    return 1;
}

static int xprefix(const char *s, const char *prefix)
{
    return xsame(s, prefix, xlen(prefix));
}

/* "range" against "Range: bytes=0-1": the name in any case, then a colon. */
static int xheader(const char *line, const char *name)
{
    u64 i;
    for (i = 0; name[i]; i++) {
        char c = line[i];
        if (c >= 'A' && c <= 'Z')
            c = (char)(c + 32);
        if (c != name[i])
            return 0;
    }
    return line[i] == ':';
}

static u64 fmt_u(char *out, u64 v)
{
    char rev[24];
    int n = 0, i;
    if (v == 0) {
        out[0] = '0';
        return 1;
    }
    while (v > 0 && n < 24) {
        rev[n++] = (char)('0' + (v % 10));
        v /= 10;
    }
    for (i = 0; i < n; i++)
        out[i] = rev[n - 1 - i];
    return (u64)n;
}

static void putn(char *out, u64 *n, const char *s, u64 len)
{
    while (len--)
        out[(*n)++] = *s++;
}

static void put(char *out, u64 *n, const char *s)
{
    putn(out, n, s, xlen(s));
}

static void put_u(char *out, u64 *n, u64 v)
{
    *n += fmt_u(out + *n, v);
}

static long write_all(int fd, const char *buf, u64 n)
{
    u64 done = 0;
    while (done < n) {
        long r = s_write(fd, buf + done, n - done);
        if (r <= 0)
            return -1;
        done += (u64)r;
    }
    return (long)done;
}

static const char *phrase(int status)
{
    switch (status) {
    case 200:
        return "OK";
    case 206:
        return "Partial Content";
    case 400:
        return "Bad Request";
    case 404:
        return "Not Found";
    case 405:
        return "Method Not Allowed";
    case 413:
        return "Payload Too Large";
    case 416:
        return "Range Not Satisfiable";
    default:
        return "";
    }
}

static const char NOT_FOUND[] = "{\"ok\":false,\"error\":\"not_found\"}";
static const char UNKNOWN_ID[] = "{\"ok\":false,\"error\":\"unknown_id\"}";
static const char BAD_REQUEST[] = "{\"ok\":false,\"error\":\"bad_request\"}";
static const char TOO_LARGE[] = "{\"ok\":false,\"error\":\"too_large\"}";
static const char NOT_ALLOWED[] = "{\"ok\":false,\"error\":\"method_not_allowed\"}";

/* One answer: the head, then the body unless the request was a HEAD. `extra`
 * holds whole header lines, each ending in CRLF, or is empty. */
static void respond(int cli, int head_only, int status, const char *type, u64 length,
                     const char *extra, const char *body)
{
    char out[1024]; /* the status line, the headers, and a file's whole name */
    u64 n = 0;
    put(out, &n, "HTTP/1.1 ");
    put_u(out, &n, (u64)status);
    put(out, &n, " ");
    put(out, &n, phrase(status));
    put(out, &n, "\r\nContent-Type: ");
    put(out, &n, type);
    put(out, &n, "\r\n");
    put(out, &n, extra);
    put(out, &n, "Content-Length: ");
    put_u(out, &n, length);
    put(out, &n, "\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n");
    if (write_all(cli, out, n) < 0)
        return;
    if (!head_only && body && length)
        write_all(cli, body, length);
}

static void say(int cli, int head_only, int status, const char *json)
{
    respond(cli, head_only, status, "application/json", xlen(json), "", json);
}

static void not_allowed(int cli, const char *allow)
{
    char extra[64];
    u64 n = 0;
    put(extra, &n, "Allow: ");
    put(extra, &n, allow);
    put(extra, &n, "\r\n");
    extra[n] = 0;
    respond(cli, 0, 405, "application/json", xlen(NOT_ALLOWED), extra, NOT_ALLOWED);
}

static u64 read_file(const char *path, char *buf, u64 max)
{
    int fd = s_open_read(path);
    u64 n = 0;
    if (fd < 0)
        return 0;
    while (n < max) {
        long r = s_read(fd, buf + n, max - n);
        if (r <= 0)
            break;
        n += (u64)r;
    }
    s_close(fd);
    return n;
}

static long file_size(const char *path)
{
    int fd = s_open_read(path);
    i64 size;
    if (fd < 0)
        return -1;
    size = s_lseek(fd, 0, SEEK_END);
    s_close(fd);
    return (long)size;
}

static int digits_only(const char *s, u64 n)
{
    u64 i;
    if (n == 0)
        return 0;
    for (i = 0; i < n; i++)
        if (s[i] < '0' || s[i] > '9')
            return 0;
    return 1;
}

static u64 to_u(const char *s, u64 n)
{
    u64 v = 0;
    while (n--)
        v = v * 10 + (u64)(*s++ - '0');
    return v;
}

static int is_id(const char *s, u64 n)
{
    u64 i;
    if (n == 0 || n > ID_MAX)
        return 0;
    for (i = 0; i < n; i++) {
        char c = s[i];
        if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
              c == '_' || c == '-'))
            return 0;
    }
    return 1;
}

/* A name that stays inside the recordings directory, and that a header can quote. */
static int is_file_name(const char *s, u64 n)
{
    u64 i;
    if (n == 0 || n > NAME_MAX_X)
        return 0;
    if ((n == 1 && s[0] == '.') || (n == 2 && s[0] == '.' && s[1] == '.'))
        return 0;
    for (i = 0; i < n; i++) {
        char c = s[i];
        if (c < ' ' || c > '~' || c == '/' || c == '"' || c == '\\')
            return 0;
    }
    return 1;
}

struct row {
    const char *id, *name, *start, *dur, *size;
    u64 id_n, name_n, start_n, dur_n, size_n;
};

/* One line of index.tsv: <id>\t<file>\t<start>\t<dur>\t<bytes>. */
static int parse_row(const char *line, u64 len, struct row *r)
{
    const char *f[5];
    u64 n[5], i, k = 0, start = 0;
    for (i = 0; i <= len; i++) {
        if (i == len || line[i] == '\t') {
            if (k == 5)
                return 0;
            f[k] = line + start;
            n[k] = i - start;
            k++;
            start = i + 1;
        }
    }
    if (k != 5)
        return 0;
    if (!is_id(f[0], n[0]) || !is_file_name(f[1], n[1]))
        return 0;
    if (!digits_only(f[2], n[2]) || !digits_only(f[3], n[3]) || !digits_only(f[4], n[4]))
        return 0;
    if (n[2] > DIGITS_MAX || n[3] > DIGITS_MAX || n[4] > DIGITS_MAX)
        return 0; /* read as text and written back: it must stay as long as a number */
    r->id = f[0], r->id_n = n[0];
    r->name = f[1], r->name_n = n[1];
    r->start = f[2], r->start_n = n[2];
    r->dur = f[3], r->dur_n = n[3];
    r->size = f[4], r->size_n = n[4];
    return 1;
}

/* Walks the table a line at a time, oldest first. `end` is one past the line's
 * last character before its end of line; the callback gets each whole line with it. */
static void walk_table(const char *buf, u64 len, void (*on_line)(const struct row *, void *),
                       void *ctx)
{
    u64 start = 0, i;
    for (i = 0; i <= len; i++) {
        if (i == len || buf[i] == '\n') {
            u64 line_len = i - start;
            struct row r;
            while (line_len && buf[start + line_len - 1] == '\r')
                line_len--;
            if (line_len && parse_row(buf + start, line_len, &r))
                on_line(&r, ctx);
            start = i + 1;
        }
    }
}

static void send_page(int cli, int head_only)
{
    u64 n = read_file(g_page_path, g_page_buf, PAGE_MAX);
    respond(cli, head_only, 200, "text/html; charset=utf-8", n, "", g_page_buf);
}

struct listing {
    struct row newest[ROWS_MAX];
    u64 count, total;
};

static void count_row(const struct row *r, void *ctx)
{
    struct listing *l = ctx;
    /* A ring of the newest: each row lands where the one it replaces stood. */
    l->newest[l->count % ROWS_MAX] = *r;
    l->count++;
    l->total += to_u(r->size, r->size_n);
}

/* GET api/list: the newest ROWS_MAX recordings, newest first, and the whole count. */
static void send_list(int cli, int head_only)
{
    struct listing *l = (struct listing *)g_table;
    long free_bytes = s_free_bytes(g_dir);
    u64 shown, i, n = 0;

    l->count = 0;
    l->total = 0;
    walk_table(g_index_buf, read_file(g_index, g_index_buf, INDEX_MAX), count_row, l);
    shown = l->count < ROWS_MAX ? l->count : ROWS_MAX;
    put(g_json, &n, "{\"ok\":true,\"count\":");
    put_u(g_json, &n, l->count);
    put(g_json, &n, ",\"total_bytes\":");
    put_u(g_json, &n, l->total);
    put(g_json, &n, ",\"free\":");
    if (free_bytes < 0)
        put(g_json, &n, "null");
    else
        put_u(g_json, &n, (u64)free_bytes);
    put(g_json, &n, ",\"recordings\":[");
    for (i = 0; i < shown; i++) {
        const struct row *r = &l->newest[(l->count - 1 - i) % ROWS_MAX];
        if (i)
            put(g_json, &n, ",");
        put(g_json, &n, "{\"id\":\"");
        putn(g_json, &n, r->id, r->id_n);
        put(g_json, &n, "\",\"file\":\"");
        putn(g_json, &n, r->name, r->name_n);
        put(g_json, &n, "\",\"t\":");
        putn(g_json, &n, r->start, r->start_n);
        put(g_json, &n, ",\"dur\":");
        putn(g_json, &n, r->dur, r->dur_n);
        put(g_json, &n, ",\"bytes\":");
        putn(g_json, &n, r->size, r->size_n);
        put(g_json, &n, "}");
    }
    put(g_json, &n, "]}");
    respond(cli, head_only, 200, "application/json", n, "", g_json);
}

/* What a Range header asks of a file of `size` bytes: WHOLE for the whole file
 * (the header is absent, or one to ignore), PART for `first` to `last`, both
 * included, or NONE when nothing of it can be served. */
enum { WHOLE, PART, NONE };

static int parse_range(const char *s, u64 n, u64 size, u64 *first, u64 *last)
{
    u64 a = 0, b = 0, i, have_b = 0;

    while (n && (*s == ' ' || *s == '\t'))
        s++, n--;
    if (!xprefix(s, "bytes="))
        return WHOLE;
    s += 6;
    n -= 6;
    while (n && (s[n - 1] == ' ' || s[n - 1] == '\t' || s[n - 1] == '\r'))
        n--;
    for (i = 0; i < n; i++)
        if (s[i] == ',')
            return WHOLE;
    for (i = 0; i < n && s[i] >= '0' && s[i] <= '9'; i++)
        a = a * 10 + (u64)(s[i] - '0');
    if (i >= n || s[i] != '-')
        return WHOLE;
    if (i > 18)
        return NONE; /* a start no file can have */
    if (i + 1 < n) {
        u64 j = i + 1;
        for (; j < n && s[j] >= '0' && s[j] <= '9'; j++)
            b = b * 10 + (u64)(s[j] - '0');
        if (j != n)
            return WHOLE;
        have_b = 1;
        if (j - i > 19)
            b = size; /* longer than any file: the whole of it, or none */
    }
    if (i == 0) {
        /* bytes=-n: the last n bytes, and none when n is 0 or the file is. */
        if (!have_b || b == 0 || size == 0)
            return NONE;
        *first = b >= size ? 0 : size - b;
        *last = size - 1;
        return PART;
    }
    if (a >= size)
        return NONE;
    if (have_b && b < a) { /* the end before the start: a header to ignore */
        *first = 0;
        *last = size ? size - 1 : 0;
        return WHOLE;
    }
    *first = a;
    *last = (have_b && b < size) ? b : size - 1;
    return PART;
}

struct lookup {
    const char *id;
    u64 id_n;
    struct row found;
    int ok;
};

static void find_row(const struct row *r, void *ctx)
{
    struct lookup *q = ctx;
    if (!q->ok && r->id_n == q->id_n && xsame(r->id, q->id, q->id_n)) {
        q->found = *r;
        q->ok = 1;
    }
}

/* The line of a recording by its id, read from the table as it is now. */
static int find_recording(const char *id, u64 id_n, struct row *found)
{
    struct lookup q;
    q.id = id;
    q.id_n = id_n;
    q.ok = 0;
    walk_table(g_index_buf, read_file(g_index, g_index_buf, INDEX_MAX), find_row, &q);
    if (q.ok)
        *found = q.found;
    return q.ok;
}

static void file_path(char *path, const char *name, u64 name_n)
{
    u64 n = xlen(g_dir);
    memcpy(path, g_dir, n);
    path[n++] = '/';
    memcpy(path + n, name, name_n);
    path[n + name_n] = 0;
}

/* The file's `length` bytes from `first`, a block at a time. The socket is made
 * non-blocking for it, so a write never waits: a transfer that nobody reads any
 * more is given up after STALL_SECONDS without a byte taken. A phone that fell
 * asleep mid-file must not hold one of the twelve places until the network gives
 * up on it, a quarter of an hour later. What was sent is the file's own start:
 * a short transfer is cut, never padded. */
static void send_stream(int cli, const char *path, u64 first, u64 length)
{
    int fd = s_open_read(path);
    u64 left = length, at = first, moved = s_now_ms();

    if (fd < 0)
        return;
    if (s_nonblock(cli, 1) == 0) {
        while (left) {
            u64 want = left < FILE_BUF ? left : FILE_BUF;
            long got, sent;
            if (s_wait_writable(cli, 1000) <= 0) {
                if (s_now_ms() - moved >= (u64)STALL_SECONDS * 1000)
                    break; /* nobody has taken a byte for thirty seconds */
                continue;
            }
            if (s_lseek(fd, (i64)at, SEEK_SET) < 0)
                break;
            got = s_read(fd, g_file_buf, want);
            if (got <= 0)
                break; /* the file is short: the connection is cut */
            sent = s_write(cli, g_file_buf, (u64)got);
            if (sent < 0) {
                if (!s_would_block(sent))
                    break; /* gone */
                continue;
            }
            at += (u64)sent;
            left -= (u64)sent;
            moved = s_now_ms();
        }
        s_nonblock(cli, 0);
    }
    s_close(fd);
}

/* GET or HEAD api/file/<id>: the MP3, whole or as the Range asks, named for a download. */
static void send_file(int cli, int head_only, const char *id, u64 id_n, const char *range,
                      u64 range_n, int download)
{
    struct row r;
    char path[PATH_MAX_X + NAME_MAX_X + 2], extra[512];
    long size;
    u64 first = 0, last, length, n = 0;
    int wanted;

    if (!is_id(id, id_n) || !find_recording(id, id_n, &r)) {
        say(cli, head_only, 404, UNKNOWN_ID);
        return;
    }
    file_path(path, r.name, r.name_n);
    size = file_size(path);
    if (size < 0) {
        say(cli, head_only, 404, UNKNOWN_ID);
        return;
    }
    length = (u64)size;
    last = length ? length - 1 : 0;
    wanted = range ? parse_range(range, range_n, length, &first, &last) : WHOLE;
    if (wanted == NONE) {
        char content_range[64];
        u64 k = 0;
        put(content_range, &k, "Accept-Ranges: bytes\r\nContent-Range: bytes */");
        put_u(content_range, &k, length);
        put(content_range, &k, "\r\n");
        content_range[k] = 0;
        respond(cli, head_only, 416, "application/json",
                xlen("{\"ok\":false,\"error\":\"range_not_satisfiable\"}"), content_range,
                "{\"ok\":false,\"error\":\"range_not_satisfiable\"}");
        return;
    }
    put(extra, &n, "Accept-Ranges: bytes\r\n");
    if (wanted == PART) {
        length = last - first + 1;
        put(extra, &n, "Content-Range: bytes ");
        put_u(extra, &n, first);
        put(extra, &n, "-");
        put_u(extra, &n, last);
        put(extra, &n, "/");
        put_u(extra, &n, (u64)size);
        put(extra, &n, "\r\n");
    }
    if (download) {
        put(extra, &n, "Content-Disposition: attachment; filename=\"");
        putn(extra, &n, r.name, r.name_n);
        put(extra, &n, "\"\r\n");
    }
    extra[n] = 0;
    respond(cli, head_only, wanted == PART ? 206 : 200, "audio/mpeg", length, extra, 0);
    if (head_only || length == 0)
        return;
    send_stream(cli, path, first, length);
}

/* Whether the helper is recording `id` now: it names it in <work>/rec.id, and
 * either has live pids in rec.pid or has not got that far. */
static int recording_now(const char *id, u64 id_n)
{
    char path[PATH_MAX_X + 32], buf[256];
    u64 n, i, pids = 0;

    n = xlen(g_work);
    memcpy(path, g_work, n);
    path[n++] = '/';
    memcpy(path + n, "rec.id", 7);
    n += 6;
    path[n] = 0;
    memset(buf, 0, sizeof(buf));
    n = read_file(path, buf, sizeof(buf) - 1);
    while (n && (buf[n - 1] == '\n' || buf[n - 1] == '\r' || buf[n - 1] == ' '))
        n--;
    if (n != id_n || !xsame(buf, id, id_n))
        return 0;

    n = xlen(g_work);
    memcpy(path, g_work, n);
    path[n++] = '/';
    memcpy(path + n, "rec.pid", 8);
    n += 7;
    path[n] = 0;
    memset(buf, 0, sizeof(buf));
    n = read_file(path, buf, sizeof(buf) - 1);
    if (n == 0)
        return 1; /* named, and no pid yet: the start is not done */
    for (i = 0; i < n;) {
        u64 v = 0, used = 0;
        while (i < n && buf[i] >= '0' && buf[i] <= '9') {
            v = v * 10 + (u64)(buf[i] - '0');
            i++;
            used++;
        }
        if (used) {
            pids++;
            if (s_alive((int)v))
                return 1;
        }
        while (i < n && (buf[i] < '0' || buf[i] > '9'))
            i++;
    }
    return pids == 0;
}

static int rewrite_without(int fd, const char *id, u64 id_n)
{
    const char *buf = g_index_buf;
    u64 len = read_file(g_index, g_index_buf, INDEX_MAX), start = 0, i;
    for (i = 0; i <= len; i++) {
        if (i == len || buf[i] == '\n') {
            u64 whole = i - start, bare = whole;
            struct row r;
            int keep = 1;
            while (bare && buf[start + bare - 1] == '\r')
                bare--;
            if (bare && parse_row(buf + start, bare, &r) && r.id_n == id_n && xsame(r.id, id, id_n))
                keep = 0;
            if (i < len)
                whole++; /* with its own end of line */
            if (keep && whole && write_all(fd, buf + start, whole) < 0)
                return 0;
            start = i + 1;
        }
    }
    return 1;
}

/* POST api/delete, body id=<id>: the file goes, the table is replaced without its line. */
static void do_delete(int cli, const char *body, u64 body_n)
{
    const char *id = 0;
    u64 id_n = 0, i, k = 0;
    struct row r;
    int lock, fd, ok;
    char path[PATH_MAX_X + NAME_MAX_X + 2], temp[PATH_MAX_X + 48], json[ID_MAX + 40];

    for (i = 0; !id && i + 3 <= body_n; i++)
        if (xsame(body + i, "id=", 3) && (i == 0 || body[i - 1] == '&')) {
            id = body + i + 3;
            for (id_n = 0; id + id_n < body + body_n && id[id_n] != '&'; id_n++)
                ;
        }
    while (id_n && (id[id_n - 1] == '\n' || id[id_n - 1] == '\r' || id[id_n - 1] == ' '))
        id_n--;
    if (!id || !is_id(id, id_n)) {
        say(cli, 0, 200, UNKNOWN_ID);
        return;
    }
    file_path(path, "index.lock", sizeof("index.lock") - 1);
    lock = s_open_lock(path);
    if (lock < 0) {
        say(cli, 0, 200, "{\"ok\":false,\"error\":\"cannot_write\"}");
        return;
    }
    if (!find_recording(id, id_n, &r)) {
        s_close(lock);
        say(cli, 0, 200, UNKNOWN_ID);
        return;
    }
    if (recording_now(id, id_n)) {
        s_close(lock);
        say(cli, 0, 200, "{\"ok\":false,\"error\":\"recording\"}");
        return;
    }
    file_path(path, r.name, r.name_n);

    put(temp, &k, g_index);
    put(temp, &k, ".");
    put_u(temp, &k, (u64)s_pid());
    temp[k] = 0;
    fd = s_open_new(temp);
    ok = fd >= 0 && rewrite_without(fd, id, id_n);
    if (fd >= 0 && s_close(fd) != 0)
        ok = 0;
    if (ok && s_rename(temp, g_index) == 0) {
        s_unlink(path);
    } else {
        ok = 0;
        s_unlink(temp);
    }
    s_close(lock);
    if (!ok) {
        say(cli, 0, 200, "{\"ok\":false,\"error\":\"cannot_write\"}");
        return;
    }
    k = 0;
    put(json, &k, "{\"ok\":true,\"id\":\"");
    putn(json, &k, id, id_n);
    put(json, &k, "\"}");
    json[k] = 0;
    say(cli, 0, 200, json);
}

/* Whether `?name=value` is one of the query's fields. */
static int query_has(const char *query, u64 query_n, const char *name, const char *value)
{
    u64 name_n = xlen(name), value_n = xlen(value);
    while (query_n) {
        u64 len = 0;
        while (len < query_n && query[len] != '&')
            len++;
        if (len == name_n + 1 + value_n && xsame(query, name, name_n) && query[name_n] == '=' &&
            xsame(query + name_n + 1, value, value_n))
            return 1;
        query += len + 1;
        query_n -= len < query_n ? len + 1 : len;
    }
    return 0;
}

/* Asks the hook (qt_load_hook.c, on 127.0.0.1:18791 inside the stock app) to
 * run `verb` with `body`, and keeps the answer's body in g_hook. The hook
 * saves the body to <work>/<verb>.in, runs pen_cmd.sh <verb> and answers what
 * the helper wrote, one line of JSON. Returns the answer's length, 0 when the
 * hook could not be reached or said nothing in time. A blocking connect to a
 * port nobody listens on is refused at once on the loopback; the socket is
 * given a timeout anyway, for a busy app. `body` must not point into g_hook,
 * the buffer the request is built in. */
static u64 ask_hook(const char *verb, const char *body)
{
    struct sockaddr_in_x addr;
    int fd, sent_all = 1;
    long port = g_hook_port;
    u64 n = 0, have = 0, want = 0, began, i, head_end = 0;

    memset(&addr, 0, sizeof(addr));
    addr.family = AF_INET;
    /* 127.0.0.1 is 0x7f000001 in the order the wire wants: the last byte first. */
    addr.addr = 0x0100007fu;
    addr.port = (u16)(((port & 0xff) << 8) | ((port >> 8) & 0xff));
    put(g_hook, &n, "POST /");
    put(g_hook, &n, verb);
    put(g_hook, &n, " HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: text/plain\r\nContent-Length: ");
    put_u(g_hook, &n, xlen(body));
    put(g_hook, &n, "\r\nConnection: close\r\n\r\n");
    put(g_hook, &n, body);
    if (n >= HOOK_MAX - 1)
        return 0;
    g_hook[n] = 0;
    fd = s_socket();
    if (fd < 0)
        return 0;
    {
        long c = s_connect(fd, &addr);
#ifdef HOOKTEST
        {
            char line[96];
            u64 k = 0;
            long t = c == 0 ? s_timeout(fd, (HOOK_MS + 999) / 1000) : 0;
            put(line, &k, "ask_hook: connect ");
            put_u(line, &k, (u64)(c < 0 ? -c : c));
            put(line, &k, c < 0 ? "- timeout " : "+ timeout ");
            put_u(line, &k, (u64)(t < 0 ? -t : t));
            put(line, &k, t < 0 ? "-\n" : "+\n");
            line[k] = 0;
            s_write(2, line, k);
        }
#else
        /* The socket's own timeout is a belt, not the brace: on the pen the
         * setsockopt for it has been read to fail (measured 2026-12-16, errno
         * 8 from the pen's build) while the connect stands, and the loop
         * below keeps its own clock (HOOK_MS) and polls. So its answer is
         * not asked. */
        if (c == 0)
            s_timeout(fd, (HOOK_MS + 999) / 1000);
#endif
        if (c != 0) {
            s_close(fd);
            return 0;
        }
    }
    s_send_timeout(fd, (HOOK_MS + 999) / 1000);
    while (have < n) {
        long wrote = s_write(fd, g_hook + have, n - have);
        if (wrote <= 0) {
            sent_all = 0;
            break;
        }
        have += (u64)wrote;
    }
    have = 0;
    began = s_now_ms();
    while (sent_all) {
        long got;
        if (have >= HOOK_MAX - 1 || s_now_ms() - began > HOOK_MS)
            break;
        if (s_poll(fd, 200) <= 0)
            continue;
        got = s_read(fd, g_hook + have, HOOK_MAX - 1 - have);
        if (got <= 0)
            break;
        have += (u64)got;
        g_hook[have] = 0;
        /* the head ends at its first empty line */
        if (!head_end) {
            for (i = 1; i < have; i++) {
                if (g_hook[i] == '\n' && g_hook[i - 1] == '\n') {
                    head_end = i + 1;
                    break;
                }
                if (g_hook[i] == '\n' && g_hook[i - 1] == '\r' && i >= 2 && g_hook[i - 2] == '\n') {
                    head_end = i + 1;
                    break;
                }
            }
            if (!head_end)
                continue;
            /* how long Content-Length says the body is */
            for (i = 0; i < head_end;) {
                u64 j = i, line_len;
                while (j < head_end && g_hook[j] != '\n')
                    j++;
                line_len = j - i;
                if (line_len && g_hook[i + line_len - 1] == '\r')
                    line_len--;
                if (xheader(g_hook + i, "content-length")) {
                    const char *c = g_hook + i + 15;
                    u64 cn = line_len >= 15 ? line_len - 15 : 0;
                    while (cn && *c == ' ') {
                        c++;
                        cn--;
                    }
                    if (digits_only(c, cn) && cn <= 9)
                        want = to_u(c, cn);
                }
                i = j + 1;
            }
            /* the body is moved to the front of the buffer as it comes: the
             * destination lies before the source, so the forward copy is right */
            memcpy(g_hook, g_hook + head_end, have - head_end);
            have -= head_end;
            g_hook[have] = 0;
            if (have >= want)
                break;
        }
    }
    s_close(fd);
#ifdef HOOKTEST
    {
        char line[256];
        u64 k = 0;
        put(line, &k, "ask_hook: sent ");
        put_u(line, &k, n);
        put(line, &k, " have ");
        put_u(line, &k, have);
        put(line, &k, " want ");
        put_u(line, &k, want);
        put(line, &k, " head_end ");
        put_u(line, &k, head_end);
        put(line, &k, " got [");
        putn(line, &k, g_hook, have < 60 ? have : 60);
        put(line, &k, "]\n");
        line[k] = 0;
        s_write(2, line, k);
    }
#endif
    if (want == 0 || have < want || have >= HOOK_MAX)
        return 0;
    g_hook[want] = 0;
    return want;
}

static void answer_music(int cli, const char *method, u64 method_n, const char *rest, u64 target_n,
                         const char *query, u64 query_n, long content_length, const char *range,
                         u64 range_n, const char *body, u64 body_n);

static void send_track(int cli, int head_only, const char *id, u64 id_n, const char *range,
                       u64 range_n, int download);

/* GET or HEAD api/file/<id>: the track's MP3, whole or as the Range asks. The
 * server looks no line up: a track's file is <music>/<id>.mp3, and the id is
 * what may reach a path (is_id: letters, digits, _ and -). */
static void send_track(int cli, int head_only, const char *id, u64 id_n, const char *range,
                       u64 range_n, int download)
{
    char path[PATH_MAX_X + 48], extra[512];
    long size;
    u64 first = 0, last, length, n = 0;
    int wanted;

    if (!is_id(id, id_n) || id_n > 23) {
        say(cli, head_only, 404, UNKNOWN_ID);
        return;
    }
    n = 0;
    put(path, &n, g_music);
    put(path, &n, "/");
    putn(path, &n, id, id_n);
    put(path, &n, ".mp3");
    path[n] = 0;
    size = file_size(path);
    if (size < 0) {
        say(cli, head_only, 404, UNKNOWN_ID);
        return;
    }
    length = (u64)size;
    last = length ? length - 1 : 0;
    wanted = range ? parse_range(range, range_n, length, &first, &last) : WHOLE;
    if (wanted == NONE) {
        char content_range[64];
        u64 k = 0;
        put(content_range, &k, "Accept-Ranges: bytes\r\nContent-Range: bytes */");
        put_u(content_range, &k, length);
        put(content_range, &k, "\r\n");
        content_range[k] = 0;
        respond(cli, head_only, 416, "application/json",
                xlen("{\"ok\":false,\"error\":\"range_not_satisfiable\"}"), content_range,
                "{\"ok\":false,\"error\":\"range_not_satisfiable\"}");
        return;
    }
    n = 0; /* n served the path: the extra headers start at the buffer's front */
    put(extra, &n, "Accept-Ranges: bytes\r\n");
    if (wanted == PART) {
        length = last - first + 1;
        put(extra, &n, "Content-Range: bytes ");
        put_u(extra, &n, first);
        put(extra, &n, "-");
        put_u(extra, &n, last);
        put(extra, &n, "/");
        put_u(extra, &n, (u64)size);
        put(extra, &n, "\r\n");
    }
    if (download) {
        put(extra, &n, "Content-Disposition: attachment; filename=\"");
        putn(extra, &n, id, id_n);
        put(extra, &n, ".mp3\"\r\n");
    }
    extra[n] = 0;
    respond(cli, head_only, wanted == PART ? 206 : 200, "audio/mpeg", length, extra, 0);
    if (head_only || length == 0)
        return;
    send_stream(cli, path, first, length);
}

/* POST api/upload: the body is a whole MP3. It is not held but written, as it
 * comes, to <music>/incoming/<name>.part, and renamed to <name>.mp3 when
 * Content-Length bytes are in; then the hook is asked to file it (lib-add,
 * the name as the body) and what it answered is the answer. A body that
 * stops, runs past the cap or the room is cut, and its part goes: the
 * helper only ever sees a whole file. */
static void do_upload(int cli, long content_length, const char *body, u64 body_n)
{
    char path[PATH_MAX_X + 48], part[PATH_MAX_X + 48], name[9], json[128];
    const char alphabet[] = "abcdefghijklmnopqrstuvwxyz0123456789";
    unsigned char seed[8];
    long room;
    u64 left, n = 0, began = s_now_ms(), moved;
    int fd = -1, i, complete = 0;

    if (content_length <= 0) {
        say(cli, 0, 200, "{\"ok\":false,\"error\":\"bad_request\"}");
        return;
    }
    left = (u64)content_length;
    if (left > UPLOAD_MAX) {
        say(cli, 0, 200, "{\"ok\":false,\"error\":\"too_large\"}");
        return;
    }
    room = s_free_bytes(g_music);
    if (room >= 0 && (u64)room < left + UPLOAD_FREE) {
        say(cli, 0, 200, "{\"ok\":false,\"error\":\"no_room\"}");
        return;
    }
    /* a name of eight marks out of the pen's random */
    {
        int u = s_open_read("/dev/urandom");
        if (u < 0 || s_read(u, seed, sizeof(seed)) != (long)sizeof(seed)) {
            if (u >= 0)
                s_close(u);
            say(cli, 0, 200, "{\"ok\":false,\"error\":\"cannot_write\"}");
            return;
        }
        s_close(u);
    }
    for (i = 0; i < 8; i++)
        name[i] = alphabet[seed[i] % 36];
    name[8] = 0;
    n = 0;
    put(part, &n, g_music);
    put(part, &n, "/incoming/");
    put(part, &n, name);
    put(part, &n, ".part");
    part[n] = 0;
    n = 0;
    put(path, &n, g_music);
    put(path, &n, "/incoming/");
    put(path, &n, name);
    put(path, &n, ".mp3");
    path[n] = 0;
    fd = s_open_new(part);
    if (fd < 0) {
        say(cli, 0, 200, "{\"ok\":false,\"error\":\"cannot_write\"}");
        return;
    }
    moved = began;
    /* what the head's read brought of the body already */
    if (body_n) {
        u64 first = body_n < left ? body_n : left;
        if (write_all(fd, body, first) < 0) {
            s_close(fd);
            s_unlink(part);
            say(cli, 0, 200, "{\"ok\":false,\"error\":\"cannot_write\"}");
            return;
        }
        left -= first;
    }
    while (left) {
        long got;
        u64 want = left < FILE_BUF ? left : FILE_BUF;
        if (s_now_ms() - began > UPLOAD_SECONDS * 1000 ||
            s_now_ms() - moved >= (u64)STALL_SECONDS * 1000)
            break; /* too long altogether, or nothing came for thirty seconds */
        got = s_read(cli, g_file_buf, want);
        if (got < 0) {
            if (s_would_block(got))
                continue;
            break;
        }
        if (got == 0)
            break; /* the phone went away */
        if (write_all(fd, g_file_buf, (u64)got) < 0)
            break; /* the disk is full: the room was an estimate */
        left -= (u64)got;
        moved = s_now_ms();
    }
    s_close(fd);
    if (left == 0 && s_rename(part, path) == 0)
        complete = 1;
    else
        s_unlink(part);
    if (!complete) {
        say(cli, 0, 200, "{\"ok\":false,\"error\":\"incomplete\"}");
        return;
    }
    /* The body is the part's name, and after a tab the file's name on the
     * phone when the page sent it: the helper names a song with no tag after it. */
    {
        char hand[ID_MAX + 1 + UPLOAD_NAME_MAX];
        u64 h = 0;
        put(hand, &h, name);
        if (g_upload_name[0]) {
            put(hand, &h, "\t");
            putn(hand, &h, g_upload_name, xlen(g_upload_name));
        }
        hand[h] = 0;
        if (ask_hook("lib-add", hand)) {
            respond(cli, 0, 200, "application/json", xlen(g_hook), "", g_hook);
            return;
        }
    }
    /* no hook: the whole file stays in incoming/ for the next lib-list to adopt */
    n = 0;
    put(json, &n, "{\"ok\":false,\"error\":\"no_hook\",\"part\":\"");
    put(json, &n, name);
    put(json, &n, "\"}");
    json[n] = 0;
    say(cli, 0, 200, json);
}

/* What came of asking the hook: its answer as it is, or no_hook when the
 * stock app is down (the hook lives inside it) or it said nothing in time.
 * The page shows the one and keeps the other for a retry. */
static const char NO_HOOK[] = "{\"ok\":false,\"error\":\"no_hook\"}";

static void forward(int cli, int head_only, const char *verb, const char *body)
{
    if (ask_hook(verb, body))
        respond(cli, head_only, 200, "application/json", xlen(g_hook), "", g_hook);
    else
        say(cli, head_only, 200, NO_HOOK);
}

/* A header's value as the page sends a file's name: percent-encoded (a header
 * line is ASCII, a name is not), with + for a space. Decoded into `out`, at
 * most `cap` bytes and always ended; a %-pair that is not hex is copied as it
 * is. A name too long for `out` ends after a whole UTF-8 mark: half a mark at
 * the end is a broken character to whoever reads the name. Returns the length. */
static u64 url_decode(const char *in, u64 n, char *out, u64 cap)
{
    static const char hex[] = "0123456789abcdef";
    u64 i, o = 0;
    for (i = 0; i < n && o + 1 < cap; i++) {
        char c = in[i];
        if (c == '+')
            out[o++] = ' ';
        else if (c == '%' && i + 2 < n) {
            /* the two hex digits are looked up case-insensitively */
            int hi = -1, lo = -1, k;
            for (k = 0; k < 16 && (hi < 0 || lo < 0); k++) {
                if (hex[k] == (in[i + 1] | 32))
                    hi = k;
                if (hex[k] == (in[i + 2] | 32))
                    lo = k;
            }
            if (hi >= 0 && lo >= 0) {
                out[o++] = (char)((hi << 4) | lo);
                i += 2;
            } else {
                out[o++] = c;
            }
        } else if (c != '\r' && c != '\n') {
            out[o++] = c;
        }
    }
    if (i < n) {
        /* Cut for want of room, inside what may be a mark: the mark that is
         * not whole goes, its continuation bytes (10xxxxxx) and its start
         * byte. The last byte written is out[o - 1]; out[o] is not written. */
        while (o && ((unsigned char)out[o - 1] & 0xc0) == 0x80)
            o--;
        if (o && ((unsigned char)out[o - 1] & 0x80))
            o--;
    }
    out[o] = 0;
    return o;
}

/* One connection: read the head and what follows it, answer once. */
static void answer(int cli)
{
    u64 len = 0, head_end = 0, began = s_now_ms(), i, line_start;
    long content_length = -1;
    const char *range = 0, *method, *target, *rest = 0, *query = 0;
    u64 range_n = 0, query_n = 0, method_n, target_n;
    int is_get, is_head;

    /* A request may take five seconds to arrive. A transfer may stall for
     * thirty: see send_stream. The socket's own send timeout is set as well. */
    s_timeout(cli, REQUEST_SECONDS / 1000);
    s_send_timeout(cli, STALL_SECONDS);
    g_upload_name[0] = 0;
    while (!head_end) {
        /* The head ends at its first empty line: CRLF CRLF, or LF LF. */
        for (i = 1; i < len; i++)
            if (g_head[i] == '\n' &&
                (g_head[i - 1] == '\n' || (g_head[i - 1] == '\r' && i >= 2 && g_head[i - 2] == '\n'))) {
                head_end = i + 1;
                break;
            }
        if (head_end)
            break;
        if (len >= HEAD_MAX || s_now_ms() - began > REQUEST_SECONDS)
            return; /* too long, or a head that never ends */
        {
            long got = s_read(cli, g_head + len, HEAD_MAX - len);
            if (got <= 0)
                return;
            len += (u64)got;
        }
    }

    /* The request line: three words, or 400. */
    {
        u64 words = 0, word_start = 0, line_end = 0, n = 0;
        const char *w[3];
        u64 wn[3];
        while (line_end < head_end && g_head[line_end] != '\n')
            line_end++;
        while (line_end > n && g_head[line_end - 1 - n] == ' ')
            n++;
        line_end -= n;
        while (line_end > 0 && g_head[line_end - 1] == '\r')
            line_end--;
        for (i = 0; i <= line_end; i++) {
            if (i == line_end || g_head[i] == ' ') {
                if (i > word_start && words < 3) {
                    w[words] = g_head + word_start;
                    wn[words] = i - word_start;
                    words++;
                } else if (i > word_start) {
                    words++; /* a fourth word is one too many */
                }
                word_start = i + 1;
            }
        }
        if (words != 3) {
            say(cli, 0, 400, BAD_REQUEST);
            return;
        }
        method = w[0], method_n = wn[0];
        target = w[1], target_n = wn[1];
    }
    is_get = method_n == 3 && xsame(method, "GET", 3);
    is_head = method_n == 4 && xsame(method, "HEAD", 4);

    /* The headers: what Range asks, and how long the body is. */
    line_start = 0;
    while (line_start < head_end && g_head[line_start] != '\n')
        line_start++;
    line_start++;
    for (i = line_start; i < head_end;) {
        u64 j = i, line_len;
        while (j < head_end && g_head[j] != '\n')
            j++;
        line_len = j - i;
        if (line_len && g_head[i + line_len - 1] == '\r')
            line_len--;
        if (line_len == 0)
            break;
        if (xheader(g_head + i, "range"))
            range = g_head + i + 6, range_n = line_len - 6;
        if (xheader(g_head + i, "x-filename")) {
            const char *v = g_head + i + 11;
            u64 vn = line_len >= 11 ? line_len - 11 : 0;
            while (vn && *v == ' ') {
                v++;
                vn--;
            }
            while (vn && v[vn - 1] == ' ') {
                vn--;
            }
            url_decode(v, vn, g_upload_name, sizeof(g_upload_name));
        }
        if (xheader(g_head + i, "content-length")) {
            const char *v = g_head + i + 15;
            u64 vn = line_len >= 15 ? line_len - 15 : 0;
            while (vn && *v == ' ')
                v++, vn--;
            content_length = digits_only(v, vn) ? (vn > 9 ? BODY_MAX + 1 : (long)to_u(v, vn)) : -1;
        }
        i = j + 1;
    }

    /* Outside /<token>/ nothing is said before a second has passed. */
    if (target_n < xlen(g_base) || !xsame(target, g_base, xlen(g_base))) {
        s_sleep_ms(WRONG_TOKEN_MS);
        say(cli, 0, 404, NOT_FOUND);
        return;
    }
    rest = target + xlen(g_base);
    target_n -= xlen(g_base);
    for (i = 0; i < target_n; i++)
        if (rest[i] == '?') {
            query = rest + i + 1;
            query_n = target_n - i - 1;
            target_n = i;
            break;
        }

    /* Everything under music/ is answer_music's, before any body is read: with
     * no library's folder it says 404 itself, and an upload's body is never
     * held against the 512 bytes a delete's may take. */
    if (target_n > 6 && xsame(rest, "music/", 6)) {
        answer_music(cli, method, method_n, rest + 6, target_n - 6, query, query_n,
                     content_length, range, range_n, g_head + head_end, len - head_end);
        return;
    }

    /* A delete's body: 512 bytes are more than an id needs. */
    if (content_length > BODY_MAX) {
        say(cli, 0, 413, TOO_LARGE);
        return;
    }
    if (content_length > 0) {
        while (len - head_end < (u64)content_length) {
            long got;
            if (s_now_ms() - began > REQUEST_SECONDS)
                return;
            got = s_read(cli, g_head + len, (u64)content_length - (len - head_end));
            if (got <= 0)
                return;
            len += (u64)got;
        }
    }

    if (target_n == 0) {
        if (is_get || is_head)
            send_page(cli, is_head);
        else
            not_allowed(cli, "GET, HEAD");
        return;
    }
    /* HOOKTEST: a way in for the Mac's tests; not in the pen's build. */
#ifdef HOOKTEST
    if (target_n == 9 && xsame(rest, "hook-test", 9)) {
        u64 got = ask_hook("lib-state", "");
        if (got)
            say(cli, 0, 200, g_hook);
        else
            say(cli, 0, 200, "{\"ok\":false,\"error\":\"no_hook\"}");
        return;
    }
#endif
    if (target_n == 8 && xsame(rest, "api/ping", 8)) {
        if (is_get || is_head)
            say(cli, is_head, 200, "{\"ok\":true}");
        else
            not_allowed(cli, "GET, HEAD");
        return;
    }
    if (target_n == 8 && xsame(rest, "api/list", 8)) {
        if (is_get || is_head)
            send_list(cli, is_head);
        else
            not_allowed(cli, "GET, HEAD");
        return;
    }
    if (target_n == 10 && xsame(rest, "api/delete", 10)) {
        if (method_n == 4 && xsame(method, "POST", 4)) {
            if (content_length > 0 && len - head_end >= (u64)content_length)
                do_delete(cli, g_head + head_end, (u64)content_length);
            else
                do_delete(cli, "", 0);
        } else {
            not_allowed(cli, "POST");
        }
        return;
    }
    if (target_n >= 9 && xsame(rest, "api/file/", 9)) {
        if (is_get || is_head)
            send_file(cli, is_head, rest + 9, target_n - 9, range, range_n,
                      query && query_has(query, query_n, "dl", "1"));
        else
            not_allowed(cli, "GET, HEAD");
        return;
    }
    if (target_n == 8 && xsame(rest, "api/file", 8)) {
        say(cli, 0, 404, NOT_FOUND);
        return;
    }
    say(cli, 0, 404, NOT_FOUND);
}

static int parse_ipv4(const char *s, u32 *out)
{
    u32 v = 0;
    int parts = 0;
    while (*s) {
        u32 part = 0;
        int digits = 0;
        while (*s >= '0' && *s <= '9' && digits < 3) {
            part = part * 10 + (u32)(*s - '0');
            s++;
            digits++;
        }
        if (digits == 0 || part > 255 || parts == 4) /* a fifth part is one too many */
            return 0;
        v = (v << 8) | part;
        parts++;
        if (*s == '.') {
            s++;
            if (!*s)
                return 0;
        } else if (*s) {
            return 0;
        }
    }
    *out = v;
    return parts == 4;
}

/* A whole number from `min` to `max`, or -1 when the word is not one. */
static long parse_number(const char *s, long min, long max)
{
    long v = 0;
    if (!*s)
        return -1;
    for (; *s; s++) {
        if (*s < '0' || *s > '9')
            return -1;
        v = v * 10 + (*s - '0');
        if (v > max)
            return -1;
    }
    return v >= min ? v : -1;
}

static void on_signal(int sig)
{
    if (sig == SIGTERM_VALUE)
        s_exit(0); /* on SIGCHLD it only returns, and breaks the parent's poll */
}

/* The parent: accept, give each connection a child, and go when all is quiet. */
int run(int argc, char **argv, char **envp)
{
    struct sockaddr_in_x addr;
    u32 ip = 0;
    long port, idle;
    u64 n;
    int srv;

    if (argc != 6 && argc != 7)
        return 2;
    if (!parse_ipv4(argv[1], &ip))
        return 2;
    if ((port = parse_number(argv[2], 1, 65535)) < 0)
        return 2;
    if (!is_id(argv[3], xlen(argv[3])) || xlen(argv[3]) > 32)
        return 2;
    idle = 900;
    if (argc == 7 && (idle = parse_number(argv[6], 1, 31536000)) < 0)
        return 2;
    n = xlen(argv[4]);
    if (n == 0 || n >= sizeof(g_dir))
        return 2;
    memcpy(g_dir, argv[4], n + 1);
    while (n > 1 && g_dir[n - 1] == '/')
        g_dir[--n] = 0;
    n = xlen(argv[5]);
    if (n == 0 || n >= sizeof(g_page_path))
        return 2;
    memcpy(g_page_path, argv[5], n + 1);

    n = xlen(g_dir);
    memcpy(g_index, g_dir, n);
    g_index[n++] = '/';
    memcpy(g_index + n, "index.tsv", 10);

    n = 0;
    put(g_base, &n, "/");
    put(g_base, &n, argv[3]);
    put(g_base, &n, "/");

    char **envp_start = envp;
    for (; *envp; envp++)
        if (xprefix(*envp, "WORK="))
            break;
    if (*envp && xlen(*envp + 5) < sizeof(g_work))
        memcpy(g_work, *envp + 5, xlen(*envp + 5) + 1);
    else
        memcpy(g_work, "/tmp/vibewand-pen-cmd", sizeof "/tmp/vibewand-pen-cmd");

    /* The library's folder, when the helper gives one (MUSIC_DIR): the server
     * then answers the 音乐 tab too. Without it the server is the recorder's
     * alone, and every music path is 404. */
    g_music[0] = 0;
    {
        char **e;
        for (e = envp_start; e && *e; e++)
            if (xprefix(*e, "MUSIC_DIR="))
                break;
        if (e && *e && xlen(*e + 10) < sizeof(g_music)) {
            u64 m = xlen(*e + 10);
            memcpy(g_music, *e + 10, m + 1);
            while (m > 1 && g_music[m - 1] == '/')
                g_music[--m] = 0;
        }
        for (e = envp_start; e && *e; e++)
            if (xprefix(*e, "HOOK_PORT="))
                break;
        if (e && *e) {
            long p = parse_number(*e + 10, 1, 65535);
            if (p > 0)
                g_hook_port = p;
        }
    }

    srv = s_socket();
    if (srv < 0)
        return 1;
    s_reuse(srv);
    memset(&addr, 0, sizeof(addr));
    addr.family = AF_INET;
    addr.port = (u16)(((port & 0xff) << 8) | ((port >> 8) & 0xff));
    /* The address came as four decimals and goes on the wire in the other order. */
    addr.addr = ((ip & 0xffu) << 24) | ((ip & 0xff00u) << 8) | ((ip >> 8) & 0xff00u) | ((ip >> 24) & 0xffu);
    if (s_bind(srv, &addr) != 0 || s_listen(srv) != 0) {
        s_close(srv);
        return 1;
    }
    s_on_term(on_signal);
    {
        u64 last = s_now_ms();
        int kids = 0;
        for (;;) {
            int cli, pid;
            while (s_wait_any() > 0)
                kids--; /* the children that are done are gathered */
            if (s_wait_any() == 0)
                last = s_now_ms(); /* a child still serving: the server is busy */
            if (s_now_ms() - last >= (u64)idle * 1000)
                return 0;
            {
                long ready = s_poll(srv, POLL_MS);
                if (ready < 0 && !s_eintr(ready))
                    s_sleep_ms(POLL_MS); /* never a busy loop on a poll that fails */
                if (ready <= 0)
                    continue;
            }
            cli = s_accept(srv);
            if (cli < 0)
                continue;
            last = s_now_ms();
            if (kids >= KIDS_MAX) {
                s_close(cli); /* nobody is answered, so nobody is timed */
                continue;
            }
            pid = s_fork();
            if (pid > 0)
                kids++;
            if (pid == 0) {
                s_close(srv);
                answer(cli);
                s_exit(0);
            }
            s_close(cli);
        }
    }
}

#ifdef PT_HOST

int main(int argc, char **argv)
{
    return run(argc, argv, environ);
}

#else

void entry(u64 *sp);

__attribute__((naked, used)) void _start(void)
{
    __asm__ volatile ("mov x29, xzr\n"
                      "mov x30, xzr\n"
                      "mov x0, sp\n"
                      "bl entry\n");
}

void entry(u64 *sp)
{
    int argc = (int)sp[0];
    char **argv = (char **)(sp + 1);

    s_exit(run(argc, argv, argv + argc + 1));
}

#endif

/* The 音乐 tab's paths, under /<token>/music/. The server knows no track: a
 * list, a state and a delete are the hook's verbs (lib_once.sh), answered as
 * they are; a file is a file of the folder; an upload is bytes written to the
 * folder's incoming/ and then handed to the hook by its name. */
static void answer_music(int cli, const char *method, u64 method_n, const char *rest, u64 target_n,
                         const char *query, u64 query_n, long content_length, const char *range,
                         u64 range_n, const char *body, u64 body_n)
{
    int is_get = method_n == 3 && xsame(method, "GET", 3);
    int is_head = method_n == 4 && xsame(method, "HEAD", 4);
    int is_post = method_n == 4 && xsame(method, "POST", 4);

    if (!g_music[0]) { /* the server was started without a library's folder */
        say(cli, 0, 404, NOT_FOUND);
        return;
    }
    if (target_n == 10 && xsame(rest, "api/upload", 10)) {
        if (!is_post) {
            not_allowed(cli, "POST");
            return;
        }
        do_upload(cli, content_length, body, body_n);
        return;
    }
    if (target_n == 8 && xsame(rest, "api/list", 8)) {
        if (is_get || is_head)
            forward(cli, is_head, "lib-list", "");
        else
            not_allowed(cli, "GET, HEAD");
        return;
    }
    if (target_n == 9 && xsame(rest, "api/state", 9)) {
        if (is_get || is_head)
            forward(cli, is_head, "lib-state", "");
        else
            not_allowed(cli, "GET, HEAD");
        return;
    }
    if (target_n == 10 && xsame(rest, "api/delete", 10)) {
        if (!is_post) {
            not_allowed(cli, "POST");
            return;
        }
        if (content_length > BODY_MAX) {
            say(cli, 0, 200, TOO_LARGE);
            return;
        }
        /* the body is id=<id>, as the recorder's delete: what the head's read
         * already brought, then the rest from the socket */
        {
            char form[BODY_MAX + 1];
            u64 have = body_n < (u64)content_length ? body_n : (u64)content_length, began = s_now_ms();
            const char *id = 0;
            u64 id_n = 0, i;
            /* what came with the head, then the rest from the socket */
            memcpy(form, body, have);
            while ((long)have < content_length) {
                long got;
                if (s_now_ms() - began > REQUEST_SECONDS)
                    return;
                got = s_read(cli, form + have, (u64)content_length - have);
                if (got <= 0)
                    return;
                have += (u64)got;
            }
            form[have] = 0;
            for (i = 0; !id && i + 3 <= have; i++) {
                if (xsame(form + i, "id=", 3) && (i == 0 || form[i - 1] == '&')) {
                    id = form + i + 3;
                    for (id_n = 0; id + id_n < form + have && id[id_n] != '&'; id_n++)
                        ;
                }
            }
            while (id_n && (id[id_n - 1] == '\n' || id[id_n - 1] == '\r' || id[id_n - 1] == ' '))
                id_n--;
            if (!id || !is_id(id, id_n)) {
                say(cli, 0, 200, UNKNOWN_ID);
                return;
            }
            /* the bare id, as lib_once.sh takes it. Kept in a buffer of this
             * function's: ask_hook builds its request in g_hook, so a body
             * that lived there would be overwritten before it was sent. */
            {
                char bare[ID_MAX + 1];
                for (i = 0; i < id_n && i < ID_MAX; i++)
                    bare[i] = id[i];
                bare[i] = 0;
                forward(cli, 0, "lib-delete", bare);
            }
        }
        return;
    }
    if (target_n >= 9 && xsame(rest, "api/file/", 9)) {
        if (!(is_get || is_head)) {
            not_allowed(cli, "GET, HEAD");
            return;
        }
        send_track(cli, is_head, rest + 9, target_n - 9, range, range_n,
                   query && query_has(query, query_n, "dl", "1"));
        return;
    }
    (void)query_n;
    say(cli, 0, 404, NOT_FOUND);
}
