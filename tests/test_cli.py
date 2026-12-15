"""Run `python -m rtguard` as a user would and check output and exit codes."""
import json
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


# --- notes, JSON, configuration, determinism ------------------------------

def test_not_followed_note_does_not_change_exit_code():
    result = run("tests/cases/unfollowed.c")
    assert result.returncode == 0
    assert "note: [not followed] call through 'hook'" in result.stdout
    assert "warning:" not in result.stdout


def test_json_output():
    result = run("--format", "json", "examples/bad/helpers.c")
    assert result.returncode == 1
    entries = json.loads(result.stdout)
    assert [(e["rule"], e["line"]) for e in entries] == [("RT-2", 5), ("RT-4", 10)]
    assert entries[0]["call_chain"] == ["control_loop", "wait_a_bit", "log_status"]
    assert entries[0]["doc"].startswith("https://www.qnx.com/")


def test_json_output_includes_notes():
    entries = json.loads(run("--format", "json", "tests/cases/unfollowed.c").stdout)
    assert {e["severity"] for e in entries} == {"note"}


def test_qnx_target_option_and_env(tmp_path):
    result = run("--qnx-target", str(tmp_path), "examples/bad/msgsend.c")
    assert result.returncode == 2
    assert "QNX headers not found" in result.stderr

    env = {**os.environ, "PYTHONPATH": str(ROOT), "QNX_TARGET": str(tmp_path)}
    result = subprocess.run([sys.executable, "-m", "rtguard", "examples/bad/msgsend.c"],
                            cwd=ROOT, env=env, capture_output=True, text=True)
    assert result.returncode == 2


def test_long_call_chain_is_shortened(tmp_path):
    src = tmp_path / "deep.c"
    body = ["#include <stdio.h>"]
    body += [f"void f{i}(void);" for i in range(50)]
    body += [f"void f{i}(void) {{ f{i + 1}(); }}" for i in range(49)]
    body += ['void f49(void) { printf("deep\\n"); }',
             "// rtguard: critical", "void *control(void *a) { f0(); return 0; }"]
    src.write_text("\n".join(body) + "\n")
    result = run(str(src))
    note = next(l for l in result.stdout.splitlines() if "called from" in l)
    assert note == "  note: called from control -> f0 -> f1 -> ... 45 more ... -> f47 -> f48 -> f49"


def test_output_is_deterministic():
    files = ["examples/demo/motor_controller.c", "tests/cases/unfollowed.c",
             "tests/cases/timeout_consumed.c"]
    assert run(*files).stdout == run(*files).stdout


def test_readme_demo_output_is_current():
    # The README quotes the demo's output for judges; it must match exactly.
    readme = (ROOT / "README.md").read_text()
    start = readme.index("Expected output (exit code 1")
    quoted = readme[readme.index("```\n", start) + 4:]
    quoted = quoted[:quoted.index("```")]
    result = run("examples/demo/motor_controller.c")
    assert result.returncode == 1
    assert result.stdout == quoted


def test_json_matches_text_output():
    text = run("examples/demo/motor_controller.c").stdout
    entries = json.loads(run("--format", "json", "examples/demo/motor_controller.c").stdout)
    warnings = [l for l in text.splitlines() if ": warning: " in l]
    assert [f"{e['file']}:{e['line']}:{e['column']}: warning: [{e['rule']}] {e['message']}"
            for e in entries] == warnings


MULTIFILE = ["tests/multifile/main.c", "tests/multifile/control.c", "tests/multifile/log.c"]


def test_files_are_checked_as_one_program():
    result = run("-I", "tests/multifile/include", *MULTIFILE)
    assert result.returncode == 1
    warnings = [l for l in result.stdout.splitlines() if ": warning: " in l]
    assert [l.split(": warning: ")[0] for l in warnings] == [
        "tests/multifile/log.c:14:5", "tests/multifile/log.c:18:17"]
    assert "note: [not followed]" not in result.stdout


def test_separate_checks_each_file_alone():
    result = run("--separate", "-Itests/multifile/include", *MULTIFILE)
    assert result.returncode == 0
    assert ": warning: " not in result.stdout
    assert "thread function 'control_loop' has no definition" in result.stdout


def test_missing_include_dir_exit_2():
    result = run(*MULTIFILE)
    assert result.returncode == 2
    assert "'project.h' file not found" in result.stderr


def test_define_option(tmp_path):
    src = tmp_path / "flag.c"
    src.write_text("#include <stdlib.h>\n// rtguard: critical\n"
                   "void *t(void *a) {\n#ifdef USE_HEAP\n  free(a);\n#endif\n  return 0; }\n")
    assert run(str(src)).returncode == 0
    result = run("-D", "USE_HEAP", str(src))
    assert result.returncode == 1 and "[RT-1] free" in result.stdout


def test_json_matches_text_output_for_cpp():
    path = "examples/cpp/sensor_hub.cpp"
    text = run(path).stdout
    entries = json.loads(run("--format", "json", path).stdout)
    warnings = [l for l in text.splitlines() if ": warning: " in l]
    assert [f"{e['file']}:{e['line']}:{e['column']}: warning: [{e['rule']}] {e['message']}"
            for e in entries] == warnings
    assert [e["call"] for e in entries] == [
        "std::unique_lock", "std::condition_variable::wait", "std::cout <<",
        "std::this_thread::sleep_for", "std::thread::join"]
