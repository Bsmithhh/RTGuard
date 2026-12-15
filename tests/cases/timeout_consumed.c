// A call between TimerTimeout() and the blocking call uses up the timeout.
#include <stdint.h>
#include <stdio.h>
#include <sys/neutrino.h>

static char msg[8], reply[8];

static int length(void) { return sizeof msg; }
static void note_sent(void) { }

// rtguard: critical
void *client(void *arg) {
    int coid = *(int *)arg;
    uint64_t t = 1000;

    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
    printf("sending\n");  // expect: QNX-6, RT-2
    MsgSend(coid, msg, sizeof msg, reply, sizeof reply);  // expect: QNX-1

    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
    note_sent();  // expect: QNX-6
    MsgSend(coid, msg, sizeof msg, reply, sizeof reply);  // expect: QNX-1

    // Arguments run before the call, so a call in them runs first.
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
    MsgSend(coid, msg, length(), reply, sizeof reply);  // expect: QNX-1, QNX-6
    return NULL;
}
