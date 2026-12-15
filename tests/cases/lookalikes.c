// Functions that share a name with a QNX API but are not that API.
#include <stdlib.h>

static void delay(int ms) { (void)ms; }  // the project's own delay()
void sleep(unsigned seconds);            // hand-written prototype, no QNX header

// rtguard: critical
void *control(void *arg) {
    delay(1);
    sleep(1);  // note
    free(arg);  // expect: RT-1
    return NULL;
}
