/* pt_sys.c: the few things pentools asks of the operating system.
 *
 * On the pen there is no libc to call, so the Linux aarch64 system calls are
 * made directly: the number in x8, the arguments in x0 to x5, `svc #0`. The
 * numbers are asm-generic/unistd.h, which aarch64 uses. Nothing else of the
 * system is touched: pentools reads a pipe, writes a pipe, and writes a small
 * file through a temporary name and a rename.
 *
 * On a Mac (PT_HOST) the same six functions call the system's own.
 */

#include "pt.h"

#ifdef PT_PEN

#define AT_FDCWD (-100)
#define O_WRONLY 1
#define O_CREAT 0100
#define O_TRUNC 01000
#define CLOCK_MONOTONIC 1
#define EINTR 4

struct linux_timespec {
    i64 sec;
    i64 nsec;
};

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

long pt_read(int fd, void *buf, u64 n)
{
    for (;;) {
        long r = sc(63, fd, (long)buf, (long)n, 0, 0, 0);
        if (r != -EINTR)
            return r;
    }
}

long pt_write(int fd, const void *buf, u64 n)
{
    const char *p = buf;
    u64 done = 0;

    while (done < n) {
        long r = sc(64, fd, (long)(p + done), (long)(n - done), 0, 0, 0);
        if (r < 0) {
            if (r == -EINTR)
                continue;
            return r;
        }
        done += (u64)r;
    }
    return (long)done;
}

int pt_open_read(const char *path)
{
    return (int)sc(56, AT_FDCWD, (long)path, 0, 0, 0, 0);
}

int pt_open_new(const char *path)
{
    return (int)sc(56, AT_FDCWD, (long)path, O_WRONLY | O_CREAT | O_TRUNC, 420, 0, 0);
}

int pt_close(int fd)
{
    return (int)sc(57, fd, 0, 0, 0, 0, 0);
}

int pt_rename(const char *from, const char *to)
{
    return (int)sc(38, AT_FDCWD, (long)from, AT_FDCWD, (long)to, 0, 0);
}

i64 pt_mono_ns(void)
{
    struct linux_timespec ts;

    if (sc(113, CLOCK_MONOTONIC, (long)&ts, 0, 0, 0, 0) < 0)
        return 0;
    return ts.sec * 1000000000LL + ts.nsec;
}

int pt_sleep_ns(i64 ns)
{
    struct linux_timespec req;

    req.sec = ns / 1000000000LL;
    req.nsec = ns % 1000000000LL;
    for (;;) {
        long r = sc(101, (long)&req, 0, 0, 0, 0, 0);
        if (r != -EINTR)
            return (int)r;
    }
}

/* Linux' own sigaction layout on aarch64: the handler, the flags, a restorer
 * this program does not need, and the mask of one word. SIGTERM is 15, SIGINT 2,
 * SA_RESTART makes an interrupted write start again. */
struct kernel_sigaction {
    void (*handler)(int);
    unsigned long flags;
    void *restorer;
    unsigned long mask;
};

int pt_on_term(void (*on_term)(void))
{
    struct kernel_sigaction sa, old;
    int sig;

    memset(&sa, 0, sizeof(sa));
    sa.handler = (void (*)(int))on_term;
    sa.flags = 0x10000000; /* SA_RESTART */
    for (sig = 15; sig >= 2; sig -= 13) /* 15 SIGTERM, then 2 SIGINT */
        if (sc(134, sig, (long)&sa, (long)&old, 8, 0, 0) < 0)
            return -1;
    return 0;
}

void pt_exit(int code)
{
    for (;;)
        sc(93, code, 0, 0, 0, 0, 0);
}

#else /* PT_HOST */

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

long pt_read(int fd, void *buf, u64 n)
{
    for (;;) {
        long r = (long)read(fd, buf, n);
        if (r >= 0)
            return r;
        if (errno != EINTR)
            return -1;
    }
}

long pt_write(int fd, const void *buf, u64 n)
{
    const char *p = buf;
    u64 done = 0;

    while (done < n) {
        long r = (long)write(fd, p + done, n - done);
        if (r >= 0) {
            done += (u64)r;
            continue;
        }
        if (errno != EINTR)
            return -1;
    }
    return (long)done;
}

int pt_open_read(const char *path)
{
    return open(path, O_RDONLY);
}

int pt_open_new(const char *path)
{
    return open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
}

int pt_close(int fd)
{
    return close(fd);
}

int pt_rename(const char *from, const char *to)
{
    return rename(from, to);
}

i64 pt_mono_ns(void)
{
    struct timespec ts;

    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (i64)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

int pt_sleep_ns(i64 ns)
{
    struct timespec req;

    req.tv_sec = (time_t)(ns / 1000000000LL);
    req.tv_nsec = (long)(ns % 1000000000LL);
    return nanosleep(&req, NULL);
}

int pt_on_term(void (*on_term)(void))
{
    if (signal(SIGTERM, (void (*)(int))on_term) == SIG_ERR)
        return -1;
    if (signal(SIGINT, (void (*)(int))on_term) == SIG_ERR)
        return -1;
    return 0;
}

void pt_exit(int code)
{
    exit(code);
}

#endif
