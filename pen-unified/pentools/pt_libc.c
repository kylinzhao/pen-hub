/* pt_libc.c: the four memory helpers and strlen, for the pen build only.
 *
 * With -fno-builtin clang does not turn loops into calls to these, but it does
 * still call memcpy and memset for big copies and zero-filled arrays, so they
 * have to exist. On a Mac the real libc has them and this file is empty.
 */

#include "pt.h"

#ifdef PT_PEN

void *memcpy(void *dst, const void *src, u64 n)
{
    u8 *d = dst;
    const u8 *s = src;
    u64 i;

    for (i = 0; i < n; i++)
        d[i] = s[i];
    return dst;
}

void *memset(void *dst, int c, u64 n)
{
    u8 *d = dst;
    u64 i;

    for (i = 0; i < n; i++)
        d[i] = (u8)c;
    return dst;
}

void *memmove(void *dst, const void *src, u64 n)
{
    u8 *d = dst;
    const u8 *s = src;

    if (d < s) {
        u64 i;
        for (i = 0; i < n; i++)
            d[i] = s[i];
    } else {
        while (n--)
            d[n] = s[n];
    }
    return dst;
}

int memcmp(const void *a, const void *b, u64 n)
{
    const u8 *x = a, *y = b;
    u64 i;

    for (i = 0; i < n; i++)
        if (x[i] != y[i])
            return x[i] < y[i] ? -1 : 1;
    return 0;
}

u64 strlen(const char *s)
{
    u64 n = 0;

    while (s[n])
        n++;
    return n;
}

#endif
