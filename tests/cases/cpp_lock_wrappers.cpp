// CPP-1 for lock wrappers: flagged only when they lock a standard mutex.
#include <chrono>
#include <mutex>
#include <shared_mutex>

struct SpinLock {  // a mutex class of its own
    void lock() {}
    bool try_lock() { return true; }
    void unlock() {}
};
struct NamedMutex : std::mutex {};  // derives from std::mutex

SpinLock spin, spin2;
NamedMutex named;
std::mutex m;
std::timed_mutex tm;

// rtguard: critical
void *control(void *) {
    std::lock_guard<SpinLock> custom(spin);  // note
    std::unique_lock<SpinLock> custom_unique(spin2);  // note
    custom_unique.unlock();
    custom_unique.lock();  // note
    std::lock(spin, spin2);  // note
    std::lock_guard<NamedMutex> derived(named);  // expect: CPP-1
    std::scoped_lock mixed(spin, m);  // expect: CPP-1
    std::unique_lock<std::timed_mutex> until(tm, std::chrono::steady_clock::now());
    return nullptr;
}
