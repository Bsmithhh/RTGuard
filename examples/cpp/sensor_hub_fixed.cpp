/*
 * sensor_hub_fixed.cpp: sensor_hub.cpp with every RTGuard warning fixed.
 * RTGuard reports nothing for this file.
 *
 *   CPP-1  try_take() uses std::try_to_lock; if the reader holds the lock,
 *          the control thread keeps its last reading instead of waiting
 *   CPP-4  no condition variable: the control thread polls once per tick
 *   CPP-5  the control thread stores its state in atomics; a logger thread
 *          that is not real-time prints them
 *   CPP-2  each cycle waits for a 1 ms timer pulse, bounded by TimerTimeout()
 *   CPP-3  main(), not the control thread, joins the other threads
 */
#include <atomic>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <mutex>
#include <thread>
#include <pthread.h>
#include <sched.h>
#include <time.h>
#include <sys/neutrino.h>

struct Reading { int sensor; double value; };

class SensorHub {
public:
    // Called by the reader thread, which is not real-time.
    void publish(const Reading &reading) {
        std::lock_guard<std::mutex> guard(lock_);
        latest_ = reading;
        fresh_ = true;
    }

    // Called by the control thread: never waits for the lock.
    bool try_take(Reading &out) {
        std::unique_lock<std::mutex> guard(lock_, std::try_to_lock);
        if (!guard.owns_lock() || !fresh_) {
            return false;
        }
        out = latest_;
        fresh_ = false;
        return true;
    }

private:
    std::mutex lock_;
    Reading latest_{};
    bool fresh_ = false;
};

static SensorHub hub;
static std::atomic<bool> running{true};
static std::atomic<int> last_cycle{0};
static std::atomic<double> last_value{0.0};

static void read_sensors() {
    for (int i = 0; running; ++i) {
        hub.publish({0, i * 0.1});
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
}

// Not real-time: printing and sleeping here is fine.
static void log_progress() {
    while (running) {
        std::cout << "cycle " << last_cycle << " value " << last_value << '\n';
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
    }
}

static void *control_loop(void *) {
    // Set up a 1 ms periodic timer pulse once, before the loop.
    int chid = ChannelCreate(0);
    int coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
    if (chid == -1 || coid == -1) {
        return nullptr;
    }
    struct sigevent tick;
    SIGEV_PULSE_INIT(&tick, coid, SIGEV_PULSE_PRIO_INHERIT, _PULSE_CODE_MINAVAIL, 0);
    timer_t timer;
    timer_create(CLOCK_MONOTONIC, &tick, &timer);
    struct itimerspec period = {{0, 1000000}, {0, 1000000}};
    timer_settime(timer, 0, &period, nullptr);

    uint64_t watchdog = 2 * 1000 * 1000;  // 2 ms: two missed ticks
    struct _pulse pulse;
    Reading reading{};
    for (int cycle = 0; cycle < 1000; ++cycle) {
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, nullptr, &watchdog, nullptr);
        MsgReceivePulse(chid, &pulse, sizeof pulse, nullptr);
        if (hub.try_take(reading)) {
            last_value = reading.value;
        }
        last_cycle = cycle;
    }
    return nullptr;
}

int main() {
    std::thread reader(read_sensors);
    std::thread logger(log_progress);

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

    running = false;
    reader.join();
    logger.join();
    return 0;
}
