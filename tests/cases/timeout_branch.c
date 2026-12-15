// TimerTimeout() inside an if-branch arms nothing after the branch.
#include <stdint.h>
#include <sys/neutrino.h>

static char msg[8], reply[8];

// rtguard: critical
void *client(void *arg) {
    int coid = *(int *)arg, flag = 0;
    uint64_t t = 1000;
    if (flag)
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
    MsgSend(coid, msg, sizeof msg, reply, sizeof reply);  // expect: QNX-1
    if (flag) {
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
    }
    MsgSend(coid, msg, sizeof msg, reply, sizeof reply);  // expect: QNX-1
    return NULL;
}
