// How pthread_create() names a critical thread's function.
#include <pthread.h>
#include <sched.h>
#include <cstdlib>
#include <unistd.h>

static void helper() { std::free(nullptr); }  // expect: RT-1
static void *worker(void *) { usleep(1); return nullptr; }  // expect: RT-4
static void *not_started(void *) { usleep(1); return nullptr; }

int main() {
    pthread_attr_t attr;
    pthread_t t;
    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    // A lambda: its whole body is the thread, not just the first call in it.
    pthread_create(&t, &attr, [](void *) -> void * {
        helper();
        sleep(1);  // expect: RT-4
        return nullptr;
    }, nullptr);
    // A cast and & around the function name.
    pthread_create(&t, &attr, reinterpret_cast<void *(*)(void *)>(&worker), nullptr);
    // A function pointer held in a variable: can't be traced.
    void *(*started_later)(void *) = not_started;
    pthread_create(&t, &attr, started_later, nullptr);  // note
    return 0;
}
