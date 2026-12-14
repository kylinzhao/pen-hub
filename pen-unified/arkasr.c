/* arkasr.c: the words in one recorded WAV, heard by ByteDance's streaming
 * recogniser (doubao-seed-asr-2.0 through an Ark Agent Plan key).
 *
 * The pen's QML WebSocket (Qt 5.9.4) cannot set the handshake headers the
 * service needs, and its shell has no WebSocket client, so this is one. It is
 * built as a shared object whose constructor does the work, entered the way
 * libqthook.so enters the stock app. (The pen's glibc 2.29 dies with a bus
 * error when its loader is asked to run a shared object as the program.)
 *
 *   ARK_ASR_WAV=<wav> ARK_PLAN_API_KEY=... LD_PRELOAD=.../arkasr.so /bin/true
 *
 * Built on a Mac with Apple clang and rust-lld, no target headers:
 *   pen-unified/build_arkasr.sh
 *
 * The key comes from the environment (ARK_PLAN_API_KEY), never from a
 * command line. TLS is verified against the pen's own CA bundle, and the
 * certificate must name the service's host. The audio goes as the WAV
 * arecord wrote it, 32000 bytes (one second) at a time, uncompressed, which
 * the service answers uncompressed as well. One line of text on stdout.
 * Exit: 0 heard, 1 usage, 2 network or TLS, 3 handshake refused, 4 nothing
 * heard, 5 no answer in time, 6 the service refused (quota, key, request).
 * A write waits three seconds and a read six, so that the caller can try a
 * new connection when the link stalls.
 */

typedef unsigned long ulong_;

extern void *malloc(ulong_);
extern void free(void *);
extern void *memset(void *, int, ulong_);
extern int socket(int, int, int);
extern int connect(int, const void *, unsigned);
extern int close(int);
extern long read(int, void *, ulong_);
extern long write(int, const void *, ulong_);
extern int open(const char *, int, ...);
extern int setsockopt(int, int, int, const void *, unsigned);
extern int getaddrinfo(const char *, const char *, const void *, void **);
extern void freeaddrinfo(void *);
extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern char *dlerror(void);
extern char *getenv(const char *);
extern char *strstr(const char *, const char *);
extern ulong_ strlen(const char *);
extern int snprintf(char *, ulong_, const char *, ...);
extern void _exit(int);
extern int *__errno_location(void);
extern int clock_gettime(int, void *);

#define HOST "openspeech.bytedance.com"
#define PATH "/api/v3/plan/sauc/bigmodel_nostream"
#define RESOURCE "volc.seedasr.sauc.duration"
#define CA_BUNDLE "/etc/ssl/certs/ca-certificates.crt"
#define CHUNK 32000
#define SEND_TIMEOUT_S 3
#define RECV_TIMEOUT_S 6
#define TCP_MSS 1200
#define FULL_REQUEST_JSON "{\"user\":{\"uid\":\"pen-hub\"},\"audio\":{\"format\":\"wav\",\"codec\":\"raw\",\"rate\":16000,\"bits\":16,\"channel\":1}," \
    "\"request\":{\"model_name\":\"bigmodel\",\"enable_itn\":true,\"enable_punc\":true,\"enable_ddc\":true,\"show_utterances\":true,\"enable_nonstream\":false}}"

struct addrinfo_ {
    int ai_flags;
    int ai_family;
    int ai_socktype;
    int ai_protocol;
    unsigned ai_addrlen;
    void *ai_addr;
    char *ai_canonname;
    void *ai_next;
};

struct timeval_ {
    long tv_sec;
    long tv_usec;
};

/* OpenSSL 1.0.2, found by name in the pen's libssl.so.1.0.0 at run time. */
static void *libssl;
static int (*p_library_init)(void);
static long (*p_ctrl)(void *, int, long, void *);
static void *(*p_method)(void);
static void *(*p_ctx_new)(void *);
static int (*p_load_verify_locations)(void *, const char *, const char *);
static void (*p_set_verify)(void *, int, void *);
static void *(*p_ssl_new)(void *);
static void (*p_set_connect_state)(void *);
static int (*p_set_fd)(void *, int);
static int (*p_connect)(void *);
static int (*p_read)(void *, void *, int);
static int (*p_write)(void *, const void *, int);
static long (*p_verify_result)(void *);
static void *(*p_peer_certificate)(void *);
static int (*p_shutdown)(void *);
static void (*p_free)(void *);
static void (*p_ctx_free)(void *);
static int (*p_check_host)(void *, const char *, ulong_, unsigned, char **);
static void (*p_x509_free)(void *);

static void fail(int code, const char *what, const char *detail)
{
    (void)write(2, "arkasr: ", 8);
    (void)write(2, what, strlen(what));
    if (detail) {
        (void)write(2, ": ", 2);
        (void)write(2, detail, strlen(detail));
    }
    (void)write(2, "\n", 1);
    _exit(code);
}

/* "what", with the error number of the system call that just failed. */
static void fail_system(int code, const char *what)
{
    char number[24];
    snprintf(number, sizeof(number), "errno %d", *__errno_location());
    fail(code, what, number);
}

static int trace_on;
static long started_ms;

/* Hundredths of a second since this program started. */
static long now_hs(void)
{
    long ts[2];
    if (clock_gettime(1 /* CLOCK_MONOTONIC */, ts))
        return 0;
    return ts[0] * 100 + ts[1] / 10000000;
}

static int urandom_fd = -1;
static unsigned int random_bytes_next(void);

static void random_bytes(unsigned char *out, int n)
{
    int i;
    for (i = 0; i < n; i++)
        out[i] = (unsigned char)(random_bytes_next());
}

static int random_inited;
static unsigned int random_state;

static unsigned int random_bytes_next(void)
{
    unsigned char b[4];
    if (!random_inited) {
        urandom_fd = open("/dev/urandom", 0);
        random_inited = 1;
    }
    if (urandom_fd >= 0 && read(urandom_fd, b, 4) == 4)
        return (unsigned int)b[0] | ((unsigned int)b[1] << 8) | ((unsigned int)b[2] << 16) | ((unsigned int)b[3] << 24);
    /* No urandom: a poor stream still does for a WebSocket mask. */
    random_state = random_state * 1103515245u + 12345u;
    return random_state;
}

static const char HEX[] = "0123456789abcdef";

static void uuid4(char *out /* 37 bytes */)
{
    unsigned char r[16];
    int i;
    random_bytes(r, 16);
    r[6] = (unsigned char)((r[6] & 0x0f) | 0x40);
    r[8] = (unsigned char)((r[8] & 0x3f) | 0x80);
    for (i = 0; i < 16; i++) {
        if (i == 4 || i == 6 || i == 8 || i == 10)
            *out++ = '-';
        *out++ = HEX[r[i] >> 4];
        *out++ = HEX[r[i] & 15];
    }
    *out = 0;
}

static const char B64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static void base64(const unsigned char *in, int n, char *out)
{
    int i, j = 0;
    for (i = 0; i + 2 < n; i += 3) {
        unsigned v = ((unsigned)in[i] << 16) | ((unsigned)in[i + 1] << 8) | in[i + 2];
        out[j++] = B64[(v >> 18) & 63];
        out[j++] = B64[(v >> 12) & 63];
        out[j++] = B64[(v >> 6) & 63];
        out[j++] = B64[v & 63];
    }
    if (i < n) {
        unsigned v = (unsigned)in[i] << 16;
        int have = 1;
        if (i + 1 < n) {
            v |= (unsigned)in[i + 1] << 8;
            have = 2;
        }
        out[j++] = B64[(v >> 18) & 63];
        out[j++] = B64[(v >> 12) & 63];
        out[j++] = have == 2 ? B64[(v >> 6) & 63] : '=';
        out[j++] = have == 2 ? B64[v & 63] : '=';
    }
    out[j] = 0;
}

static int tls_read(void *ssl, unsigned char *buf, unsigned long len)
{
    unsigned long got = 0;
    while (got < len) {
        int n = p_read(ssl, buf + got, (int)(len - got > 16384 ? 16384 : len - got));
        if (n <= 0) {
            if (trace_on) {
                char l_[64];
                int k_ = snprintf(l_, sizeof(l_), "arkasr: %ld.%02lds SSL_read of up to %lu returned %d\n", (now_hs() - started_ms) / 100, (now_hs() - started_ms) % 100, (unsigned long)(len - got), n);
                (void)write(2, l_, (ulong_)k_);
            }
            return -1;
        }
        got += (unsigned long)n;
    }
    return 0;
}

static int tls_write(void *ssl, const unsigned char *buf, unsigned long len)
{
    unsigned long sent = 0;
    while (sent < len) {
        int n = p_write(ssl, buf + sent, (int)(len - sent > 16384 ? 16384 : len - sent));
        if (trace_on) {
            char l_[64];
            int k_ = snprintf(l_, sizeof(l_), "arkasr: %ld.%02lds SSL_write of %d bytes returned %d\n", (now_hs() - started_ms) / 100, (now_hs() - started_ms) % 100, (int)(len - sent > 16384 ? 16384 : len - sent), n);
            (void)write(2, l_, (ulong_)k_);
        }
        if (n <= 0)
            return -1;
        sent += (unsigned long)n;
    }
    return 0;
}

/* One masked binary frame from the client. */
static int ws_send(void *ssl, const unsigned char *payload, unsigned long len)
{
    unsigned char hdr[14], mask[4], scratch[16384];
    unsigned long h = 0, pos = 0;
    int i;
    hdr[h++] = 0x82;
    if (len < 126) {
        hdr[h++] = (unsigned char)(0x80 | len);
    } else if (len < 65536) {
        hdr[h++] = (unsigned char)(0x80 | 126);
        hdr[h++] = (unsigned char)(len >> 8);
        hdr[h++] = (unsigned char)len;
    } else {
        hdr[h++] = (unsigned char)(0x80 | 127);
        for (i = 7; i >= 0; i--)
            hdr[h++] = (unsigned char)((len >> (8 * i)) & 0xff);
    }
    random_bytes(mask, 4);
    for (i = 0; i < 4; i++)
        hdr[h++] = mask[i];
    if (tls_write(ssl, hdr, h))
        return -1;
    while (pos < len) {
        unsigned long n = len - pos > sizeof(scratch) ? sizeof(scratch) : len - pos;
        for (i = 0; i < (int)n; i++)
            scratch[i] = (unsigned char)(payload[pos + (unsigned long)i] ^ mask[(pos + (unsigned long)i) & 3]);
        if (tls_write(ssl, scratch, n))
            return -1;
        pos += n;
    }
    return 0;
}

/* One frame from the server, its payload pieces joined until FIN. */
static int ws_recv(void *ssl, unsigned char **payload_out, unsigned long *len_out, int *opcode_out)
{
    unsigned char b[8], *buf = 0;
    unsigned long total = 0;
    int opcode = 0;
    for (;;) {
        unsigned long len;
        int fin, op, i;
        if (tls_read(ssl, b, 2))
            return -1;
        fin = b[0] & 0x80;
        op = b[0] & 0x0f;
        len = b[1] & 0x7f;
        if (b[1] & 0x80) {
            free(buf); /* a server never masks what it sends */
            return -1;
        }
        if (len == 126) {
            if (tls_read(ssl, b, 2))
                return -1;
            len = ((unsigned long)b[0] << 8) | b[1];
        } else if (len == 127) {
            if (tls_read(ssl, b, 8))
                return -1;
            len = 0;
            for (i = 0; i < 8; i++)
                len = (len << 8) | b[i];
        }
        if (len > (1UL << 22)) /* no answer from this service is that large */
            return -1;
        if (op)
            opcode = op;
        {
            unsigned char *bigger = (unsigned char *)malloc(total + len + 1);
            if (!bigger)
                return -1;
            if (buf) {
                unsigned long i2;
                for (i2 = 0; i2 < total; i2++)
                    bigger[i2] = buf[i2];
                free(buf);
            }
            buf = bigger;
        }
        if (tls_read(ssl, buf + total, len)) {
            free(buf);
            return -1;
        }
        total += len;
        buf[total] = 0;
        if (fin)
            break;
    }
    *payload_out = buf;
    *len_out = total;
    *opcode_out = opcode;
    return 0;
}

/* UTF-8 for one \u escape, four hex digits at s. Returns bytes written. */
static int utf8_of_u(const char *s, unsigned *cp_out)
{
    unsigned cp = 0;
    int i;
    for (i = 0; i < 4; i++) {
        char c = s[i];
        cp <<= 4;
        if (c >= '0' && c <= '9')
            cp |= (unsigned)(c - '0');
        else if (c >= 'a' && c <= 'f')
            cp |= (unsigned)(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F')
            cp |= (unsigned)(c - 'A' + 10);
        else
            return 0;
    }
    *cp_out = cp;
    return 1;
}

static int put_utf8(char *out, unsigned cp)
{
    if (cp < 0x80) {
        out[0] = (char)cp;
        return 1;
    }
    if (cp < 0x800) {
        out[0] = (char)(0xc0 | (cp >> 6));
        out[1] = (char)(0x80 | (cp & 0x3f));
        return 2;
    }
    if (cp < 0x10000) {
        out[0] = (char)(0xe0 | (cp >> 12));
        out[1] = (char)(0x80 | ((cp >> 6) & 0x3f));
        out[2] = (char)(0x80 | (cp & 0x3f));
        return 3;
    }
    out[0] = (char)(0xf0 | (cp >> 18));
    out[1] = (char)(0x80 | ((cp >> 12) & 0x3f));
    out[2] = (char)(0x80 | ((cp >> 6) & 0x3f));
    out[3] = (char)(0x80 | (cp & 0x3f));
    return 4;
}

/* The string that starts just after a quote, copied unescaped. */
static void json_string(const char *s, char *out, ulong_ cap)
{
    ulong_ n = 0;
    while (*s && *s != '"' && n + 5 < cap) {
        if (*s == '\\') {
            s++;
            if (*s == 'u') {
                unsigned cp, low;
                int have = utf8_of_u(s + 1, &cp);
                if (!have)
                    break;
                s += 5;
                if (cp >= 0xd800 && cp < 0xdc00 && s[0] == '\\' && s[1] == 'u' && utf8_of_u(s + 2, &low) && low >= 0xdc00 && low < 0xe000) {
                    cp = 0x10000 + ((cp - 0xd800) << 10) + (low - 0xdc00);
                    s += 6;
                }
                n += (ulong_)put_utf8(out + n, cp);
                continue;
            }
            if (*s == 'n')
                out[n++] = '\n';
            else if (*s == 't')
                out[n++] = '\t';
            else if (*s == 'r')
                out[n++] = '\r';
            else if (*s == 'b')
                out[n++] = '\b';
            else if (*s == 'f')
                out[n++] = '\f';
            else if (*s)
                out[n++] = *s;
            if (*s)
                s++;
            continue;
        }
        out[n++] = *s++;
    }
    out[n] = 0;
}

/* The service's binary frame: four header bytes, then the sequence and size. */
static int frame_parse(const unsigned char *m, unsigned long len, int *last, int *code, const char **json, unsigned long *json_len)
{
    unsigned long hs = (unsigned long)(m[0] & 0x0f) * 4;
    int type = m[1] >> 4, flags = m[1] & 0x0f, ser = m[2] >> 4, comp = m[2] & 0x0f;
    unsigned long p = hs;
    *last = 0;
    *code = 0;
    *json = 0;
    *json_len = 0;
    if (len < 4 || hs + 4 > len)
        return -1;
    if (flags & 0x01)
        p += 4; /* sequence */
    if (flags & 0x02)
        *last = 1;
    if (flags & 0x04)
        p += 4; /* event */
    if (type == 0x9) {
        p += 4; /* payload size */
    } else if (type == 0xf) {
        if (p + 8 > len)
            return -1;
        *code = (int)(((unsigned)m[p] << 24) | ((unsigned)m[p + 1] << 16) | ((unsigned)m[p + 2] << 8) | m[p + 3]);
        if (*code & 0x80000000)
            *code = (int)((long)*code - 0x100000000UL);
        p += 8;
    } else {
        return -1;
    }
    if (comp != 0)
        return -2; /* we asked for no compression; a compressed answer is not one we can read */
    if (ser == 1 && p < len) {
        *json = (const char *)m + p;
        *json_len = len - p;
    }
    return 0;
}

/* The string value of "<key>": ..." from where a search starts, unescaped. */
static int json_string_field(const char *from, const char *key, char *out, ulong_ cap)
{
    const char *found = strstr(from, key);
    if (!found)
        return -1;
    found += strlen(key);
    while (*found == ' ' || *found == '\t')
        found++;
    if (*found != '"')
        return -1;
    json_string(found + 1, out, cap);
    return 0;
}

/* "<name>"'s string value anywhere in the service's JSON. */
static int json_text(const char *json, unsigned long json_len, const char *name, char *out, ulong_ cap)
{
    char *copy = (char *)malloc(json_len + 1);
    char key[32];
    int r;
    if (!copy)
        return -1;
    for (unsigned long i = 0; i < json_len; i++)
        copy[i] = json[i];
    copy[json_len] = 0;
    snprintf(key, sizeof(key), "\"%s\":", name);
    r = json_string_field(copy, key, out, cap);
    free(copy);
    return r;
}

/* "text" inside "result" of the service's JSON. */
static int result_text(const char *json, unsigned long json_len, char *out, ulong_ cap)
{
    char *copy = (char *)malloc(json_len + 1);
    const char *result;
    int r;
    if (!copy)
        return -1;
    for (unsigned long i = 0; i < json_len; i++)
        copy[i] = json[i];
    copy[json_len] = 0;
    result = strstr(copy, "\"result\"");
    if (!result) {
        free(copy);
        return -1;
    }
    r = json_string_field(result, "\"text\":", out, cap);
    free(copy);
    return r;
}

/* The first bytes of every frame exchanged, on stderr, when ARK_ASR_TRACE is set. */
static void trace_frame(const char *tag, const unsigned char *m, unsigned long len)
{
    char head[64];
    unsigned long i, show;
    int n;
    if (!trace_on)
        return;
    n = snprintf(head, sizeof(head), "arkasr: %ld.%02lds %s %lu bytes:", (now_hs() - started_ms) / 100, (now_hs() - started_ms) % 100, tag, len);
    (void)write(2, head, (ulong_)n);
    for (i = 0; i < 4 && i < len; i++) {
        n = snprintf(head, sizeof(head), " %02x", m[i]);
        (void)write(2, head, (ulong_)n);
    }
    (void)write(2, " | ", 3);
    show = len > 304 ? 300 : len - 4;
    if (len > 4)
        (void)write(2, m + 4, show);
    (void)write(2, "\n", 1);
}

static void tls_init(void)
{
    libssl = dlopen("/usr/lib/libssl.so.1.0.0", 2 /* RTLD_NOW */);
    if (!libssl)
        libssl = dlopen("libssl.so.1.0.0", 2);
    if (!libssl)
        fail(2, "cannot load libssl.so.1.0.0", dlerror());
#define SYM(member, name, type)                               \
    p_##member = (type)dlsym(libssl, name);                   \
    if (!p_##member)                                          \
        fail(2, "libssl has no " name, 0)
    SYM(library_init, "SSL_library_init", int (*)(void));
    SYM(method, "SSLv23_client_method", void *(*)(void));
    SYM(ctx_new, "SSL_CTX_new", void *(*)(void *));
    SYM(load_verify_locations, "SSL_CTX_load_verify_locations", int (*)(void *, const char *, const char *));
    SYM(set_verify, "SSL_CTX_set_verify", void (*)(void *, int, void *));
    SYM(ssl_new, "SSL_new", void *(*)(void *));
    SYM(set_connect_state, "SSL_set_connect_state", void (*)(void *));
    SYM(set_fd, "SSL_set_fd", int (*)(void *, int));
    SYM(connect, "SSL_connect", int (*)(void *));
    SYM(ctrl, "SSL_ctrl", long (*)(void *, int, long, void *));
    SYM(read, "SSL_read", int (*)(void *, void *, int));
    SYM(write, "SSL_write", int (*)(void *, const void *, int));
    SYM(verify_result, "SSL_get_verify_result", long (*)(void *));
    SYM(peer_certificate, "SSL_get_peer_certificate", void *(*)(void *));
    SYM(shutdown, "SSL_shutdown", int (*)(void *));
    SYM(free, "SSL_free", void (*)(void *));
    SYM(ctx_free, "SSL_CTX_free", void (*)(void *));
    SYM(check_host, "X509_check_host", int (*)(void *, const char *, ulong_, unsigned, char **));
    SYM(x509_free, "X509_free", void (*)(void *));
#undef SYM
    p_library_init();
}

__attribute__((constructor)) static void hear(void)
{
    const char *key = getenv("ARK_PLAN_API_KEY");
    const char *wav_path = getenv("ARK_ASR_WAV");
    int send_failed = 0;
    unsigned char chunk[CHUNK];
    struct addrinfo_ hints, *res = 0, *ai;
    struct timeval_ tv_send, tv_recv;
    void *ssl = 0, *ctx = 0;
    int fd = -1, seq = 2, wav;
    char request[2048], reply_head[4096], uuid_a[37], uuid_b[37], nonce[25], text[2048];
    unsigned long sent = 0;
    unsigned char *reply;
    unsigned long reply_len;
    int opcode, heard = 0, mss = TCP_MSS;

    {
        const char *t = getenv("ARK_ASR_TRACE");
        trace_on = t && *t && *t != '0';
        started_ms = now_hs();
    }
    if (!wav_path || !*wav_path || !key || !*key)
        fail(1, "usage: ARK_ASR_WAV=<wav> ARK_PLAN_API_KEY=... LD_PRELOAD=arkasr.so /bin/true", 0);
    wav = open(wav_path, 0 /* O_RDONLY */);
    if (wav < 0)
        fail(1, "cannot read the WAV", wav_path);

    memset(&hints, 0, sizeof(hints));
    hints.ai_family = 2 /* AF_INET */;
    hints.ai_socktype = 1 /* SOCK_STREAM */;
    if (getaddrinfo(HOST, "443", &hints, (void **)&res) || !res)
        fail(2, "cannot resolve", HOST);
    /* A healthy connection carries a whole recording in well under a second;
     * one whose packets stop coming back never recovers, so writes give up
     * early and the caller tries a new connection. Reads wait for the answer. */
    tv_send.tv_sec = SEND_TIMEOUT_S;
    tv_send.tv_usec = 0;
    tv_recv.tv_sec = RECV_TIMEOUT_S;
    tv_recv.tv_usec = 0;
    for (ai = res; ai; ai = (struct addrinfo_ *)ai->ai_next) {
        fd = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
        if (fd < 0)
            continue;
        /* Full-size segments vanish on some Wi-Fi networks (a path MTU black
         * hole: three of twelve connections stalled and never recovered), so
         * this connection keeps its segments small. */
        (void)setsockopt(fd, 6 /* IPPROTO_TCP */, 2 /* TCP_MAXSEG */, &mss, sizeof(mss));
        /* The connection too gives up after the send timeout. */
        (void)setsockopt(fd, 1 /* SOL_SOCKET */, 20 /* SO_RCVTIMEO */, &tv_recv, sizeof(tv_recv));
        (void)setsockopt(fd, 1, 21 /* SO_SNDTIMEO */, &tv_send, sizeof(tv_send));
        if (connect(fd, ai->ai_addr, ai->ai_addrlen) == 0) {
            if (trace_on) {
                const unsigned char *a = (const unsigned char *)ai->ai_addr;
                char line_[64];
                int n_ = snprintf(line_, sizeof(line_), "arkasr: connected to %u.%u.%u.%u\n", a[4], a[5], a[6], a[7]);
                (void)write(2, line_, (ulong_)n_);
            }
            break;
        }
        close(fd);
        fd = -1;
    }
    freeaddrinfo(res);
    if (fd < 0)
        fail(2, "cannot connect to", HOST);

    tls_init();
    ctx = p_ctx_new(p_method());
    if (!ctx)
        fail(2, "no TLS context", 0);
    if (p_load_verify_locations(ctx, CA_BUNDLE, 0) != 1)
        fail(2, "no CA bundle at", CA_BUNDLE);
    p_set_verify(ctx, 1 /* SSL_VERIFY_PEER */, 0);
    ssl = p_ssl_new(ctx);
    if (!ssl)
        fail(2, "no TLS connection", 0);
    p_set_connect_state(ssl);
    /* Ask for this host by name (SNI), so the service shows the right certificate. */
    p_ctrl(ssl, 55 /* SSL_CTRL_SET_TLSEXT_HOSTNAME */, 0 /* TLSEXT_NAMETYPE_host_name */, (void *)HOST);
    p_set_fd(ssl, fd);
    if (p_connect(ssl) != 1)
        fail(2, "TLS handshake failed with", HOST);
    if (p_verify_result(ssl) != 0)
        fail(2, "certificate not trusted", HOST);
    {
        /* The library's own check of the certificate's names against the host. */
        void *cert = p_peer_certificate(ssl);
        int ok = cert && p_check_host(cert, HOST, strlen(HOST), 0, 0) == 1;
        if (cert)
            p_x509_free(cert);
        if (!ok)
            fail(2, "certificate is not for", HOST);
    }

    uuid4(uuid_a);
    uuid4(uuid_b);
    {
        unsigned char raw[16];
        random_bytes(raw, 16);
        base64(raw, 16, nonce);
    }
    snprintf(request, sizeof(request),
             "GET " PATH " HTTP/1.1\r\nHost: " HOST "\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
             "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\nX-Api-Key: %s\r\nX-Api-Resource-Id: " RESOURCE "\r\n"
             "X-Api-Request-Id: %s\r\nX-Api-Connect-Id: %s\r\nX-Api-Sequence: -1\r\n\r\n",
             nonce, key, uuid_a, uuid_b);
    if (tls_write(ssl, (const unsigned char *)request, strlen(request)))
        fail(2, "connection closed in the handshake", 0);
    /* The server's answer to the handshake: read up to the empty line, one byte
     * at a time, so that not a byte of what follows it is consumed. */
    {
        unsigned long got = 0;
        int seen = 0;
        while (got < sizeof(reply_head)) {
            if (tls_read(ssl, (unsigned char *)reply_head + got, 1))
                fail(2, "connection closed in the handshake", 0);
            if (got >= 3 && reply_head[got - 3] == '\r' && reply_head[got - 2] == '\n' && reply_head[got - 1] == '\r' && reply_head[got] == '\n') {
                seen = 1;
                break;
            }
            got++;
        }
        if (!seen)
            fail(3, "handshake answer too long", 0);
        reply_head[got + 1] = 0;
        if (strstr(reply_head, " 101 ") == 0)
            fail(3, "service refused the WebSocket", reply_head);
    }

    /* One service frame: header, sequence, size, then the JSON. */
    {
        static const unsigned char json[] = FULL_REQUEST_JSON;
        unsigned long n = sizeof(json) - 1;
        unsigned char *frame = (unsigned char *)malloc(12 + n);
        if (!frame)
            fail(4, "out of memory", 0);
        frame[0] = 0x11;
        frame[1] = 0x11; /* full request, positive sequence */
        frame[2] = 0x10; /* JSON, not compressed */
        frame[3] = 0x00;
        frame[4] = 0;
        frame[5] = 0;
        frame[6] = 0;
        frame[7] = 1;
        frame[8] = (unsigned char)(n >> 24);
        frame[9] = (unsigned char)(n >> 16);
        frame[10] = (unsigned char)(n >> 8);
        frame[11] = (unsigned char)n;
        for (unsigned long i = 0; i < n; i++)
            frame[12 + i] = json[i];
        trace_frame("sent", frame, 12 + n);
        if (ws_send(ssl, frame, 12 + n))
            fail(2, "connection closed sending the request", 0);
        free(frame);
    }

    /* The WAV as arecord wrote it, a second at a time; the last one ends the
     * stream. The service answers only after that, or at once with an error. */
    for (;;) {
        long n = read(wav, chunk, CHUNK);
        int is_last;
        unsigned char *frame;
        int number;
        if (n < 0)
            fail(1, "cannot read the WAV", wav_path);
        is_last = (n < CHUNK);
        frame = (unsigned char *)malloc(12 + (unsigned long)(n > 0 ? n : 0));
        if (!frame)
            fail(4, "out of memory", 0);
        number = is_last ? -seq : seq;
        frame[0] = 0x11;
        frame[1] = (unsigned char)((2 << 4) | (is_last ? 0x3 : 0x1));
        frame[2] = 0x10;
        frame[3] = 0x00;
        frame[4] = (unsigned char)(number >> 24);
        frame[5] = (unsigned char)(number >> 16);
        frame[6] = (unsigned char)(number >> 8);
        frame[7] = (unsigned char)number;
        frame[8] = (unsigned char)(n >> 24);
        frame[9] = (unsigned char)(n >> 16);
        frame[10] = (unsigned char)(n >> 8);
        frame[11] = (unsigned char)n;
        for (long i = 0; i < n; i++)
            frame[12 + (unsigned long)i] = chunk[i];
        trace_frame("sent", frame, 12 + (unsigned long)(n > 0 ? n : 0));
        if (ws_send(ssl, frame, 12 + (unsigned long)(n > 0 ? n : 0)))
            send_failed = 1;
        free(frame);
        sent += (unsigned long)(n > 0 ? n : 0);
        if (is_last || send_failed)
            break;
        seq++;
    }
    close(wav);
    if (sent <= 44)
        fail(4, "the WAV has no sound in it", wav_path);

    /* A failed send gets half a second to collect the service's reason, no more. */
    if (send_failed) {
        tv_recv.tv_sec = 0;
        tv_recv.tv_usec = 500000;
        (void)setsockopt(fd, 1, 20, &tv_recv, sizeof(tv_recv));
    }

    /* Answers arrive as binary frames; the last one carries the flag. */
    for (;;) {
        int last = 0, code = 0, r;
        const char *json = 0;
        unsigned long json_len = 0;
        if (ws_recv(ssl, &reply, &reply_len, &opcode)) {
            if (send_failed)
                fail_system(2, "connection closed sending audio");
            fail_system(5, "no answer before the service went quiet");
        }
        if (opcode == 8) {
            trace_frame("received, close", reply, reply_len);
            free(reply);
            break;
        }
        if (opcode != 2) {
            free(reply);
            continue;
        }
        trace_frame("received", reply, reply_len);
        r = frame_parse(reply, reply_len, &last, &code, &json, &json_len);
        if (r == -2)
            fail(4, "the service compressed its answer", 0);
        if (r)
            fail(4, "an answer came in a shape this program does not know", 0);
        if (code) {
            /* The service names its reason "message" or "error". */
            if (json && (json_text(json, json_len, "message", text, sizeof(text)) == 0 ||
                         json_text(json, json_len, "error", text, sizeof(text)) == 0))
                fail(6, "the service reported an error", text);
            fail(6, "the service reported an error", 0);
        }
        if (json && result_text(json, json_len, text, sizeof(text)) == 0 && text[0]) {
            heard = 1;
            break;
        }
        free(reply);
        if (last)
            break;
    }
    p_shutdown(ssl);
    p_free(ssl);
    p_ctx_free(ctx);
    close(fd);
    if (!heard)
        fail(4, "nothing was heard", wav_path);
    (void)write(1, text, strlen(text));
    (void)write(1, "\n", 1);
    _exit(0);
}
