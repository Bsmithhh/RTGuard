#include <pthread.h>
#include <stdlib.h>
// Non-ASCII text before a call: libclang offsets are bytes. 500 µs — “real-time”
static void *worker(void *a) { free(malloc(4)); return 0; }  // expect: RT-1
int main(void) {
    pthread_attr_t attr; pthread_t t;
    pthread_attr_init(&attr);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);  // expect: QNX-8
    pthread_create(&t, &attr, worker, NULL);
    return 0;
}
