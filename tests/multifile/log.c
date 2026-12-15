// Helpers called from control.c.
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include "project.h"

// Same name as control.c's static helper(), which is the one the critical
// thread calls. This one is only used by log_flush(), which it never calls.
static int helper(void) { free(malloc(1)); return 1; }

int log_flush(void) { return helper(); }

void log_status(int position) {
    printf("position=%d\n", position);  // expect: RT-2
}

int ping(int n) {
    if (n == 1) usleep(10);  // expect: RT-4
    return pong(n);
}
