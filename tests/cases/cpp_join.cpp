// CPP-3: std::thread::join().
#include <thread>

struct Job { void join() {} };  // same name, not std::thread

static void noop() {}

static void stop_worker(std::thread &worker) {
    worker.join();  // expect: CPP-3
}

// Only instantiated with Job, so this is Job::join(): not reported.
template <class T> void finish(T &task) {
    task.join();
}

// Not a critical thread.
void *background(void *) {
    std::thread t(noop);
    t.join();
    return nullptr;
}

// rtguard: critical
void *control(void *) {
    std::thread worker(noop);
    worker.join();  // expect: CPP-3
    std::thread other(noop);
    if (other.joinable()) other.join();  // expect: CPP-3
    std::thread *owned = new std::thread(noop);  // expect: RT-1
    owned->join();  // expect: CPP-3
    std::thread spare(noop);
    spare.detach();
    Job job;
    job.join();
    std::thread helper(noop);
    stop_worker(helper);
    finish(job);
    return nullptr;
}
