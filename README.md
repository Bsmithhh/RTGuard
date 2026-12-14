# RTGuard

RTGuard is a static analysis tool for C/C++ code written for QNX 8.0. It finds
calls inside time-critical threads that can make those threads miss their
deadlines, and suggests a fix for each one.

It runs on your development machine, not the target. It parses code with
Clang against QNX's own headers, so it understands the code the way a compiler
does instead of searching text.

Built for the QNX Global Hackathon (Developer Tooling & Host Tools).

## Example

```c
#include <stdio.h>
#include <unistd.h>

static void log_status(void) {
    printf("ok\n");
}

static void wait_a_bit(void) {
    log_status();
    sleep(1);
}

// rtguard: critical
void *control_loop(void *arg) {
    wait_a_bit();
    return NULL;
}
```

```
$ python -m rtguard examples/bad/helpers.c
examples/bad/helpers.c:5:5: warning: [RT-2] printf does stdio/file I/O, which can block on the resource manager
  note: called from control_loop -> wait_a_bit -> log_status
  fix: log with slog2f() or write to a buffer and flush it from a non-critical thread
examples/bad/helpers.c:10:5: warning: [RT-4] sleep suspends the thread, possibly longer than requested
  note: called from control_loop -> wait_a_bit
  fix: wait on a periodic timer (timer_create() with a pulse) instead of sleeping
```

Both problems are hidden inside helper functions. RTGuard follows the calls
from `control_loop` down to them, and the `note:` line shows the path.

For a larger example, see the motor controller in `examples/demo/`: a
SCHED_FIFO control loop with seven real-time bugs, and a fixed version that
RTGuard reports as clean.

## How it works

1. **Parse** the file with libclang, using the QNX 8.0 headers (`rtguard/parse.py`).
2. **Find critical threads:** functions started by `pthread_create` with
   attributes set to `SCHED_FIFO` or `SCHED_RR`, plus any function marked
   `// rtguard: critical` (`rtguard/threads.py`).
3. **Walk the calls** reachable from each critical function, following helper
   functions defined in the same file (`rtguard/callgraph.py`).
4. **Match** each call against `rules.yaml` (`rtguard/rules.py`).
5. **Report** compiler-style warnings that editors and CI can parse
   (`rtguard/report.py`).

`rtguard/check.py` runs these steps for one file, and `rtguard/__main__.py`
is the command line.

## Setup

Requires Python 3.9 or later and the
[QNX SDP 8.0](https://www.qnx.com/products/everywhere/) installed at
`~/qnx800` (RTGuard reads the headers in `~/qnx800/target/qnx/usr/include`).

```sh
git clone git@github.com:Bsmithhh/RTGuard.git
cd RTGuard
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
source .venv/bin/activate
```

## Usage

```sh
python -m rtguard <file> [<file> ...]
```

Run it from the repository root, or from anywhere with the repository on
`PYTHONPATH`:

```sh
PYTHONPATH=/path/to/RTGuard python -m rtguard src/*.c
```

Each warning is printed as `file:line:column: warning: [RULE] ...`, followed by
a `fix:` line. Warnings for calls inside helper functions also get a `note:`
line with the call path from the critical thread. Warnings are sorted by file
and line.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | No warnings |
| 1 | At least one warning |
| 2 | Usage error, or a file could not be parsed (Clang's errors are printed to stderr) |

Exit code 2 means the results are incomplete. For example, a missing header
produces exit code 2 instead of a misleading clean result. Any non-zero code fails a
CI step:

```sh
python -m rtguard src/*.c || exit 1
```

### Marking critical threads

RTGuard treats a thread as critical when it is started with a real-time
scheduling policy:

```c
pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
pthread_create(&tid, &attr, control_loop, NULL);   // control_loop is critical
```

To mark a function as critical in any other case, put this comment on the
line directly above it:

```c
// rtguard: critical
void *control_loop(void *arg) { ... }
```

### From Python

```python
from rtguard.check import check_file

for call, rule, chain in check_file("examples/bad/timeout.c"):
    print(call.location.line, rule["id"], " -> ".join(chain or []))
```

## Rules

Each rule links to the QNX 8.0 documentation it is based on.

| ID | Flags | Suggested fix | Docs |
|---|---|---|---|
| QNX-1 | `MsgSend()`, `MsgSendv()` with no `TimerTimeout()` right before: block until the server replies | Arm `TimerTimeout()` before the call | [MsgSend()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgsend.html) |
| QNX-2 | `MsgReceive()`, `MsgReceivev()` with no `TimerTimeout()` right before: block until a message arrives | Arm `TimerTimeout()` before the call | [MsgReceive()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreceive.html) |
| QNX-3 | `InterruptWait()` with no `TimerTimeout()` right before: blocks until an interrupt occurs | Arm `TimerTimeout()` before the call | [InterruptWait()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/i/interruptwait.html) |
| RT-1 | `malloc`, `calloc`, `realloc`, `free`: unbounded allocation time | Allocate at init; reuse buffers or a fixed pool | [malloc()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/malloc.html) |
| RT-2 | `printf`, `fopen`, `fwrite` and other stdio: can block on a resource manager | `slog2f()`, or buffer and flush from a non-critical thread | [slog2f()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/slog2f.html) |
| RT-3 | `pthread_mutex_lock()`, `SyncMutexLock()`: block until the owner unlocks | Short critical sections, or `pthread_mutex_trylock()` with a fallback | [SyncMutexLock()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/syncmutexlock.html) |
| RT-4 | `sleep`, `usleep`, `delay`, `nanosleep`: suspend the thread | Wait on a periodic timer instead | [delay()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/d/delay.html) |
| RT-5 | `pthread_cond_wait()`, `sem_wait()`: block with no time limit | `pthread_cond_timedwait()`, `sem_timedwait()` | [pthread_cond_wait()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/p/pthread_cond_wait.html) |
| QNX-8 | `pthread_attr_setschedpolicy()` with `SCHED_FIFO`/`SCHED_RR` but no `PTHREAD_EXPLICIT_SCHED`: QNX ignores the policy and the thread inherits its creator's | Call `pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED)` | [pthread_attr_setschedpolicy()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/p/pthread_attr_setschedpolicy.html) |
| QNX-7 | `name_open()`, `ConnectAttach()`, `ChannelCreate()` inside a loop in a critical thread: repeats setup every cycle (best practice) | Call it once before the loop and reuse the result | [name_open()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/n/name_open.html) |
| QNX-6 | Any call between `TimerTimeout()` and the blocking call: the timeout is one-shot, so that call uses it up and the blocking call has none | Call `TimerTimeout()` immediately before the blocking call | [TimerTimeout()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html) |

### Planned

| ID | Flags |
|---|---|
| QNX-4 | A timeout on `MsgSend()` that won't fire because the server's channel uses `_NTO_CHF_UNBLOCK` |
| QNX-5 | `read()`/`write()`/`open()` on devices, which are messages to a resource manager |

### Known limitations

- QNX-6 flags any call between `TimerTimeout()` and the blocking call. Calls
  that make no kernel call, like `strlen()`, and error handling that only
  runs when `TimerTimeout()` fails, such as `perror()`, are flagged too. So is
  a function call inside `TimerTimeout()`'s own arguments, which also makes
  the blocking call after it look unprotected (QNX-1 to 3).
- QNX-6 and QNX-7, and the `TimerTimeout()` check for QNX-1 to 3, look only
  inside the critical function itself, not inside the helpers it calls.
- Only calls in the file being scanned are followed; functions defined in
  other files are not.
- The scheduling policy must be written as `SCHED_FIFO` or `SCHED_RR` in the
  `pthread_attr_setschedpolicy()` call. A policy held in a variable, or
  attributes set up inside a helper function, are not tracked. Use
  `// rtguard: critical` for those threads.
- C++ files that include standard library headers (`<vector>`, `<cstdio>`)
  fail to parse, because the QNX C++ headers are not on the include path yet.
  RTGuard reports the error and exits with code 2. C++ code without those
  headers works.

## Adding a rule

Add an entry to `rules.yaml`. No code changes are needed for rules that match
by function name:

```yaml
- id: RT-6
  functions: [some_function]
  message: what goes wrong
  fix: what to do instead
  doc: https://www.qnx.com/developers/docs/8.0/...
```

## Testing

```sh
.venv/bin/pytest -q
```

The suite has one test per rule, the expected warnings for every file in
`examples/bad/`, a check that every file in `examples/good/` and the fixed
demo produce no warnings, and command-line tests for the exit codes. It is
skipped if the QNX headers are not installed.

### Building the examples with qcc

Every example is real QNX 8.0 code. This compiles each one with `qcc` for
aarch64 and prints PASS or FAIL per file:

```sh
docker/build_examples.sh
```

`qcc` runs only on Linux x86_64, so on other hosts the script runs itself
inside the QNX SDP Docker container (default name `qnx-build`; set
`RTGUARD_CONTAINER` to use another). The repository must be in a directory
that is mounted into the container, such as your home directory. The script
exits 0 if every file compiles, 1 if any fails, and 2 if Docker, the
container or the SDP is missing.

## Project layout

```
rtguard/
  __main__.py    command line (python -m rtguard)
  check.py       run every check on one file
  parse.py       libclang setup with QNX flags
  threads.py     find critical thread functions
  callgraph.py   collect calls reachable from a function
  rules.py       load and match rules
  report.py      print warnings
rules.yaml       the rules
examples/
  bad/           one or more problems per file
  good/          fixed versions; RTGuard reports nothing
  demo/          motor controller demo and its fixed version
tests/           pytest suite
docker/          qcc build for the examples
```
