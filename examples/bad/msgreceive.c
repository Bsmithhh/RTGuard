#include <sys/neutrino.h>

static char buf[64];

// rtguard: critical
void *server(void *arg) {
    int chid = *(int *)arg;
    for (;;) {
        int rcvid = MsgReceive(chid, buf, sizeof buf, NULL);
        MsgReply(rcvid, 0, NULL, 0);
    }
    return NULL;
}
