"""Run `python -m rtguard` as a user would and check output and exit codes."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(*args, cwd=ROOT):
    return subprocess.run([sys.executable, "-m", "rtguard", *args], cwd=cwd,
                          env={**os.environ, "PYTHONPATH": str(ROOT)}, capture_output=True, text=True)


def test_warnings_exit_1_sorted_by_line():
    result = run("examples/bad/timeout.c")
    assert result.returncode == 1
    lines = [l for l in result.stdout.splitlines() if ": warning: " in l]
    assert [l.split(":")[1] for l in lines] == ["19", "19", "20"]
    assert "  fix: " in result.stdout


def test_clean_exit_0():
    result = run("examples/good/timeout.c", "examples/good/pthread_fifo.c")
    assert result.returncode == 0
    assert result.stdout == ""


def test_missing_file_exit_2():
    result = run("does_not_exist.c")
    assert result.returncode == 2
    assert "does_not_exist.c" in result.stderr


def test_parse_error_exit_2(tmp_path):
    src = tmp_path / "broken.c"
    src.write_text("#include <no_such_header.h>\n")
    result = run(str(src))
    assert result.returncode == 2
    assert "no_such_header.h" in result.stderr


def test_no_arguments_exit_2():
    assert run().returncode == 2


def test_works_from_another_directory(tmp_path):
    result = run(str(ROOT / "examples/bad/msgsend.c"), cwd=tmp_path)
    assert result.returncode == 1
    assert "[QNX-1]" in result.stdout


def test_note_shows_call_chain_for_helpers():
    result = run("examples/bad/helpers.c")
    assert result.returncode == 1
    lines = result.stdout.splitlines()
    printf_warning = lines.index(next(line for line in lines if "[RT-2]" in line))
    assert lines[printf_warning + 1] == (
        "  note: called from control_loop -> wait_a_bit -> log_status")


def test_no_note_for_calls_in_the_critical_function_itself():
    result = run("examples/bad/msgsend.c")
    assert "note:" not in result.stdout
