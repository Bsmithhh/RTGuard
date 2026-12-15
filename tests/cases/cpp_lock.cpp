// CPP-1: acquiring a std::mutex or another standard lock without a timeout.
#include <chrono>
#include <mutex>
#include <shared_mutex>
#include <utility>

std::mutex m;
std::recursive_mutex rm;
std::timed_mutex tm;
std::recursive_timed_mutex rtm;
std::shared_mutex sm;
std::shared_timed_mutex stm;

// A class of its own with the same method names: not a standard mutex.
class SpinLock {
public:
    void lock() { while (held_) {} held_ = true; }
    bool try_lock() { return !held_; }
    void unlock() { held_ = false; }
private:
    volatile bool held_ = false;
};
SpinLock spin;

// Derives from std::mutex, so its lock() is std::mutex::lock().
struct NamedMutex : std::mutex { const char *name = "state"; };
NamedMutex named;

static void update_state() {
    std::lock_guard<std::mutex> guard(m);  // expect: CPP-1
}

// Checked once per instantiation: lock_any(spin) is SpinLock::lock(),
// lock_any(m) is std::mutex::lock().
template <class Mutex> void lock_any(Mutex &mutex) {
    mutex.lock();  // expect: CPP-1
}

// Only ever instantiated with SpinLock: not reported.
template <class Mutex> void lock_custom(Mutex &mutex) {
    mutex.lock();
}

// Not a critical thread: nothing here is reported.
void *background(void *) {
    m.lock();
    std::lock_guard<std::recursive_mutex> guard(rm);
    return nullptr;
}

// rtguard: critical
void *control(void *) {
    m.lock();  // expect: CPP-1
    m.unlock();
    rm.lock();  // expect: CPP-1
    tm.lock();  // expect: CPP-1
    rtm.lock();  // expect: CPP-1
    sm.lock();  // expect: CPP-1
    sm.lock_shared();  // expect: CPP-1
    stm.lock_shared();  // expect: CPP-1
    named.lock();  // expect: CPP-1
    spin.lock();
    spin.try_lock();

    // Non-blocking or bounded: not reported.
    m.try_lock();
    tm.try_lock_for(std::chrono::microseconds(100));
    tm.try_lock_until(std::chrono::steady_clock::now());
    sm.try_lock_shared();
    std::try_lock(m, rm);

    std::unique_lock<std::mutex> held(m);  // expect: CPP-1
    held.unlock();
    held.lock();  // expect: CPP-1
    std::unique_lock<std::mutex> deferred(m, std::defer_lock);
    std::unique_lock<std::mutex> attempt(m, std::try_to_lock);
    std::unique_lock<std::timed_mutex> timed(tm, std::chrono::microseconds(100));
    std::unique_lock<std::mutex> empty;
    std::unique_lock<std::mutex> moved(std::move(deferred));
    moved.try_lock();
    m.lock();  // expect: CPP-1
    std::lock_guard<std::mutex> adopted(m, std::adopt_lock);
    std::scoped_lock both(rm, rtm);  // expect: CPP-1
    std::shared_lock<std::shared_mutex> reader(sm);  // expect: CPP-1
    std::shared_lock<std::shared_timed_mutex> timed_reader(stm, std::chrono::microseconds(100));
    std::lock(rm, rtm);  // expect: CPP-1

    update_state();
    lock_any(spin);
    lock_any(m);
    lock_custom(spin);

    // A generic lambda's body is a template: its calls can't be resolved
    // until it is called, so they get a note.
    auto lock_later = [](auto &mutex) { mutex.lock(); };  // note
    (void)lock_later;
    return nullptr;
}
