#include <sys/neutrino.h>
#include <string.h>

static char msg[16], reply[16];

// rtguard: critical
void *send_with_timeout(void *arg) {
    int coid = 1; uint64_t timeout = 1000 * 1000;  /* 1 ms; NULL would fail at once */
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &timeout, NULL);
    MsgSend(coid, msg, strlen(msg), reply, sizeof reply);
    return 0;
}
