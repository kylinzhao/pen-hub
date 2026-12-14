/* pt_start.c: where the kernel enters pentools, for the pen build only.
 *
 * A program with no libc has no crt1.o: the kernel puts argc on the stack with
 * argv just above it, already aligned to 16 bytes, and jumps here. All this
 * does is hand that stack to pt_entry, which calls main and never returns.
 */

#include "pt.h"

#ifdef PT_PEN

void pt_entry(u64 *sp);

__attribute__((naked, used)) void _start(void)
{
    __asm__ volatile ("mov x29, xzr\n"
                      "mov x30, xzr\n"
                      "mov x0, sp\n"
                      "bl pt_entry\n");
}

void pt_entry(u64 *sp)
{
    int argc = (int)sp[0];
    char **argv = (char **)(sp + 1);

    pt_exit(main(argc, argv));
}

#endif
