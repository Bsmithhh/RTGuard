# RTGuard

RTGuard is a static analysis tool for C and C++ code written for QNX 8.0. It
finds calls inside time-critical threads that can block, and so can make
those threads miss their deadlines, and suggests a fix for each one. In C++
it also checks the standard library's blocking operations: `std::mutex`
locks, `std::this_thread::sleep_for()`, `std::thread::join()`,
`std::condition_variable::wait()` and `std::cout`.

It runs on your development machine, not the target. It parses code with
Clang against QNX's own headers, so it understands the code the way a compiler
does instead of searching text.

RTGuard reports *potentially* blocking calls on paths it can see. It cannot
prove that a deadline is missed, and a clean result means "no known pattern
found", not "real-time safe".

Built for the QNX Global Hackathon (Developer Tooling & Host Tools).
Released under the [MIT License](LICENSE).

## For judges: try it in two minutes

You need the QNX SDP 8.0 headers (RTGuard reads them; it does not need `qcc`
or a target) and Python 3.9 or later. Tested on macOS (Apple Silicon).

```sh
git clone https://github.com/Bsmithhh/RTGuard.git && cd RTGuard
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m rtguard examples/demo/motor_controller.c
```

If the SDP is not at `~/qnx800`, point RTGuard at it with
`--qnx-target ~/path/to/qnx800/target/qnx`, or `source qnxsdp-env.sh` first,
which sets `$QNX_TARGET`.

Expected output (exit code 1, because there are warnings):

```
examples/demo/motor_controller.c:32:5: warning: [RT-2] printf does stdio/file I/O, which can block on the resource manager
  note: called from control_loop -> log_status
  fix: log with slog2f() or write to a buffer and flush it from a non-critical thread
examples/demo/motor_controller.c:50:20: warning: [QNX-7] name_open sets up a connection on every loop iteration, adding avoidable work to each cycle
  fix: call it once before the loop and reuse the result
examples/demo/motor_controller.c:55:9: warning: [RT-3] pthread_mutex_lock blocks until the lock's current holder releases it
  fix: keep the critical section short, or use the trylock variant with a fallback (QNX advises against mutex timeouts)
examples/demo/motor_controller.c:61:9: warning: [QNX-6] log_status runs between TimerTimeout() and the blocking call, so it uses up the timeout and the blocking call has none
  fix: call TimerTimeout() immediately before the blocking call
examples/demo/motor_controller.c:62:13: warning: [QNX-1] MsgSend blocks until the server replies
  fix: call TimerTimeout() with _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY immediately before the call
examples/demo/motor_controller.c:68:9: warning: [RT-4] delay suspends the thread, possibly longer than requested
  fix: wait for a periodic timer pulse (timer_create(), then MsgReceivePulse() bounded by TimerTimeout()) instead of sleeping
examples/demo/motor_controller.c:79:5: warning: [QNX-8] pthread_attr_setschedpolicy has no effect, because the thread inherits its creator's scheduling policy by default
  fix: call pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED) before pthread_create()
```

Things to notice:

- **QNX-8, line 79:** the control thread asks for `SCHED_FIFO`, but without
  `PTHREAD_EXPLICIT_SCHED` QNX ignores it, so the "real-time" thread isn't.
- **RT-2, line 32:** the `printf` is inside a helper; the `note:` line shows
  how the control thread reaches it.
- **Lines 38-39:** the `logger` thread also calls `printf` and `sleep`, but
  it is not real-time, so nothing is reported.
- **QNX-6 and QNX-1, lines 59-62:** `TimerTimeout()` is armed, but
  `log_status()` runs first and uses up the timeout, so `MsgSend` is unbounded.

The fixed version reports nothing and exits 0:

```sh
.venv/bin/python -m rtguard examples/demo/motor_controller_fixed.c; echo $?
```

A C++ version, with the standard library's locks, condition variables,
sleeps, joins and `std::cout`, is in `examples/cpp/`:

```sh
.venv/bin/python -m rtguard examples/cpp/sensor_hub.cpp        # 5 warnings, CPP-1 to CPP-5
.venv/bin/python -m rtguard examples/cpp/sensor_hub_fixed.cpp  # nothing, exit 0
```

Run the tests with `.venv/bin/pytest -q` (see [Testing](#testing)).

## QNX 8.0 environment

| | |
|---|---|
| QNX version | QNX SDP 8.0 (the headers' `<sys/neutrino.h>` sets `_NTO_VERSION` to 800) |
| Where RTGuard runs | On the development host. It is a host tool: no QNX target, hardware or QEMU image is needed to use it |
| Code it analyses | C and C++ for QNX 8.0 on aarch64 (`aarch64le`), parsed as target `aarch64-unknown-nto-qnx8.0.0` against the SDP's `target/qnx/usr/include` and, for C++, its libc++ (`usr/include/c++/v1`); see `rtguard/parse.py:qnx_args` |
| Analysis toolchain | Python 3.9+, libclang 18.1.1 (from `requirements.txt`), the SDP 8.0 headers |
| Example build toolchain | SDP 8.0 `qcc -Vgcc_ntoaarch64le` for C and `q++` for C++ (see [Building the examples with qcc](#building-the-examples-with-qcc)) |
| Tested on | macOS on Apple Silicon, Python 3.9.6 and 3.13.9 |

No QNX target was used: RTGuard's output was verified by its test suite on
the host. Whether the examples compile with `qcc` is checked by
`docker/build_examples.sh`, whose result is not recorded in this repository.

## How it works

1. **Parse** each file with libclang for the QNX aarch64 target, using the
   QNX 8.0 headers and, for C++, QNX's libc++ headers (`rtguard/parse.py`).
2. **Find critical threads:** functions started by `pthread_create` with
   attributes set to `SCHED_FIFO` or `SCHED_RR`, plus any function marked
   `// rtguard: critical` (`rtguard/threads.py`).
3. **Walk the calls** reachable from each critical function, following helper
   functions defined in any of the files given, so a call into another file
   is followed into it. Each function is visited once, so recursion
   terminates. Calls RTGuard cannot follow (function pointers, virtual calls,
   functions defined in no file given) are reported as notes
   (`rtguard/callgraph.py`).
4. **Match** each call against `rules.yaml` by the function it resolves to,
   not just its name: a rule fires only for the function declared in the QNX
   headers, so your own `delay()` or a C++ `Pool::free()` method is not
   flagged. C++ standard-library operations are matched by their qualified
   declaration (`std::mutex::lock`) and overload, so a class of your own
   with a `lock()` method is not flagged either (`rtguard/rules.py`,
   `rtguard/cxx.py`). RTGuard does not walk into libc++'s implementation.
5. **Check `TimerTimeout()`** with the statement structure: a blocking call is
   bounded only if `TimerTimeout()` is armed earlier in the same block with
   flags for the states the call blocks in, with no call that could use up
   the timeout in between, and the call is not in a loop
   (`callgraph.py:timeout_effects`).
6. **Report** compiler-style warnings that editors and CI can parse, or JSON
   (`rtguard/report.py`).

`rtguard/check.py` runs these steps for a set of files, and `rtguard/__main__.py`
is the command line.

## Setup

Requires Python 3.9 or later and the
[QNX SDP 8.0](https://www.qnx.com/products/everywhere/). RTGuard only reads
the SDP's headers, in `<QNX target>/usr/include`. It looks for the QNX target
directory in this order:

1. `--qnx-target DIR`
2. `$QNX_TARGET` (set by the SDP's `qnxsdp-env.sh`)
3. `~/qnx800/target/qnx`

```sh
git clone https://github.com/Bsmithhh/RTGuard.git
cd RTGuard
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
source .venv/bin/activate
```

## Usage

```sh
python -m rtguard [--qnx-target DIR] [--format text|json] [--separate]
                  [-I DIR] [-D NAME[=VALUE]] <file> [<file> ...]
```

The files given are checked as **one program**: a critical thread in one file
that calls a function defined in another is followed into it, and a thread
started in one file whose function is defined in another is found. Give
every source file of the program, and the same `-I` and `-D` options you
compile with, so that project headers are found:

```sh
python -m rtguard -I include -D USE_SLOG src/*.c
```

To check files that belong to different programs, add `--separate`: each
file is then checked on its own, and a call into another file gets a note
instead. C++ files (`.cpp`, `.cc`, `.cxx`, `.hpp`, ...) are parsed with QNX's
libc++ headers.

Run it from the repository root, or from anywhere with the repository on
`PYTHONPATH`:

```sh
PYTHONPATH=/path/to/RTGuard python -m rtguard src/*.c
```

Each warning is printed as `file:line:column: warning: [RULE] ...`, followed by
a `fix:` line. Warnings for calls inside helper functions also get a `note:`
line with the call path from the critical thread; very long paths are
shortened in the middle. Output is sorted by file and line.

A call RTGuard cannot see into gets a separate note, so a gap in the analysis
is never silent:

```
unfollowed.c:11:5: note: [not followed] call through 'hook' is not followed (function pointer or other indirect call); calls made through it are not checked
```

`--format json` prints one JSON array with an entry per warning and note:
`file`, `line`, `column`, `severity` (`warning` or `note`), `rule`, `call`,
`message`, `fix`, `doc` and `call_chain`.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | No warnings (notes may still be printed) |
| 1 | At least one warning |
| 2 | Usage error, QNX headers not found, or a file could not be parsed (Clang's errors are printed to stderr) |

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

To mark a function as critical in any other case, put this comment above it
(blank lines in between are allowed):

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

`check_files(paths, extra_args=["-Iinclude"])` checks several files as one
program.

## Rules

RTGuard has 18 rules. Each links to the QNX 8.0 documentation it is based on.
The C++ rules (CPP-1 to CPP-5) link to the POSIX call that QNX's libc++
builds the operation on (`c++/v1/__threading_support`), because QNX does not
document the C++ standard library itself.

| ID | Flags | Suggested fix | Docs |
|---|---|---|---|
| QNX-1 | `MsgSend()` and its variants (`MsgSendv`, `MsgSendnc`, `MsgSendsv`, `MsgSendvs`, ...) not bounded by `TimerTimeout()`: block until the server replies | Arm `TimerTimeout()` with `_NTO_TIMEOUT_SEND \| _NTO_TIMEOUT_REPLY` right before the call | [MsgSend()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgsend.html) |
| QNX-2 | `MsgReceive()`, `MsgReceivev()`, `MsgReceivePulse()` not bounded by `TimerTimeout()`: block until a message arrives | Arm `TimerTimeout()` with `_NTO_TIMEOUT_RECEIVE` right before the call | [MsgReceive()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreceive.html) |
| QNX-3 | `InterruptWait()` not bounded by `TimerTimeout()`: blocks until an interrupt occurs | Arm `TimerTimeout()` with `_NTO_TIMEOUT_INTR` right before the call | [InterruptWait()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/i/interruptwait.html) |
| RT-1 | `malloc`, `calloc`, `realloc`, `free`, C++ `new` and `delete` (not placement new): unbounded allocation time | Allocate at init; reuse buffers or a fixed pool | [malloc()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/malloc.html) |
| RT-2 | `printf`, `fopen`, `fwrite` and other stdio: can block on a resource manager | `slog2f()`, or buffer and flush from a non-critical thread | [slog2f()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/slog2f.html) |
| RT-3 | `pthread_mutex_lock()`, `SyncMutexLock()`, `pthread_rwlock_rdlock()`, `pthread_rwlock_wrlock()`: block until the holder releases the lock | Short critical sections, or the trylock variant with a fallback | [SyncMutexLock()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/syncmutexlock.html) |
| RT-4 | `sleep`, `usleep`, `delay`, `nanosleep`: suspend the thread | Wait for a periodic timer pulse instead | [delay()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/d/delay.html) |
| RT-5 | `pthread_cond_wait()`, `sem_wait()`: block with no time limit | `pthread_cond_timedwait()`, `sem_timedwait()` | [pthread_cond_wait()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/p/pthread_cond_wait.html) |
| RT-6 | `pthread_join()`, `ThreadJoin()`: block until the other thread exits | Join from a non-critical thread, or `pthread_timedjoin_monotonic()` | [pthread_join()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/p/pthread_join.html) |
| RT-7 | `mq_receive()`, `mq_send()`, `select()`, `pselect()`, `poll()`, `ppoll()`: wait on another process | Move the wait to a non-critical thread, or use a bounded variant | [mq_receive()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/mq_receive.html) |
| CPP-1 | `lock()` and `lock_shared()` on `std::mutex`, `std::recursive_mutex`, `std::timed_mutex`, `std::recursive_timed_mutex`, `std::shared_mutex`, `std::shared_timed_mutex`; `std::unique_lock::lock()`, `std::shared_lock::lock()`, `std::lock()`; and constructing `std::lock_guard`, `std::unique_lock`, `std::scoped_lock` or `std::shared_lock` on a standard mutex: wait, with no time limit, if another thread holds the lock. Not flagged: `try_lock()`, `try_lock_for()`, `try_lock_until()`, `std::try_lock()`, and lock constructors given `std::defer_lock`, `std::try_to_lock`, `std::adopt_lock` or a timeout. A wrapper around a mutex class of your own (`std::lock_guard<SpinLock>`) gets a note instead, because it is your class's `lock()` that runs | Short critical sections; `try_lock()`/`std::try_to_lock` with a fallback, or `try_lock_for()` on a `std::timed_mutex` | [pthread_mutex_lock()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/p/pthread_mutex_lock.html) |
| CPP-2 | `std::this_thread::sleep_for()`, `sleep_until()`: suspend the thread for at least the requested time, possibly longer | Wait for a periodic timer pulse instead | [nanosleep()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/n/nanosleep.html) |
| CPP-3 | `std::thread::join()` (and `std::jthread::join()`): wait, with no time limit, for the other thread to finish | Join from a non-critical thread | [pthread_join()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/p/pthread_join.html) |
| CPP-4 | `wait()` on `std::condition_variable` or `std::condition_variable_any`, with or without a predicate: waits, with no time limit, for a notification. `wait_for()` and `wait_until()` are not flagged | `wait_for()`/`wait_until()` with a deadline | [pthread_cond_wait()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/p/pthread_cond_wait.html) |
| CPP-5 | Output to `std::cout`, `std::cerr`, `std::clog` (and the wide versions) with `<<`, `put()`, `write()` or `flush()`: formatting, the stream's locking and buffering, and the write to the console's resource manager can each delay the thread. A chain (`std::cout << a << b`) is one warning. Output to a `std::ostringstream` or a stream class of your own is not flagged; output to a `std::ostream&` RTGuard cannot trace gets a note | `slog2f()`, or buffer and print from a non-critical thread | [slog2f()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/slog2f.html) |
| QNX-8 | `pthread_attr_setschedpolicy()` with `SCHED_FIFO`/`SCHED_RR` but no `PTHREAD_EXPLICIT_SCHED`: QNX ignores the policy and the thread inherits its creator's | Call `pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED)` | [pthread_attr_setschedpolicy()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/p/pthread_attr_setschedpolicy.html) |
| QNX-7 | `name_open()`, `ConnectAttach()`, `ChannelCreate()` inside a loop in a critical thread or its helpers: repeats setup every cycle (best practice) | Call it once before the loop and reuse the result | [name_open()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/n/name_open.html) |
| QNX-6 | A call between `TimerTimeout()` and the blocking call: the timeout applies to the thread's next kernel call, blocking or not, so that call can use it up and the blocking call has none. Calls known to make no kernel call (`strlen`, `memcpy`, ...; listed in `rules.yaml`) are allowed | Call `TimerTimeout()` immediately before the blocking call | [TimerTimeout()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html) |

### What counts as bounded by `TimerTimeout()`

```c
TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY,
             NULL, &timeout, NULL);      // bounds the MsgSend below
x = 1; memset(buf, 0, sizeof buf);       // no kernel calls: still bounded
if (MsgSend(...) == 0) { ... }

TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_REPLY, NULL, &timeout, NULL);
MsgSend(...);                            // QNX-1: the SEND-blocked state is unbounded

if (flag) TimerTimeout(...);             // arms nothing outside the if
MsgSend(...);                            // QNX-1

TimerTimeout(...);
for (;;) { MsgSend(...); }               // QNX-1: only the first iteration would be bounded

TimerTimeout(...);
printf("sending\n");                     // QNX-6: printf uses up the timeout
MsgSend(...);                            // QNX-1
```

The flags must cover every state the call can block in, as listed on the
[TimerTimeout()](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html)
page: `_NTO_TIMEOUT_SEND` and `_NTO_TIMEOUT_REPLY` for `MsgSend*()`,
`_NTO_TIMEOUT_RECEIVE` for `MsgReceive*()`, `_NTO_TIMEOUT_INTR` for
`InterruptWait()`. Flags held in a variable are not checked. A `NULL`
timeout passes the check; QNX then fails the call with `ETIMEDOUT` at once
instead of blocking, which is a poll rather than a bounded wait.

A `case` or `goto` label between the two calls ends the protection, because
control can reach the label without arming the timeout.

`if (TimerTimeout(...) == -1) { perror(...); return; }` also arms the timeout:
the if's body is treated as error handling that runs only when arming fails.
`if (TimerTimeout(...) != -1) { MsgSend(...); }`, with the blocking call
inside the body, is not recognized and is reported.

The QNX documentation says not to call any other function between
`TimerTimeout()` and the blocking call. RTGuard is slightly more lenient: it
allows a short list of C library functions that never enter the kernel
(`no_kernel_calls` in `rules.yaml`).

### Planned

| ID | Flags |
|---|---|
| QNX-4 | A timeout on `MsgSend()` that won't fire because the server's channel uses `_NTO_CHF_UNBLOCK` |
| QNX-5 | `read()`/`write()`/`open()` on devices, which are messages to a resource manager |

### Known limitations

- **You list the files.** RTGuard does not read `compile_commands.json` or a
  build system: pass the program's source files and its `-I`/`-D` options.
  A function defined in no file given is not followed and gets a
  `[not followed]` note. The files are assumed to be one program; for files
  from different programs use `--separate`, or a call could be followed into
  another program's function of the same name.
- **Indirect calls.** Calls through function pointers are not followed, and
  for virtual calls only the static target is checked, not overrides. Both
  get a note.
- **Look-alike names are matched conservatively.** A rule fires only for the
  function declared in the QNX headers. A function your code declares itself
  with the same name, with no definition in the file (for example a
  hand-written `void sleep(unsigned);`), is not flagged; it gets a note
  saying its name matches a rule.
- **`TimerTimeout()` is checked within one function.** Arming in a caller
  and blocking in a helper is not recognized. Any call that is not a known
  no-kernel-call function, including your own pure helpers, counts as using
  up the timeout (QNX-6). Flags are checked only when written as
  `_NTO_TIMEOUT_*` constants in the call.
- **QNX-7 sees loops in the same function** as the setup call. A loop in the
  caller around a helper that calls `name_open()` is not detected.
- **Critical-thread detection** needs the policy written as `SCHED_FIFO` or
  `SCHED_RR` in the `pthread_attr_setschedpolicy()` call. A policy held in a
  variable, attributes set up inside a helper function, and a thread that
  raises its own priority (`pthread_setschedparam()`) or is started with
  `ThreadCreate()` are not tracked. Use `// rtguard: critical` for those
  threads. The marker works on free functions, not C++ class methods. The
  thread function may be a function name (through casts and `&`) or a
  lambda; one held in a function-pointer variable gets a note instead.
- **C++: only the standard-library operations in CPP-1 to CPP-5 are
  checked.** Not checked: allocation inside the standard library
  (`push_back()`, `std::make_unique()`, `std::string`), opening a file
  stream (`std::ofstream`'s constructor or `open()`), `std::future`
  `get()`/`wait()`, `std::counting_semaphore::acquire()`, `std::latch` and
  `std::barrier` waits, and the join hidden in `std::jthread`'s destructor.
  These get a note instead of a warning: calls through `std::function`,
  output to a `std::ostream&` or file stream RTGuard cannot trace to
  `std::cout`, and a standard lock wrapper around a mutex class of your own
  (RTGuard does not follow that class's `lock()` from the wrapper).
- **C++ templates are checked per instantiation** that a critical thread
  reaches: `lock_any(m)` with a `std::mutex` is flagged, `lock_any(spin)`
  with your own class is not. Inside a generic lambda's body, which is
  never instantiated on its own, a call that depends on the template
  parameter gets a note.
- **A lambda's body counts as part of the function that writes it,** even
  when the lambda is passed to `std::thread` and runs in another thread. A
  blocking call there is reported against the enclosing critical thread.
- **libc++ on QNX 8.0:** `<csetjmp>` does not parse (QNX's `<setjmp.h>` and
  libc++ disagree about `longjmp()`), and `std::jthread` exists only with
  libc++'s experimental library (`-D_LIBCPP_ENABLE_EXPERIMENTAL`).
- **Parsing approximates `qcc`.** RTGuard uses Clang's QNX aarch64 target and
  the SDP headers, not `qcc`'s exact flags, so code that depends on
  GCC-only extensions or `qcc`-specific defines may not parse. Such files
  are reported with exit code 2, never as clean.
- **Name lists, not deep semantics.** RT-3 flags every `pthread_mutex_lock()`
  and CPP-1 every standard mutex lock, even though QNX mutexes use priority
  inheritance and short critical sections are often fine. Treat warnings as
  places to review, not proven bugs.

## Adding a rule

Add an entry under `rules:` in `rules.yaml`. No code changes are needed for
rules that match by function name:

```yaml
- id: RT-8
  functions: [some_function]
  message: what goes wrong
  fix: what to do instead
  doc: https://www.qnx.com/developers/docs/8.0/...
```

The function must be declared in the QNX headers to match. For a C++
standard-library operation, list its qualified name under `cxx_functions`
(`std::mutex::lock`; a constructor is `std::lock_guard::lock_guard`), and
parameter-type words under `skip_overloads_with` for overloads that do not
block (`defer_lock_t`, `duration`). `rules.yaml` is the only list of API
names. `timer_timeout: true` adds a rule's functions to the
set `TimerTimeout()` can bound, and `timeout_flags` lists the
`_NTO_TIMEOUT_*` flags it must set for them.

## Testing

```sh
.venv/bin/pytest -q
```

The suite covers:

- **Rules and examples:** one test per rule, the expected warnings for every
  file in `examples/bad/`, and a check that every file in `examples/good/` and
  the fixed demo produce no warnings (`tests/test_rules.py`).
- **Analysis regressions** (`tests/test_analysis.py` and `tests/cases/`):
  `TimerTimeout()` in branches, before loops and across labels, its flags,
  valid timeout idioms,
  calls that use up the timeout, look-alike names, C++ methods named like C
  functions, every blocking API, `new`/`delete`/placement new, function
  pointers, virtual calls, functions defined elsewhere, recursion,
  non-critical threads, non-ASCII source, and C++ that uses the standard
  library.
- **C++ standard-library rules** (`tests/cases/cpp_*.cpp`): for each of
  CPP-1 to CPP-5, calls in the critical thread, through a helper and
  through a template instantiation, the same calls in a non-critical thread,
  a class of your own with the same method name, `try_lock()` and timed
  overloads, a `std::cout` chain reported once, several operations on one
  line, and the call path each warning shows. `tests/test_rules.py` checks
  `examples/cpp/`.
- **Several files as one program** (`tests/multifile/`): a thread started in
  one file and defined in another, helpers and recursion across files,
  static functions with the same name in two files, project headers found
  with `-I`, and C++ methods defined in another file. Each case file marks its expected result on the line
  (`// expect: QNX-1` or `// note`), and a line with no mark must produce
  nothing.
- **Command line:** exit codes, JSON output, `--qnx-target` and
  `$QNX_TARGET`, `-I`, `-D`, `--separate`, long call chains, identical output
  across runs, and the demo output quoted in this README
  (`tests/test_cli.py`).

The suite is skipped if the QNX headers are not installed. All test files were
written for RTGuard; it has not yet been measured on an outside QNX codebase.

### Building the examples with qcc

Every example is meant to be real QNX 8.0 code. This compiles each C example
with `qcc` for aarch64 and prints PASS or FAIL per file:

```sh
docker/build_examples.sh
```

`qcc` runs only on Linux x86_64, so on other hosts the script runs itself
inside the QNX SDP Docker container (default name `qnx-build`; set
`RTGUARD_CONTAINER` to use another). The repository must be in a directory
that is mounted into the container, such as your home directory. The script
exits 0 if every file compiles, 1 if any fails, and 2 if Docker, the
container or the SDP is missing. The regression inputs in `tests/` are
analysis inputs and are not part of this build. The script does not build
the C++ examples in `examples/cpp/` yet. These commands should build them
by hand inside the container, but they have not been run:

```sh
q++ -Vgcc_ntoaarch64le -std=gnu++17 -Wall -c -o /tmp/sensor_hub.o examples/cpp/sensor_hub.cpp
q++ -Vgcc_ntoaarch64le -std=gnu++17 -Wall -c -o /tmp/sensor_hub_fixed.o examples/cpp/sensor_hub_fixed.cpp
```

Use `-std=gnu++17`, not `-std=c++17`: strict ISO mode hides the POSIX parts
of QNX's headers (`CLOCK_MONOTONIC`, `timer_settime()`), which
`sensor_hub_fixed.cpp` uses. Parsing that file with libclang and the QNX
8.0 headers under `-std=c++17` gives 4 errors; under `-std=gnu++17` it gives none.

## Project layout

```
rtguard/
  __main__.py    command line (python -m rtguard)
  check.py       run every check on a set of files
  parse.py       libclang setup with QNX flags and the QNX path
  threads.py     find critical thread functions and ignored policies
  callgraph.py   resolve and follow calls; TimerTimeout() and loop analysis
  rules.py       load and match rules
  cxx.py         C++ standard-library names, overloads and streams
  report.py      print warnings and notes, or JSON
rules.yaml       the rules and the API names they match
examples/
  bad/           one or more problems per file
  good/          fixed versions; RTGuard reports nothing
  demo/          motor controller demo and its fixed version
  cpp/           C++ sensor hub using the standard library, and its fixed version
tests/           pytest suite
  cases/         regression inputs with expected results marked inline
  multifile/     a program split across files, checked together
docker/          qcc build for the examples
```

## License

MIT. See [LICENSE](LICENSE).
