// A helper with no definition that also uses up a TimerTimeout() gets both
// the QNX-6 warning and the note saying it is not followed.
#include <stdint.h>
#include <sys/neutrino.h>

void external_log(void);
static char msg[8], reply[8];

// rtguard: critical
void *client(void *arg) {
    uint64_t t = 1000;
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
    external_log();  // note // expect: QNX-6
    MsgSend(1, msg, sizeof msg, reply, sizeof reply);  // expect: QNX-1
    return NULL;
}
