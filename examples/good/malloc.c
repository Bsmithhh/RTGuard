#include <string.h>

static char frame[256];  // allocated once, reused every cycle

// rtguard: critical
void *sampler(void *arg) {
    for (;;) {
        memset(frame, 0, sizeof frame);
    }
    return NULL;
}
