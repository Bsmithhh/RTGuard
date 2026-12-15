// TimerTimeout() bounds a call only if its flags cover every state the call
// can block in, and only for code that cannot be reached without arming it.
#include <stdint.h>
#include <sys/neutrino.h>

static char msg[8], reply[8];

// rtguard: critical
void *client(void *arg) {
    int coid = 1, chid = 2, k = *(int *)arg;
    uint64_t t = 1000;
    struct _pulse pulse;

    // Wrong blocking state.
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, NULL, &t, NULL);
    MsgSend(coid, msg, sizeof msg, reply, sizeof reply);  // expect: QNX-1

    // MsgSend() is SEND-blocked, then REPLY-blocked: one flag is not enough.
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND, NULL, &t, NULL);
    MsgSend(coid, msg, sizeof msg, reply, sizeof reply);  // expect: QNX-1
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
    MsgSend(coid, msg, sizeof msg, reply, sizeof reply);  // expect: QNX-1

    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
    MsgReceivePulse(chid, &pulse, sizeof pulse, NULL);  // expect: QNX-2

    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, NULL, &t, NULL);
    InterruptWait(0, NULL);  // expect: QNX-3

    // Order and parentheses don't matter.
    TimerTimeout(CLOCK_MONOTONIC, (_NTO_TIMEOUT_REPLY | _NTO_TIMEOUT_SEND), NULL, &t, NULL);
    MsgSend(coid, msg, sizeof msg, reply, sizeof reply);

    // Flags in a variable are not checked: given the benefit of the doubt.
    unsigned flags = _NTO_TIMEOUT_RECEIVE;
    TimerTimeout(CLOCK_MONOTONIC, flags, NULL, &t, NULL);
    MsgReceivePulse(chid, &pulse, sizeof pulse, NULL);

    // A case label is reached without passing the TimerTimeout() above it.
    switch (k) {
    case 1:
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
        break;
    case 2:
        MsgSend(coid, msg, sizeof msg, reply, sizeof reply);  // expect: QNX-1
        break;
    case 3:
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
        MsgSend(coid, msg, sizeof msg, reply, sizeof reply);
        break;
    }

    // So is a goto label.
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &t, NULL);
    goto out;
again:
    MsgSend(coid, msg, sizeof msg, reply, sizeof reply);  // expect: QNX-1
out:
    if (k) goto again;
    return NULL;
}
