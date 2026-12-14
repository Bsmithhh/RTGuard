/*
 * motor_controller.c: RTGuard demo program.
 *
 * A SCHED_FIFO control thread runs a 1 ms loop: it reads the speed setpoint
 * shared with the rest of the system, sends it to the motor driver over QNX
 * message passing, and records the position the driver replies with.
 * A normal-priority logger thread prints statistics once a second.
 *
 * It compiles cleanly with qcc and looks reasonable, but the control thread
 * can miss its deadline in several ways. Run: python -m rtguard <this file>
 * The corrected version is motor_controller_fixed.c.
 */
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/neutrino.h>
#include <sys/dispatch.h>

#define CMD_SET_SPEED 1

struct motor_cmd { int type; int speed; };
struct motor_reply { int status; int position; };

static pthread_mutex_t state_lock = PTHREAD_MUTEX_INITIALIZER;
static int setpoint;  // written by the UI
static volatile int last_position;
static volatile unsigned cycles;

static void log_status(int position) {
    printf("position=%d\n", position);
}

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
    struct motor_cmd cmd = { CMD_SET_SPEED, 0 };
    struct motor_reply reply;

    for (;;) {
        int coid = name_open("motor", 0);
        if (coid == -1) {
            continue;
        }

        pthread_mutex_lock(&state_lock);
        cmd.speed = setpoint;
        pthread_mutex_unlock(&state_lock);

        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY,
                     NULL, &timeout, NULL);
        log_status(last_position);
        if (MsgSend(coid, &cmd, sizeof cmd, &reply, sizeof reply) == 0) {
            last_position = reply.position;
        }

        name_close(coid);
        cycles++;
        delay(1);  // 1 ms period
    }
    return NULL;
}

int main(void) {
    pthread_t ctl_tid, log_tid;
    pthread_attr_t attr;
    struct sched_param param = { .sched_priority = 50 };

    pthread_attr_init(&attr);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    pthread_attr_setschedparam(&attr, &param);
    pthread_create(&ctl_tid, &attr, control_loop, NULL);

    pthread_create(&log_tid, NULL, logger, NULL);

    pthread_join(ctl_tid, NULL);
    return 0;
}
