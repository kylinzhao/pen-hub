/* pt_ts.c: a transport stream in, the payload of its first packetised
 * elementary stream out. The pen's GStreamer (1.14.4) cannot demux a transport
 * stream that carries no clock references, and the national and the Beijing
 * stations send none (measured 2026-12-15), so the radio takes the packets
 * apart here and hands the decoder bare AAC frames. With auto=1 (the default)
 * an input that is not a transport stream passes through unchanged: the
 * Shanghai, Guangzhou and Shenzhen stations are bare AAC already, and one
 * chain serves both. */
#include "pt.h"

#define TS_PACKET 188

/* The start of a packetised elementary stream: audio, video or private data.
 * A table (PAT, PMT) or a program stream map starts otherwise. */
static int is_pes_start(const u8 *p, int n)
{
    return n >= 4 && p[0] == 0 && p[1] == 0 && p[2] == 1 &&
           ((p[3] >= 0xc0 && p[3] < 0xf0) || p[3] == 0xbd);
}

static int looks_like_ts(const u8 *p, int n)
{
    return n >= TS_PACKET * 3 && p[0] == 0x47 && p[TS_PACKET] == 0x47 &&
           p[TS_PACKET * 2] == 0x47;
}

/* One packet: its payload goes out when it belongs to the stream followed. */
static int packet(const u8 *p, int *pes_pid)
{
    int pid, afc, off;

    if (p[0] != 0x47)
        return 0;
    pid = ((p[1] & 0x1f) << 8) | p[2];
    afc = (p[3] >> 4) & 3;
    if (pid == 0x1fff || !(afc & 1)) /* the null packet, or no payload */
        return 1;
    off = 4;
    if (afc & 2)
        off += 1 + p[4];
    if (off >= TS_PACKET)
        return 1;
    if (p[1] & 0x40) { /* the payload starts here: a PES packet, or a table */
        if (!is_pes_start(p + off, TS_PACKET - off))
            return 1;
        if (*pes_pid < 0)
            *pes_pid = pid;
        if (pid != *pes_pid)
            return 1;
        off += 9 + p[off + 8]; /* the PES header, with whatever flags it carries */
        if (off > TS_PACKET)
            return 1;
    } else if (pid != *pes_pid) {
        return 1; /* a continuation of a stream nobody follows */
    }
    io_put(p + off, (u64)(TS_PACKET - off));
    return 1;
}

static void copy_rest(void)
{
    static u8 buf[4096];
    int c, n;

    while ((c = io_byte()) >= 0) {
        n = 1;
        buf[0] = (u8)c;
        while (n < (int)sizeof(buf) && (c = io_byte()) >= 0)
            buf[n++] = (u8)c;
        io_put(buf, (u64)n);
    }
}

int ts_stream(void)
{
    static u8 head[TS_PACKET * 3];
    static u8 pkt[TS_PACKET];
    int have = 0, pes_pid = -1, c, i;

    while (have < (int)sizeof(head) && (c = io_byte()) >= 0)
        head[have++] = (u8)c;
    if (arg_num("auto", 1.0) != 0.0 && !looks_like_ts(head, have)) {
        io_put(head, (u64)have);
        copy_rest();
        io_flush();
        return 0;
    }
    for (i = 0; i + TS_PACKET <= have; i += TS_PACKET)
        packet(head + i, &pes_pid);
    while (have == (int)sizeof(head)) {
        for (i = 0; i < TS_PACKET; i++) {
            c = io_byte();
            if (c < 0) {
                io_flush();
                return 0;
            }
            pkt[i] = (u8)c;
        }
        /* Out of step, a packet that does not start with its sync byte: slide
         * one byte at a time until one has the sync byte. */
        while (pkt[0] != 0x47) {
            memmove(pkt, pkt + 1, TS_PACKET - 1);
            c = io_byte();
            if (c < 0) {
                io_flush();
                return 0;
            }
            pkt[TS_PACKET - 1] = (u8)c;
        }
        packet(pkt, &pes_pid);
    }
    io_flush();
    return 0;
}
