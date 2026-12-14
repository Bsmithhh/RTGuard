#include <stdlib.h>
#include <string.h>

// rtguard: critical
void *sampler(void *arg) {
    for (;;) {
        char *frame = malloc(256);
        if (frame == NULL) {
            continue;
        }
        memset(frame, 0, 256);
        free(frame);
    }
    return NULL;
}
