// C++ that uses the standard library: parsed with QNX's libc++ headers.
// Container calls (push_back) match no rule; std::mutex::lock is CPP-1.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <iostream>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include <sys/neutrino.h>
#include <unistd.h>

namespace motor {
struct Sample { int v; };

template <typename T> T clamp_value(T x) {
    if (x > 10) std::free(nullptr);  // expect: RT-1
    return x;
}

class Controller {
public:
    void step(int coid) {
        std::vector<int> history;
        history.push_back(1);
        std::printf("step\n");  // expect: RT-2
        uint64_t t = 1000;
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, nullptr, &t, nullptr);
        MsgSend(coid, buf_, sizeof buf_, buf_, sizeof buf_);
        Sample *p = new Sample;  // expect: RT-1
        delete p;  // expect: RT-1
        clamp_value(history[0]);
        auto pause = [] { ::usleep(10); };  // expect: RT-4
        pause();
        lock_.lock();  // expect: CPP-1
        lock_.unlock();
    }
private:
    char buf_[8];
    std::mutex lock_;
};
}  // namespace motor

static motor::Controller controller;

// rtguard: critical
void *control(void *arg) {
    for (;;) controller.step(*static_cast<int *>(arg));
}
