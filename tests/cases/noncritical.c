// Blocking calls outside critical threads are fine: nothing is reported.
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include <sys/neutrino.h>

static char msg[8], reply[8];

static void *background(void *arg) {
    MsgSend(1, msg, sizeof msg, reply, sizeof reply);
    printf("done\n");
    return NULL;
}

void not_a_thread(void) {
    MsgSend(1, msg, sizeof msg, reply, sizeof reply);
}

int main(void) {
    pthread_t t;
    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, SCHED_OTHER);
    pthread_create(&t, &attr, background, NULL);
    pthread_create(&t, NULL, background, NULL);
    return 0;
}
