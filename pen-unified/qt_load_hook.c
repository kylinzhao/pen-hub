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
 *      127.0.0.1:18791 for our QML pages. `POST /<verb>` runs
 *      `<PEN_HUB_CAPTURE_CMD> <verb>` and answers its standard output as JSON.
 *      A request body (a question, or a WAV from the pen's microphone) is
 *      written to /tmp/vibewand-pen-cmd/<verb>.in first, so no child's words
 *      ever pass through a shell. One request at a time, off the Qt thread.
 *      `GET /state/<name>` answers /tmp/vibewand-pen-cmd/<name>.json as it is,
 *      without a shell: a page polls it 10 to 20 times a second while a sound
 *      is running, and the helper that makes the sound rewrites that file whole
 *      (a temporary name and a rename), so no reader sees half of it.
 *      The server's two sockets close on exec, so that no helper, and nothing a
 *      helper leaves running, keeps the port: an app restarted while a sentence
 *      was still being played came back without its server (2026-12-15 17:39,
 *      bind refused; the playing children held the listening socket).
 *
 * Without these variables (or if the target file is missing), /oem/bin/dicpen
 * runs completely unchanged.
 */

extern void *dlsym(void *handle, const char *symbol);
extern char *getenv(const char *name);
extern int access(const char *pathname, int mode);
extern int open(const char *pathname, int flags, ...);
extern long read(int fd, void *buf, unsigned long n);
extern long write(int fd, const void *buf, unsigned long n);
extern int close(int fd);
extern int fcntl(int fd, int cmd, ...);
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

/* One whole request, headers and body: a WAV of up to about eight seconds fits. */
#define REQ_MAX (384 * 1024)
static char g_req[REQ_MAX];
static char g_cmd[512];
static int g_server_started = 0;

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
    const char *p2 = "\r\nContent-Type: application/json\r\nCache-Control: no-store\r\nAccess-Control-Allow-Origin: *\r\nContent-Length: ";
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

/* Where the body starts, and how long Content-Length says it is (-1 when absent). */
static long find_header_end(const char *buf, unsigned long len)
{
    unsigned long i;
    for (i = 0; i + 3 < len; i++) {
        if (buf[i] == '\r' && buf[i + 1] == '\n' && buf[i + 2] == '\r' && buf[i + 3] == '\n')
            return (long)i + 4;
    }
    return -1;
}

static long content_length(const char *buf, long header_end)
{
    const char *key = "\nContent-Length:";
    long i, j;
    long value = -1;
    for (i = 0; i < header_end; i++) {
        for (j = 0; key[j]; j++) {
            char c = buf[i + j];
            if (key[j] >= 'A' && key[j] <= 'Z' && c >= 'a' && c <= 'z')
                c = (char)(c - 32);
            if (i + j >= header_end || c != key[j])
                break;
        }
        if (!key[j]) {
            i += j;
            while (i < header_end && (buf[i] == ' ' || buf[i] == '\t'))
                i++;
            value = 0;
            while (i < header_end && buf[i] >= '0' && buf[i] <= '9') {
                value = value * 10 + (buf[i] - '0');
                i++;
            }
            return value;
        }
    }
    return value;
}

/* Reads until the body named by Content-Length has arrived (or the buffer is
 * full, or the peer stops for five seconds). Returns the bytes read; the
 * header end and body length are handed back through the two out arguments. */
static long read_request(int cli, long *header_end_out, long *body_len_out)
{
    long total = 0, header_end = -1, body_len = -1;
    for (;;) {
        long n = read(cli, g_req + total, (unsigned long)(REQ_MAX - 1 - total));
        if (n <= 0)
            break;
        total += n;
        g_req[total] = 0;
        if (header_end < 0) {
            header_end = find_header_end(g_req, (unsigned long)total);
            if (header_end >= 0)
                body_len = content_length(g_req, header_end);
        }
        if (header_end >= 0 && total - header_end >= body_len)
            break;
        if (total >= REQ_MAX - 1)
            break;
    }
    *header_end_out = header_end;
    *body_len_out = body_len;
    return total;
}

/* Runs "<command> <verb>" and answers what it wrote as the JSON body. */
static void run_helper(int cli, const char *verb)
{
    char cmd[600];
    char out[8192];
    unsigned long total = 0;
    int i = 0, j = 0;
    while (g_cmd[i] && j < (int)sizeof(cmd) - 32)
        cmd[j++] = g_cmd[i++];
    cmd[j++] = ' ';
    i = 0;
    while (verb[i] && j < (int)sizeof(cmd) - 2)
        cmd[j++] = verb[i++];
    cmd[j] = 0;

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

static int verb_word(const char *verb)
{
    unsigned long i;
    if (!verb[0])
        return 0;
    for (i = 0; verb[i]; i++) {
        char c = verb[i];
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-'))
            return 0;
    }
    return 1;
}

/* Answers GET /state/<name> with the file, or 404 when there is none yet. */
static void send_state(int cli, const char *name, unsigned long name_len)
{
    static char body[8192];
    char path[96];
    const char *prefix = "/tmp/vibewand-pen-cmd/";
    const char *suffix = ".json";
    unsigned long total = 0, i, j = 0;
    int fd, got;

    for (i = 0; prefix[i]; i++)
        path[j++] = prefix[i];
    for (i = 0; i < name_len && j < (int)sizeof(path) - 8; i++)
        path[j++] = name[i];
    for (i = 0; suffix[i]; i++)
        path[j++] = suffix[i];
    path[j] = 0;
    fd = open(path, 0 /* O_RDONLY */);
    if (fd >= 0) {
        while (total < sizeof(body)) {
            got = (int)read(fd, body + total, sizeof(body) - total);
            if (got <= 0)
                break;
            total += (unsigned long)got;
        }
        close(fd);
    }
    if (fd >= 0 && total > 0 && body[0] == '{') {
        send_json(cli, "200 OK", body, total);
    } else {
        const char *none = "{\"ok\":false,\"error\":\"no_state\"}";
        send_json(cli, "404 Not Found", none, text_len(none));
    }
}

static void *capture_server_loop(void *arg)
{
    (void)arg;
    /* Ignore SIGPIPE (13 on Linux) so a dropped QML client never kills dicpen. */
    (void)signal(13, (void (*)(int))1);

    int srv = socket(2 /* AF_INET */, 1 /* SOCK_STREAM */, 0);
    if (srv < 0) {
        say("pen server: socket() failed", (const char *)0);
        return (void *)0;
    }
    (void)fcntl(srv, 2 /* F_SETFD */, 1 /* FD_CLOEXEC */);
    int one = 1;
    (void)setsockopt(srv, 1 /* SOL_SOCKET */, 2 /* SO_REUSEADDR */, &one, 4);

    sockaddr_in_t addr;
    int k;
    for (k = 0; k < 8; k++) addr.sin_zero[k] = 0;
    addr.sin_family = 2; /* AF_INET */
    /* Port 18791 = 0x4967 in network byte order on little-endian aarch64. */
    addr.sin_port = (unsigned short)(((18791 & 0xff) << 8) | ((18791 >> 8) & 0xff));
    /* 127.0.0.1 in network byte order on little-endian host. */
    addr.sin_addr = 0x0100007fu;

    if (bind(srv, &addr, (unsigned int)sizeof(addr)) != 0 || listen(srv, 4) != 0) {
        say("pen server: bind/listen on 127.0.0.1:18791 failed", (const char *)0);
        close(srv);
        return (void *)0;
    }
    say("pen server listening on 127.0.0.1:18791", (const char *)0);

    for (;;) {
        int cli = accept(srv, (void *)0, (unsigned int *)0);
        if (cli < 0)
            continue;
        (void)fcntl(cli, 2 /* F_SETFD */, 1 /* FD_CLOEXEC */);
        /* A connection that says nothing for five seconds must not hold the one thread. */
        struct { long sec; long usec; } rcvtimeo = {5, 0};
        (void)setsockopt(cli, 1 /* SOL_SOCKET */, 20 /* SO_RCVTIMEO */, &rcvtimeo, sizeof(rcvtimeo));
        long header_end = -1, body_len = -1;
        long total = read_request(cli, &header_end, &body_len);
        if (total <= 0) {
            close(cli);
            continue;
        }

        char verb[24];
        unsigned long v = 0;
        const char *p = starts_with(g_req, (unsigned long)total, "POST /") ? g_req + 6 : g_req;
        int is_post = starts_with(g_req, (unsigned long)total, "POST /");
        if (starts_with(g_req, (unsigned long)total, "GET /health")) {
            const char *ok = "{\"ok\":true}";
            send_json(cli, "200 OK", ok, text_len(ok));
            close(cli);
            continue;
        }
        if (starts_with(g_req, (unsigned long)total, "GET /state/")) {
            /* The request line is "GET /state/<name> ...": the name follows the
             * eleven characters of "GET /state/", counted, never written as a number
             * (twelve took the name's first letter off, found on the pen). */
            p = g_req + text_len("GET /state/");
            while (p[v] && p[v] != ' ' && p[v] != '?' && p[v] != '/' && v < sizeof(verb) - 1) {
                verb[v] = p[v];
                v++;
            }
            verb[v] = 0;
            if (verb_word(verb))
                send_state(cli, verb, v);
            else
                send_json(cli, "404 Not Found", "{\"ok\":false,\"error\":\"not_found\"}", 33);
            close(cli);
            continue;
        }
        while (p[v] && p[v] != ' ' && p[v] != '?' && p[v] != '/' && v < sizeof(verb) - 1) {
            verb[v] = p[v];
            v++;
        }
        verb[v] = 0;

        if (!is_post || !verb_word(verb)) {
            const char *nf = "{\"ok\":false,\"error\":\"not_found\"}";
            send_json(cli, "404 Not Found", nf, text_len(nf));
        } else {
            /* The body, when there is one, goes to a file the helper reads by name. */
            if (header_end >= 0 && body_len > 0) {
                char path[96];
                const char *prefix = "/tmp/vibewand-pen-cmd/";
                int i = 0, j = 0;
                while (prefix[i]) path[j++] = prefix[i++];
                i = 0;
                while (verb[i] && j < (int)sizeof(path) - 5) path[j++] = verb[i++];
                path[j++] = '.';
                path[j++] = 'i';
                path[j++] = 'n';
                path[j] = 0;
                int fd = open(path, 577 /* O_WRONLY|O_CREAT|O_TRUNC */, 420 /* 0644 */);
                if (fd >= 0) {
                    write_all(fd, g_req + header_end, (unsigned long)body_len);
                    close(fd);
                }
            }
            run_helper(cli, verb);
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
    while (cmd[i] && i < (int)sizeof(g_cmd) - 1) {
        g_cmd[i] = cmd[i];
        i++;
    }
    g_cmd[i] = 0;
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
