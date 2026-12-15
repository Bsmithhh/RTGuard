// Starts the critical thread; its function is defined in control.c.
#include <pthread.h>
#include <sched.h>
#include "project.h"

int main(void) {
    pthread_attr_t attr;
    pthread_t tid;
    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    pthread_create(&tid, &attr, control_loop, NULL);  // note: alone
    pthread_join(tid, NULL);
    return 0;
}
