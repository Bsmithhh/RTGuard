#include <stdio.h>

// rtguard: critical

void *control(void *arg) {
    printf("tick\n");  // expect: RT-2
    return NULL;
}
