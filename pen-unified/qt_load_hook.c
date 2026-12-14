/* qt_load_hook.c: single-process unification hook for /oem/bin/dicpen.
 *
 * Built for the TR205 pen (aarch64 Linux, glibc) from macOS with Apple clang
 * and rust-lld, with zero target headers required:
 *   clang --target=aarch64-linux-gnu -nostdinc -fPIC -O2 -c qt_load_hook.c -o qt_load_hook.o
 *   rust-lld -flavor gnu -shared -o libqthook.so qt_load_hook.o
 *
 * Two jobs, both strictly opt-in via environment variables:
 *   1. PEN_HUB_UNIFIED_QML: redirects QQmlApplicationEngine::load(const QUrl&)
 *      to file://<PEN_HUB_UNIFIED_QML> so the stock app opens our Castle home
 *      screen on its own StackView, keeping every stock page in-process.
 *   2. PEN_HUB_CAPTURE_CMD: starts one loopback-only HTTP server on
 *      127.0.0.1:18791 so CapturePage.qml can trigger a camera capture and OCR
 *      round-trip via XMLHttpRequest (`POST /capture`), running one capture at
 *      a time in a subprocess without blocking the Qt UI thread.
 *
 * Without these variables (or if the target file is missing), /oem/bin/dicpen
 * runs completely unchanged.
 */

extern void *dlsym(void *handle, const char *symbol);
extern char *getenv(const char *name);
extern int access(const char *pathname, int mode);
extern long read(int fd, void *buf, unsigned long n);
extern long write(int fd, const void *buf, unsigned long n);
extern int close(int fd);
extern int socket(int domain, int type, int protocol);
extern int setsockopt(int fd, int level, int optname, const void *optval, unsigned int optlen);
extern int bind(int fd, const void *addr, unsigned int addrlen);
extern int listen(int fd, int backlog);
extern int accept(int fd, void *addr, unsigned int *addrlen);
extern void *popen(const char *command, const char *type);
extern unsigned long fread(void *ptr, unsigned long size, unsigned long nmemb, void *stream);
extern int pclose(void *stream);
extern void (*signal(int sig, void (*func)(int)))(int);
extern int pthread_create(unsigned long *thread, const void *attr, void *(*start)(void *), void *arg);
extern int pthread_detach(unsigned long thread);

static void *const RTLD_NEXT = (void *)-1;

/* QUrl and QString are one private pointer each on 64-bit Qt 5. QString has a
 * non-trivial destructor, so AAPCS64 passes its return slot in x8 — matched in
 * C by returning a 3-pointer struct (>16 bytes) and reading its first word. */
typedef struct { void *d; } qurl_t;
typedef struct { void *d; } qstring_t;
typedef struct { void *a, *b, *c; } qstring_ret;

typedef void (*load_fn)(void *engine, const qurl_t *url);
typedef qstring_ret (*from_utf8_fn)(const char *s, int n);
typedef void (*qurl_ctor_fn)(qurl_t *self, const qstring_t *s, int mode);
typedef void (*qurl_dtor_fn)(qurl_t *self);

/* Linux aarch64 sockaddr_in (16 bytes). */
typedef struct {
    unsigned short sin_family;
    unsigned short sin_port;
    unsigned int sin_addr;
    unsigned char sin_zero[8];
} sockaddr_in_t;

static unsigned long text_len(const char *s)
{
    unsigned long n = 0;
    while (s[n])
        n++;
    return n;
}

static void say(const char *a, const char *b)
{
    (void)write(2, "[pen-hub preload] ", 18);
    (void)write(2, a, text_len(a));
    if (b)
        (void)write(2, b, text_len(b));
    (void)write(2, "\n", 1);
}

static void write_all(int fd, const char *buf, unsigned long len)
{
    unsigned long off = 0;
    while (off < len) {
        long n = write(fd, buf + off, len - off);
        if (n <= 0)
            break;
        off += (unsigned long)n;
    }
}

static int ulen_to_dec(unsigned long v, char *out)
{
    char rev[24];
    int n = 0, i;
    if (v == 0) {
        out[0] = '0';
        return 1;
    }
    while (v > 0 && n < 22) {
        rev[n++] = (char)('0' + (v % 10));
        v /= 10;
    }
    for (i = 0; i < n; i++)
        out[i] = rev[n - 1 - i];
    return n;
}

static void send_json(int fd, const char *status, const char *body, unsigned long body_len)
{
    char hdr[256];
    const char *p1 = "HTTP/1.1 ";
    const char *p2 = "\r\nContent-Type: application/json\r\nAccess-Control-Allow-Origin: *\r\nContent-Length: ";
    const char *p3 = "\r\nConnection: close\r\n\r\n";
    int j = 0, i;
    for (i = 0; p1[i]; i++) hdr[j++] = p1[i];
    for (i = 0; status[i]; i++) hdr[j++] = status[i];
    for (i = 0; p2[i]; i++) hdr[j++] = p2[i];
    j += ulen_to_dec(body_len, hdr + j);
    for (i = 0; p3[i]; i++) hdr[j++] = p3[i];
    write_all(fd, hdr, (unsigned long)j);
    write_all(fd, body, body_len);
}

static int starts_with(const char *buf, unsigned long len, const char *prefix)
{
    unsigned long i = 0;
    while (prefix[i]) {
        if (i >= len || buf[i] != prefix[i])
            return 0;
        i++;
    }
    return 1;
}

static char g_capture_cmd[512];
static int g_server_started = 0;

static void run_helper(int cli, const char *arg)
{
    char cmd[600];
    int i = 0, j = 0;
    while (g_capture_cmd[i] && j < 560)
        cmd[j++] = g_capture_cmd[i++];
    if (arg && arg[0]) {
        cmd[j++] = ' ';
        i = 0;
        while (arg[i] && j < 596)
            cmd[j++] = arg[i++];
    }
    cmd[j] = 0;

    char out[4096];
    unsigned long total = 0;
    void *fp = popen(cmd, "r");
    if (fp) {
        while (total < sizeof(out) - 1) {
            unsigned long got = fread(out + total, 1, sizeof(out) - 1 - total, fp);
            if (got == 0)
                break;
            total += got;
        }
        (void)pclose(fp);
    }
    while (total > 0 && (out[total - 1] == '\n' || out[total - 1] == '\r' || out[total - 1] == ' '))
        total--;
    if (total > 0 && out[0] == '{') {
        send_json(cli, "200 OK", out, total);
    } else {
        const char *err = "{\"ok\":false,\"text\":\"\",\"error\":\"helper_failed\"}";
        send_json(cli, "200 OK", err, text_len(err));
    }
}

static void *capture_server_loop(void *arg)
{
    (void)arg;
    /* Ignore SIGPIPE (13 on Linux) so a dropped QML client never kills dicpen. */
    (void)signal(13, (void (*)(int))1);

    int srv = socket(2 /* AF_INET */, 1 /* SOCK_STREAM */, 0);
    if (srv < 0) {
        say("capture server: socket() failed", (const char *)0);
        return (void *)0;
    }
    int one = 1;
    (void)setsockopt(srv, 1 /* SOL_SOCKET */, 2 /* SO_REUSEADDR */, &one, 4);

    sockaddr_in_t addr;
    int k;
    for (k = 0; k < 8; k++) addr.sin_zero[k] = 0;
    addr.sin_family = 2; /* AF_INET */
    /* Port 18791 = 0x4967 in network byte order (big-endian) on little-endian aarch64. */
    addr.sin_port = (unsigned short)(((18791 & 0xff) << 8) | ((18791 >> 8) & 0xff));
    /* 127.0.0.1 in network byte order on little-endian host: 0x0100007f. */
    addr.sin_addr = 0x0100007fu;

    if (bind(srv, &addr, (unsigned int)sizeof(addr)) != 0 || listen(srv, 4) != 0) {
        say("capture server: bind/listen on 127.0.0.1:18791 failed", (const char *)0);
        close(srv);
        return (void *)0;
    }
    say("capture server listening on 127.0.0.1:18791", (const char *)0);

    for (;;) {
        int cli = accept(srv, (void *)0, (unsigned int *)0);
        if (cli < 0)
            continue;
        /* No request line within five seconds must not hold the one thread. */
        struct { long sec; long usec; } rcvtimeo = {5, 0};
        (void)setsockopt(cli, 1 /* SOL_SOCKET */, 20 /* SO_RCVTIMEO */, &rcvtimeo, sizeof(rcvtimeo));
        char req[1024];
        long n = read(cli, req, sizeof(req) - 1);
        if (n <= 0) {
            close(cli);
            continue;
        }
        req[n] = 0;

        if (starts_with(req, (unsigned long)n, "GET /health")) {
            const char *ok = "{\"ok\":true}";
            send_json(cli, "200 OK", ok, text_len(ok));
        } else if (starts_with(req, (unsigned long)n, "POST /capture")) {
            run_helper(cli, "capture");
        } else if (starts_with(req, (unsigned long)n, "POST /replay")) {
            run_helper(cli, "replay");
        } else if (starts_with(req, (unsigned long)n, "POST /stop-tts")) {
            run_helper(cli, "stop");
        } else {
            const char *nf = "{\"error\":\"not_found\"}";
            send_json(cli, "404 Not Found", nf, text_len(nf));
        }
        close(cli);
    }
    return (void *)0;
}

static void maybe_start_capture_server(void)
{
    if (g_server_started)
        return;
    const char *cmd = getenv("PEN_HUB_CAPTURE_CMD");
    if (!cmd || cmd[0] != '/' || access(cmd, 1 /* X_OK */) != 0)
        return;
    int i = 0;
    while (cmd[i] && i < (int)sizeof(g_capture_cmd) - 1) {
        g_capture_cmd[i] = cmd[i];
        i++;
    }
    g_capture_cmd[i] = 0;
    g_server_started = 1;
    unsigned long tid = 0;
    if (pthread_create(&tid, (const void *)0, capture_server_loop, (void *)0) == 0)
        (void)pthread_detach(tid);
}

__attribute__((visibility("default")))
void _ZN21QQmlApplicationEngine4loadERK4QUrl(void *engine, const qurl_t *url)
{
    load_fn real_load = (load_fn)dlsym(RTLD_NEXT, "_ZN21QQmlApplicationEngine4loadERK4QUrl");
    const char *path;
    from_utf8_fn from_utf8;
    qurl_ctor_fn qurl_ctor;
    qurl_dtor_fn qurl_dtor;
    char buf[600];
    const char *prefix = "file://";
    int i, j;
    qstring_t qs;
    qurl_t new_url;

    if (!real_load) {
        say("no real QQmlApplicationEngine::load found", (const char *)0);
        return;
    }
    path = getenv("PEN_HUB_UNIFIED_QML");
    if (!path || path[0] != '/') {
        real_load(engine, url);
        return;
    }
    if (access(path, 4) != 0) {
        say("PEN_HUB_UNIFIED_QML is not readable, stock page stays: ", path);
        real_load(engine, url);
        return;
    }
    from_utf8 = (from_utf8_fn)dlsym(RTLD_NEXT, "_ZN7QString15fromUtf8_helperEPKci");
    qurl_ctor = (qurl_ctor_fn)dlsym(RTLD_NEXT, "_ZN4QUrlC1ERK7QStringNS_11ParsingModeE");
    qurl_dtor = (qurl_dtor_fn)dlsym(RTLD_NEXT, "_ZN4QUrlD1Ev");
    if (!from_utf8 || !qurl_ctor || !qurl_dtor) {
        say("a Qt helper is missing, stock page stays", (const char *)0);
        real_load(engine, url);
        return;
    }
    maybe_start_capture_server();
    j = 0;
    i = 0;
    while (prefix[i])
        buf[j++] = prefix[i++];
    i = 0;
    while (path[i] && j < (int)sizeof(buf) - 2)
        buf[j++] = path[i++];
    buf[j] = 0;
    qs.d = from_utf8(buf, j).a;
    qurl_ctor(&new_url, &qs, 0); /* QUrl::TolerantMode */
    say("load -> ", buf);
    real_load(engine, &new_url);
    qurl_dtor(&new_url);
}
