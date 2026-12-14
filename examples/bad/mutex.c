#include <pthread.h>

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static int setpoint;

// rtguard: critical
void *control(void *arg) {
    for (;;) {
        pthread_mutex_lock(&lock);
        int target = setpoint;
        pthread_mutex_unlock(&lock);
        (void)target;
    }
    return 0;
}
