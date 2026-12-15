/*
 * motor_controller_fixed.c: motor_controller.c with every RTGuard warning
 * fixed. RTGuard reports nothing for this file.
 *
 *   QNX-8  PTHREAD_EXPLICIT_SCHED, so SCHED_FIFO actually takes effect
 *   QNX-7  name_open() once, before the loop
 *   RT-3   pthread_mutex_trylock(); keep the last setpoint if the lock is busy
 *   QNX-6  TimerTimeout() immediately before MsgSend()
 *   QNX-1  ...so MsgSend() is bounded to 500 us
 *   RT-2   no printf in the control loop; the logger thread prints instead
 *   RT-4   wait for a 1 ms periodic timer pulse instead of delay()
 *   QNX-2  ...with a TimerTimeout() watchdog, so a stopped timer can't stall it
 */
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>
#include <sys/neutrino.h>
#include <sys/dispatch.h>

#define CMD_SET_SPEED 1
#define PULSE_TICK    _PULSE_CODE_MINAVAIL

struct motor_cmd { int type; int speed; };
struct motor_reply { int status; int position; };

static pthread_mutex_t state_lock = PTHREAD_MUTEX_INITIALIZER;
static int setpoint;  // written by the UI
static volatile int last_position;
static volatile unsigned cycles;

// Not real-time: printing and sleeping here is fine.
static void *logger(void *arg) {
    for (;;) {
        printf("cycles=%u position=%d\n", cycles, last_position);
        sleep(1);
    }
    return NULL;
}

static void *control_loop(void *arg) {
    uint64_t timeout = 500 * 1000;  // 500 us
    uint64_t tick_timeout = 2 * 1000 * 1000;  // 2 ms: two missed ticks
    struct motor_cmd cmd = { CMD_SET_SPEED, 0 };
    struct motor_reply reply;
    struct _pulse pulse;
    struct sigevent tick;
    timer_t timer;
    struct itimerspec period = { { 0, 1000000 }, { 0, 1000000 } };  // 1 ms

    // Set up once, before the loop.
    int coid = name_open("motor", 0);
    int chid = ChannelCreate(0);
    int tick_coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
    if (coid == -1 || chid == -1 || tick_coid == -1) {
        return NULL;
    }
    SIGEV_PULSE_INIT(&tick, tick_coid, SIGEV_PULSE_PRIO_INHERIT,
                     PULSE_TICK, 0);
    timer_create(CLOCK_MONOTONIC, &tick, &timer);
    timer_settime(timer, 0, &period, NULL);

    for (;;) {
        // Next tick. The watchdog bounds the wait if the timer ever stops.
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, NULL, &tick_timeout, NULL);
        MsgReceivePulse(chid, &pulse, sizeof pulse, NULL);

        if (pthread_mutex_trylock(&state_lock) == 0) {
            cmd.speed = setpoint;
            pthread_mutex_unlock(&state_lock);
        }

        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY,
                     NULL, &timeout, NULL);
        if (MsgSend(coid, &cmd, sizeof cmd, &reply, sizeof reply) == 0) {
            last_position = reply.position;  // the logger prints it
        }
        cycles++;
    }
    return NULL;
}

int main(void) {
    pthread_t ctl_tid, log_tid;
    pthread_attr_t attr;
    struct sched_param param = { .sched_priority = 50 };

    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    pthread_attr_setschedparam(&attr, &param);
    pthread_create(&ctl_tid, &attr, control_loop, NULL);

    pthread_create(&log_tid, NULL, logger, NULL);

    pthread_join(ctl_tid, NULL);
    return 0;
}
