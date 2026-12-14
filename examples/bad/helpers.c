#include <stdio.h>
#include <unistd.h>

static void log_status(void) {
    printf("ok\n");
}

static void wait_a_bit(void) {
    log_status();
    sleep(1);
}

// rtguard: critical
void *control_loop(void *arg) {
    wait_a_bit();
    return NULL;
}
