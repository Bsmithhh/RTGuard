#include <pthread.h>

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static int setpoint, applied;

// rtguard: critical
void *control(void *arg) {
    for (;;) {
        pthread_mutex_lock(&lock);
        applied = setpoint;
        pthread_mutex_unlock(&lock);
    }
    return NULL;
}
