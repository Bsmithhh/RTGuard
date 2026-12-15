// CPP-4: waiting on a condition variable without a timeout.
#include <chrono>
#include <condition_variable>
#include <mutex>

std::mutex m;
std::condition_variable cv;
std::condition_variable_any cva;
bool ready;

struct Event { void wait() {} };  // same name, not a condition variable

static void wait_ready(std::unique_lock<std::mutex> &lock) {
    cv.wait(lock, [] { return ready; });  // expect: CPP-4
}

// Instantiated with std::condition_variable below.
template <class Cond, class Lock> void wait_on(Cond &cond, Lock &lock) {
    cond.wait(lock);  // expect: CPP-4
}

// Instantiated only with Event: not reported.
template <class Cond> void wait_event(Cond &cond) {
    cond.wait();
}

// Not a critical thread.
void *background(void *) {
    std::unique_lock<std::mutex> lock(m);
    cv.wait(lock);
    return nullptr;
}

// rtguard: critical
void *control(void *) {
    std::unique_lock<std::mutex> lock(m, std::defer_lock);
    cv.wait(lock);  // expect: CPP-4
    cv.wait(lock, [] { return ready; });  // expect: CPP-4
    cva.wait(m);  // expect: CPP-4
    cva.wait(lock, [] { return ready; });  // expect: CPP-4

    // Bounded waits: not reported.
    cv.wait_for(lock, std::chrono::milliseconds(1));
    cv.wait_until(lock, std::chrono::steady_clock::now());
    cv.wait_for(lock, std::chrono::milliseconds(1), [] { return ready; });
    cva.wait_for(m, std::chrono::milliseconds(1));
    cv.notify_one();

    Event event;
    event.wait();
    wait_ready(lock);
    wait_on(cv, lock);
    wait_event(event);
    return nullptr;
}
