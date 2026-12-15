// Blocking QNX/POSIX APIs, and bounded variants that must not be flagged.
#include <mqueue.h>
#include <poll.h>
#include <pthread.h>
#include <stdint.h>
#include <sys/neutrino.h>
#include <sys/select.h>
#include <time.h>

static pthread_rwlock_t rw = PTHREAD_RWLOCK_INITIALIZER;
static char buf[16];

// rtguard: critical
void *worker(void *arg) {
    int chid = *(int *)arg, coid = chid;
    struct _pulse pulse;
    struct pollfd pfd = { 0, POLLIN, 0 };
    fd_set fds;
    struct timespec soon = { 0, 1000 };
    mqd_t mq = 0;
    pthread_t other = 0;
    iov_t iov;

    MsgReceivePulse(chid, &pulse, sizeof pulse, NULL);  // expect: QNX-2
    MsgSendnc(coid, buf, sizeof buf, buf, sizeof buf);  // expect: QNX-1
    MsgSendvs(coid, &iov, 1, buf, sizeof buf);  // expect: QNX-1
    pthread_rwlock_rdlock(&rw);  // expect: RT-3
    pthread_rwlock_unlock(&rw);
    pthread_rwlock_wrlock(&rw);  // expect: RT-3
    pthread_rwlock_unlock(&rw);
    pthread_join(other, NULL);  // expect: RT-6
    ThreadJoin(1, NULL);  // expect: RT-6
    mq_receive(mq, buf, sizeof buf, NULL);  // expect: RT-7
    mq_send(mq, buf, sizeof buf, 0);  // expect: RT-7
    FD_ZERO(&fds);
    select(1, &fds, NULL, NULL, NULL);  // expect: RT-7
    poll(&pfd, 1, -1);  // expect: RT-7

    // Bounded or non-blocking variants: not flagged.
    if (pthread_rwlock_tryrdlock(&rw) == 0) {
        pthread_rwlock_unlock(&rw);
    }
    mq_timedreceive(mq, buf, sizeof buf, NULL, &soon);
    pthread_timedjoin_monotonic(other, NULL, &soon);
    return NULL;
}
