#include <stdint.h>
#include <sys/neutrino.h>

// rtguard: critical
void *irq_handler(void *arg) {
    int id = *(int *)arg;
    uint64_t timeout = 5 * 1000 * 1000;  // 5 ms
    for (;;) {
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_INTR, NULL, &timeout, NULL);
        if (InterruptWait(0, NULL) == 0) {
            InterruptUnmask(0, id);
        }
    }
    return NULL;
}
