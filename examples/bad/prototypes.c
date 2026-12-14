#include <pthread.h>
#include <sched.h>
#include <stdio.h>

// Both functions are declared here and defined after main(), a common
// C layout. RTGuard must still find the thread and follow the helper.
static void log_status(void);
void *control_loop(void *arg);

int main(void) {
    pthread_t tid;
    pthread_attr_t attr;

    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    pthread_create(&tid, &attr, control_loop, NULL);
    pthread_join(tid, NULL);
    return 0;
}

void *control_loop(void *arg) {
    printf("tick\n");
    log_status();
    return NULL;
}

static void log_status(void) {
    printf("ok\n");
}
