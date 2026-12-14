#include <sys/neutrino.h>

static char msg[16] = "hi", reply[16];

// rtguard: critical
void *client(void *arg) {
    int coid = *(int *)arg;
    MsgSend(coid, msg, sizeof msg, reply, sizeof reply);
    return NULL;
}
