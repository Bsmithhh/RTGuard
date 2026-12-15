/*
 * sensor_hub.cpp: a C++ control thread that waits on other threads through
 * the standard library. RTGuard reports every wait. sensor_hub_fixed.cpp is
 * the same program with each one fixed.
 */
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <iostream>
#include <mutex>
#include <thread>
#include <pthread.h>
#include <sched.h>

struct Reading { int sensor; double value; };

class SensorHub {
public:
    // Called by the reader thread, which is not real-time.
    void publish(const Reading &reading) {
        std::lock_guard<std::mutex> guard(lock_);
        latest_ = reading;
        fresh_ = true;
        ready_.notify_one();
    }

    // Called by the control thread: waits for the reader.
    Reading wait_for_reading() {
        std::unique_lock<std::mutex> guard(lock_);
        ready_.wait(guard, [this] { return fresh_; });
        fresh_ = false;
        return latest_;
    }

private:
    std::mutex lock_;
    std::condition_variable ready_;
    Reading latest_{};
    bool fresh_ = false;
};

static SensorHub hub;
static std::atomic<bool> running{true};

static void read_sensors() {
    for (int i = 0; running; ++i) {
        hub.publish({0, i * 0.1});
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
}

static void *control_loop(void *) {
    std::thread reader(read_sensors);
    for (int cycle = 0; cycle < 1000; ++cycle) {
        Reading reading = hub.wait_for_reading();
        std::cout << "cycle " << cycle << " value " << reading.value << '\n';
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    running = false;
    reader.join();
    return nullptr;
}

int main() {
    pthread_attr_t attr;
    pthread_t control;
    sched_param param{};
    param.sched_priority = 50;
    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    pthread_attr_setschedparam(&attr, &param);
    pthread_create(&control, &attr, control_loop, nullptr);
    pthread_join(control, nullptr);
    return 0;
}
