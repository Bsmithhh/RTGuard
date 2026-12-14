#include <stdlib.h>
#include <string.h>

// rtguard: critical
void *sampler(void *arg) {
    for (;;) {
        char *frame = malloc(256);
        memset(frame, 0, 256);
        free(frame);
    }
    return 0;
}
