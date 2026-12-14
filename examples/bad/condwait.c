#include <pthread.h>

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t ready = PTHREAD_COND_INITIALIZER;
static int have_data;

// rtguard: critical
void *consumer(void *arg) {
    while (!have_data) {
        pthread_cond_wait(&ready, &lock);
    }
    return 0;
}
