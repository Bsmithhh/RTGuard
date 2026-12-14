#include <pthread.h>

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static int setpoint;

// rtguard: critical
void *control(void *arg) {
    int target = 0;
    for (;;) {
        if (pthread_mutex_trylock(&lock) == 0) {  /* keep last value if busy */
            target = setpoint;
            pthread_mutex_unlock(&lock);
        }
        (void)target;
    }
    return 0;
}
