// The critical thread. Its helpers live in log.c.
#include <stdint.h>
#include <sys/neutrino.h>
#include "project.h"

static char msg[8], reply[8];

// Same name as a static function in log.c; must not be confused with it.
static int helper(void) { return 0; }

int pong(int n) { return n > 0 ? ping(n - 1) : 0; }

void *control_loop(void *arg) {
    int coid = *(int *)arg;
    uint64_t t = 1000;
    for (;;) {
        log_status(helper());
        pong(3);
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
        MsgSend(coid, msg, sizeof msg, reply, sizeof reply);
    }
    return NULL;
}
