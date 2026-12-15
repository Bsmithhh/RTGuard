// A virtual call: the static target is followed, overrides are not.
#include <stdio.h>

struct Sensor {
    virtual int read() { return 0; }
};

struct Noisy : Sensor {
    int read() override { printf("reading\n"); return 1; }
};

// rtguard: critical
void *poller(void *arg) {
    Sensor *s = static_cast<Sensor *>(arg);
    s->read();  // note
    return 0;
}
