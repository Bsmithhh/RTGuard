// Recursive and mutually recursive helpers: each is visited once.
#include <stdio.h>
#include <unistd.h>

static void b(int n);

static void a(int n) {
    if (n) b(n - 1);
    printf("a\n");  // expect: RT-2
}

static void b(int n) {
    if (n) a(n - 1);
    sleep(1);  // expect: RT-4
}

static void self(int n) {
    if (n) self(n - 1);
    usleep(10);  // expect: RT-4
}

// rtguard: critical
void *control(void *arg) {
    a(3);
    self(3);
    return NULL;
}
