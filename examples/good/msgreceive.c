#include <stdint.h>
#include <sys/neutrino.h>

static char buf[64];

// rtguard: critical
void *server(void *arg) {
    int chid = *(int *)arg;
    uint64_t timeout = 10 * 1000 * 1000;  // 10 ms
    for (;;) {
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE,
                     NULL, &timeout, NULL);
        int rcvid = MsgReceive(chid, buf, sizeof buf, NULL);
        if (rcvid > 0) {
            MsgReply(rcvid, 0, NULL, 0);
        }
    }
    return NULL;
}
