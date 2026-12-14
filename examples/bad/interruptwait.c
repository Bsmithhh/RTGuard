#include <sys/neutrino.h>

// rtguard: critical
void *irq_handler(void *arg) {
    int id = *(int *)arg;
    for (;;) {
        InterruptWait(0, NULL);
        InterruptUnmask(0, id);
    }
    return NULL;
}
