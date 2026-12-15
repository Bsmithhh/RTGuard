// Idioms where TimerTimeout() really does bound the blocking call.
// RTGuard must report nothing for this file.
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/neutrino.h>

static char msg[8] = "hi", reply[8], buf[8];
static int last;

static void send_bounded(int coid, uint64_t *t) {
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, t, NULL);
    MsgSend(coid, msg, sizeof msg, reply, sizeof reply);
}

static uint64_t *pick(uint64_t *t) { return t; }

// rtguard: critical
void *client(void *arg) {
    int coid = *(int *)arg;
    uint64_t t = 1000;

    // Directly before, result used in a condition.
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
    if (MsgSend(coid, msg, strlen(msg), reply, sizeof reply) == 0) {
        last = reply[0];
    }

    // Statements without calls, and calls that make no kernel call, in between.
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
    last++;
    memset(reply, 0, sizeof reply);
    int r = MsgSend(coid, msg, sizeof msg, reply, sizeof reply);
    last += r;

    // Error handling that runs only when arming failed.
    if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL) == -1) {
        perror("TimerTimeout");
        return NULL;
    }
    MsgSend(coid, msg, sizeof msg, reply, sizeof reply);

    // A call inside TimerTimeout()'s own arguments runs before it arms.
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, pick(&t), NULL);
    MsgSend(coid, msg, sizeof msg, reply, sizeof reply);

    // Re-armed on every iteration, inside the loop body.
    for (int i = 0; i < 3; i++) {
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
        MsgSend(coid, msg, sizeof msg, reply, sizeof reply);
    }

    // Protected inside a helper.
    send_bounded(coid, &t);
    return NULL;
}

// rtguard: critical
void *server(void *arg) {
    int chid = *(int *)arg;
    uint64_t t = 1000;
    struct _pulse pulse;
    for (;;) {
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, NULL, &t, NULL);
        MsgReceivePulse(chid, &pulse, sizeof pulse, NULL);
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_INTR, NULL, &t, NULL);
        InterruptWait(0, NULL);
    }
    return NULL;
}
