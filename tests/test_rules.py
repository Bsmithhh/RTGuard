"""One test per rule, plus the expected results for every example."""
from pathlib import Path

import pytest

from rtguard.check import check_file

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def found(name):
    """Return the set of (rule id, line) pairs RTGuard reports for an example."""
    return {(rule["id"], call.location.line)
            for call, rule, _chain in check_file(str(EXAMPLES / name))}


# --- one test per rule ---------------------------------------------------

def test_qnx1_msgsend_without_timeout():
    assert found("bad/msgsend.c") == {("QNX-1", 8)}


def test_qnx1_skipped_when_protected_by_timertimeout():
    # Line 11 has TimerTimeout() right before MsgSend(); line 20 doesn't.
    assert ("QNX-1", 11) not in found("bad/timeout.c")
    assert ("QNX-1", 20) in found("bad/timeout.c")


def test_qnx2_msgreceive_without_timeout():
    assert found("bad/msgreceive.c") == {("QNX-2", 9)}


def test_qnx3_interruptwait_without_timeout():
    assert found("bad/interruptwait.c") == {("QNX-3", 7)}


def test_qnx6_call_between_timertimeout_and_blocking_call():
    assert ("QNX-6", 19) in found("bad/timeout.c")


def test_qnx7_setup_inside_loop():
    assert found("bad/setup_in_nested_loop.c") == {("QNX-7", 8), ("QNX-7", 9)}


def test_qnx8_policy_ignored_without_explicit_sched():
    assert ("QNX-8", 20) in found("bad/pthread_fifo.c")


def test_rt1_heap_allocation():
    assert found("bad/malloc.c") == {("RT-1", 7), ("RT-1", 12)}


def test_rt2_stdio():
    assert ("RT-2", 6) in found("bad/pthread_fifo.c")


def test_rt3_mutex_lock():
    assert found("bad/mutex.c") == {("RT-3", 9)}


def test_rt4_sleep():
    assert ("RT-4", 7) in found("bad/pthread_mixed.c")


def test_rt5_cond_wait():
    assert found("bad/condwait.c") == {("RT-5", 13)}


# --- expected results from the handoff ------------------------------------

HANDOFF = {
    "bad/timeout.c": {("QNX-6", 19), ("RT-2", 19), ("QNX-1", 20)},
    "bad/pthread_fifo.c": {("QNX-8", 20), ("RT-2", 6)},
    "bad/pthread_mixed.c": {("QNX-8", 15), ("RT-4", 7), ("RT-2", 8)},
    "bad/setup_in_loop.c": {("QNX-7", 7), ("QNX-1", 17)},
    "bad/setup_in_nested_loop.c": {("QNX-7", 8), ("QNX-7", 9)},
}


@pytest.mark.parametrize("name", sorted(HANDOFF))
def test_handoff_expected_results(name):
    assert found(name) == HANDOFF[name]


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("good/*.c")), ids=lambda p: p.name)
def test_good_examples_clean(path):
    assert check_file(str(path)) == []


# --- demo program -----------------------------------------------------------

def test_demo_finds_every_bug():
    # RT-2 at line 32 is inside log_status(), a helper called by control_loop.
    # The logger thread's printf/sleep (lines 38-39) is not flagged: not critical.
    assert found("demo/motor_controller.c") == {
        ("RT-2", 32), ("QNX-7", 50), ("RT-3", 55), ("QNX-6", 61),
        ("QNX-1", 62), ("RT-4", 68), ("QNX-8", 79),
    }


def test_demo_fixed_is_clean():
    assert check_file(str(EXAMPLES / "demo/motor_controller_fixed.c")) == []


# --- call chains --------------------------------------------------------------

def chains(name):
    """Return {(rule id, line): chain} for an example."""
    return {(rule["id"], call.location.line): chain
            for call, rule, chain in check_file(str(EXAMPLES / name))}


def test_chain_through_nested_helpers():
    assert chains("bad/helpers.c") == {
        ("RT-2", 5): ["control_loop", "wait_a_bit", "log_status"],
        ("RT-4", 10): ["control_loop", "wait_a_bit"],
    }


def test_chain_for_direct_call_is_just_the_critical_function():
    assert chains("bad/msgsend.c") == {("QNX-1", 8): ["client"]}


def test_demo_chain_explains_helper_warning():
    assert chains("demo/motor_controller.c")[("RT-2", 32)] == [
        "control_loop", "log_status"]


# --- functions declared before they are defined ---------------------------

def test_thread_function_declared_before_definition_is_critical():
    # control_loop is passed to pthread_create before it is defined.
    assert ("RT-2", 23) in found("bad/prototypes.c")


def test_helper_declared_before_definition_is_followed():
    # log_status is called from control_loop before it is defined.
    assert chains("bad/prototypes.c")[("RT-2", 29)] == [
        "control_loop", "log_status"]


# --- C++ example (CPP-1 to CPP-5) ------------------------------------------

def test_cpp_example_reports_each_standard_library_wait():
    assert found("cpp/sensor_hub.cpp") == {
        ("CPP-1", 29), ("CPP-4", 30), ("CPP-5", 56), ("CPP-2", 57), ("CPP-3", 60)}


def test_cpp_example_fixed_is_clean():
    from rtguard.check import RULES_PATH, analyze
    from rtguard.parse import parse
    from rtguard.rules import load
    tu = parse(str(EXAMPLES / "cpp/sensor_hub_fixed.cpp"))
    assert [d for d in tu.diagnostics if d.severity >= d.Error] == []
    result = analyze(tu, load(RULES_PATH))
    assert result.findings == [] and result.notes == []
