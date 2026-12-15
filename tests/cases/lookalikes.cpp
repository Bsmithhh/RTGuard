// A C++ method named free() is not the C free().
#include <stdlib.h>

struct Pool {
    void free(int slot) { used[slot] = 0; }
    int used[4];
};

static Pool pool;

// rtguard: critical
void *control(void *arg) {
    pool.free(1);
    free(arg);  // expect: RT-1
    return 0;
}
