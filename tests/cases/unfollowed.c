// Calls RTGuard cannot follow are reported as notes, not silently dropped.
#include <stdio.h>

struct ops { void (*run)(void); };

static void log_it(void) { printf("x\n"); }
static void (*hook)(void) = log_it;
void helper_elsewhere(void);  // defined in another file

static void shared(void) {
    hook();  // note
}

// rtguard: critical
void *first(void *arg) {
    struct ops *ops = arg;
    ops->run();  // note
    helper_elsewhere();  // note
    shared();
    return NULL;
}

// rtguard: critical
void *second(void *arg) {
    shared();
    return NULL;
}
