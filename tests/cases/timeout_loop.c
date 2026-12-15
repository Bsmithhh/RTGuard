// TimerTimeout() before a loop bounds only the first iteration.
#include <stdint.h>
#include <sys/neutrino.h>

static char msg[8], reply[8], buf[8];

// rtguard: critical
void *client(void *arg) {
    int coid = *(int *)arg;
    uint64_t t = 1000;
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
    for (;;) {
        MsgSend(coid, msg, sizeof msg, reply, sizeof reply);  // expect: QNX-1
    }
    return NULL;
}

// rtguard: critical
void *server(void *arg) {
    int chid = *(int *)arg;
    uint64_t t = 1000;
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, NULL, &t, NULL);
    while (MsgReceive(chid, buf, sizeof buf, NULL) > 0) {  // expect: QNX-2
    }
    return NULL;
}
