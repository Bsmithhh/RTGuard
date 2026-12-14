#include <pthread.h>

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static int setpoint, applied;

// rtguard: critical
void *control(void *arg) {
    for (;;) {
        if (pthread_mutex_trylock(&lock) == 0) {  // busy: keep last value
            applied = setpoint;
            pthread_mutex_unlock(&lock);
        }
    }
    return NULL;
}
