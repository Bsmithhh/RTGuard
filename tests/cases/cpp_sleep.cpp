// CPP-2: std::this_thread::sleep_for() and sleep_until().
#include <chrono>
#include <thread>

using namespace std::chrono_literals;

namespace sim { inline void sleep_for(int) {} }  // same name, not the standard one
struct Pacer { void sleep_for(std::chrono::milliseconds) {} };

static void pause_briefly() {
    std::this_thread::sleep_for(std::chrono::microseconds(50));  // expect: CPP-2
}

// Not a critical thread.
void *background(void *) {
    std::this_thread::sleep_for(1s);
    return nullptr;
}

// rtguard: critical
void *control(void *) {
    std::this_thread::sleep_for(std::chrono::milliseconds(1));  // expect: CPP-2
    std::this_thread::sleep_for(500us);  // expect: CPP-2
    std::this_thread::sleep_for(std::chrono::duration<double>(0.001));  // expect: CPP-2
    std::this_thread::sleep_until(std::chrono::steady_clock::now() + 1ms);  // expect: CPP-2
    {
        using namespace std::this_thread;
        sleep_for(2ms);  // expect: CPP-2
    }
    sim::sleep_for(1);
    Pacer().sleep_for(std::chrono::milliseconds(1));
    std::this_thread::yield();
    pause_briefly();
    return nullptr;
}
