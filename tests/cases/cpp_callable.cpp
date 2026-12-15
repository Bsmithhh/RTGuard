// Calls through std::function can't be followed and get a note; calling a
// standard function object such as std::less does not.
#include <functional>
#include <unistd.h>

static void pause_briefly() { usleep(10); }

// rtguard: critical
void *control(void *) {
    std::function<void()> task = pause_briefly;
    task();  // note
    bool smaller = std::less<int>()(1, 2);
    auto direct = [] { usleep(10); };  // expect: RT-4
    direct();
    return smaller ? nullptr : nullptr;
}
