// Shared declarations for the multi-file regression case.
#ifndef PROJECT_H
#define PROJECT_H
void *control_loop(void *arg);
void log_status(int position);
int ping(int n);
int pong(int n);
#endif
