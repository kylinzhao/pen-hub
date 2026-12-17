/* pg_sys.c: what pengame asks of the system beyond pt_sys.c.
 *
 * The state file says at what wall-clock time it is written (the page's
 * Date.now()); the key device is opened without blocking, polled and grabbed;
 * the keys' ADC channel is read with one pread; and a small file is read
 * whole. On the pen these are Linux aarch64 system calls, made as pt_sys.c
 * makes them; on a Mac (PT_HOST) they are the system's own.
 *
 * SIGPIPE is ignored: a reader of the sound that went away (aplay stopped) is
 * an error from write, which ends the round as a quit with its last state
 * written, and not the end of the program.
 */

#include "pg.h"

#ifdef PT_PEN

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_NONBLOCK 0x800
#define CLOCK_REALTIME 0
#define SIGPIPE 13
#define POLLIN 0x1
#define EVIOCGRAB 0x40044590 /* _IOW('E', 0x90, int) */

struct linux_timespec {
    i64 sec;
    i64 nsec;
};

struct linux_pollfd {
    int fd;
    short events;
    short revents;
};

/* Linux' own sigaction layout on aarch64, as pt_sys.c has it. */
struct kernel_sigaction {
    void (*handler)(int);
    unsigned long flags;
    void *restorer;
    unsigned long mask;
};

/* pt_sys.c's syscall wrapper is static: the smallest copy of it. */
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

i64 pg_wall_ms(void)
{
    struct linux_timespec ts;

    if (sc(113, CLOCK_REALTIME, (long)&ts, 0, 0, 0, 0) < 0)
        return 0;
    return ts.sec * 1000LL + ts.nsec / 1000000LL;
}

int pg_open_nb(const char *path)
{
    return (int)sc(56, AT_FDCWD, (long)path, O_RDONLY | O_NONBLOCK, 0, 0, 0);
}

long pg_pread(int fd, void *buf, u64 n)
{
    return sc(67, fd, (long)buf, (long)n, 0, 0, 0);
}

int pg_grab(int fd)
{
    int one = 1;

    return (int)sc(29, fd, EVIOCGRAB, (long)&one, 0, 0, 0);
}

/* aarch64 has no poll, only ppoll: the same with a signal mask this program
 * does not change. */
int pg_poll(int fd, int timeout_ms)
{
    struct linux_pollfd p;
    struct linux_timespec ts, *due = NULL;
    long r;

    p.fd = fd;
    p.events = POLLIN;
    p.revents = 0;
    if (timeout_ms >= 0) {
        ts.sec = timeout_ms / 1000;
        ts.nsec = (i64)(timeout_ms % 1000) * 1000000LL;
        due = &ts;
    }
    r = sc(73, (long)&p, 1, (long)due, 0, 8, 0);
    return r < 0 ? -1 : (p.revents & POLLIN) != 0;
}

int pg_ignore_pipe(void)
{
    struct kernel_sigaction sa;

    memset(&sa, 0, sizeof(sa));
    sa.handler = (void (*)(int))1; /* SIG_IGN */
    return sc(134, SIGPIPE, (long)&sa, 0, 8, 0, 0) < 0 ? -1 : 0;
}

#else /* PT_HOST */

#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>

i64 pg_wall_ms(void)
{
    struct timespec ts;

    clock_gettime(CLOCK_REALTIME, &ts);
    return (i64)ts.tv_sec * 1000LL + ts.tv_nsec / 1000000LL;
}

int pg_open_nb(const char *path)
{
    return open(path, O_RDONLY | O_NONBLOCK);
}

long pg_pread(int fd, void *buf, u64 n)
{
    return (long)pread(fd, buf, n, 0);
}

int pg_grab(int fd)
{
    (void)fd;
    return -1; /* there is no evdev on a Mac */
}

int pg_poll(int fd, int timeout_ms)
{
    struct pollfd p;

    p.fd = fd;
    p.events = POLLIN;
    p.revents = 0;
    return poll(&p, 1, timeout_ms) < 0 ? -1 : (p.revents & POLLIN) != 0;
}

int pg_ignore_pipe(void)
{
    return signal(SIGPIPE, SIG_IGN) == SIG_ERR ? -1 : 0;
}

#endif

long pg_read_file(const char *path, char *buf, u64 cap)
{
    u64 n = 0;
    long r;
    int fd;

    fd = pt_open_read(path);
    if (fd < 0)
        return -1;
    for (;;) {
        if (n >= cap) { /* more than a score or a list of events may be */
            pt_close(fd);
            return -2;
        }
        r = pt_read(fd, buf + n, cap - n);
        if (r < 0) {
            pt_close(fd);
            return -1;
        }
        if (r == 0)
            break;
        n += (u64)r;
    }
    pt_close(fd);
    return (long)n;
}
