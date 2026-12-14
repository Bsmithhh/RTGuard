#include <pthread.h>
#include <time.h>

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t ready = PTHREAD_COND_INITIALIZER;
static int have_data;

// rtguard: critical
void *consumer(void *arg) {
    struct timespec deadline;
    clock_gettime(CLOCK_REALTIME, &deadline);
    deadline.tv_nsec += 1000000;  // 1 ms
    if (deadline.tv_nsec >= 1000000000) {
        deadline.tv_sec++;
        deadline.tv_nsec -= 1000000000;
    }
    if (pthread_mutex_trylock(&lock) != 0) {
        return NULL;
    }
    while (!have_data) {
        if (pthread_cond_timedwait(&ready, &lock, &deadline) != 0) {
            break;  // timed out: skip this cycle
        }
    }
    pthread_mutex_unlock(&lock);
    return NULL;
}
