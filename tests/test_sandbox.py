import pytest

from reviewbench.sandbox import run_program, run_tests

TEST = """
def check(candidate):
    assert candidate(2, 3) == 5
    assert candidate(-1, 1) == 0
"""


def test_passing_code():
    r = run_tests("def add(a, b):\n    return a + b\n", TEST, "add")
    assert r.passed and not r.timed_out and r.returncode == 0


def test_failing_code():
    r = run_tests("def add(a, b):\n    return a - b\n", TEST, "add")
    assert not r.passed and not r.timed_out
    assert "AssertionError" in r.stderr


def test_syntax_error_fails():
    r = run_tests("def add(a, b)\n    return a + b\n", TEST, "add")
    assert not r.passed and "SyntaxError" in r.stderr


def test_infinite_loop_times_out():
    r = run_program("while True:\n    pass\n", timeout_s=1)
    assert r.timed_out and not r.passed and r.returncode is None


def test_plain_script_tests_run_without_check_call():
    # MBPP+ style: the test script calls the function by name; no check() is appended.
    script = "assert add(2, 3) == 5\n"
    assert run_tests("def add(a, b):\n    return a + b\n", script, "add").passed
    assert not run_tests("def add(a, b):\n    return a - b\n", script, "add").passed


MBPP_TEST = (
    "def assertion(out, exp, atol):\n    assert out == exp\n\n"
    "inputs = [[1, 2], [0, 0], [-1, 5]]\nresults = [3, 0, 4]\n"
    "for i, (inp, exp) in enumerate(zip(inputs, results)):\n    assertion(add(*inp), exp, 0)\n"
)


def test_first_failure_reports_first_failing_input():
    from reviewbench.sandbox import first_failure

    assert first_failure("def add(a, b):\n    return a + b\n", MBPP_TEST) == "(no failing input)"
    out = first_failure("def add(a, b):\n    return abs(a) + b\n", MBPP_TEST)
    assert out == "input [-1, 5]\nexpected 4\ngot 6"
    assert "ZeroDivisionError" in first_failure("def add(a, b):\n    return (a + b) // (a + b) * (a + b)\n", MBPP_TEST)


def test_timeout_kills_child_processes_too():
    # A child that inherits the pipes used to keep subprocess.run waiting long after the timeout
    # (BigCodeBench/459 ran 3,289 s with a 60 s timeout).
    import time

    source = (
        "import subprocess, sys, time\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        "time.sleep(60)\n"
    )
    start = time.monotonic()
    result = run_program(source, timeout_s=2)
    assert result.timed_out and not result.passed
    assert time.monotonic() - start < 15


def _image_ready():
    import shutil
    import subprocess

    from reviewbench.sandbox import CONTAINER_IMAGE

    return bool(shutil.which("docker")) and subprocess.run(
        ["docker", "image", "inspect", CONTAINER_IMAGE], capture_output=True).returncode == 0


needs_container = pytest.mark.skipif(not _image_ready(), reason="Docker or the sandbox image is not available")


@needs_container
def test_container_gives_the_same_verdicts_as_the_subprocess():
    for code in ("def add(a, b):\n    return a + b\n", "def add(a, b):\n    return a - b\n", "def add(a, b)\n"):
        here, there = run_tests(code, TEST, "add"), run_tests(code, TEST, "add", container=True)
        assert (here.passed, here.timed_out) == (there.passed, there.timed_out)
    assert "SyntaxError" in there.stderr


@needs_container
def test_container_times_out():
    r = run_tests("while True:\n    pass\n", "", "f", timeout_s=1, container=True)
    assert r.timed_out and not r.passed and r.returncode is None


@needs_container
def test_container_has_no_network_and_cannot_write_outside_tmp():
    net = "import socket\nsocket.create_connection(('1.1.1.1', 53), timeout=3)\n"
    assert "unreachable" in run_tests(net, "", "f", container=True).stderr
    assert not run_tests("open('/home/x', 'w')\n", "", "f", container=True).passed
    assert run_tests("open('/tmp/x', 'w').write('ok')\n", "", "f", container=True).passed


def test_container_failure_is_an_error_not_a_failing_test(monkeypatch):
    # Docker not running must stop the build: counted as a failed test it would turn correct code into "bugs".
    import subprocess

    from reviewbench import sandbox

    monkeypatch.setattr(sandbox.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 125, "", "Cannot connect to the Docker daemon"))
    with pytest.raises(RuntimeError, match="Docker"):
        run_tests("x = 1\n", "", "f", container=True)


def test_non_ascii_output_does_not_fail_correct_code():
    assert run_program("print('\u2192')").passed
    r = run_program("import sys; sys.stderr.buffer.write(b'\\x81\\xff'); sys.exit(1)")
    assert not r.passed and r.returncode == 1


def test_docker_that_is_not_running_is_never_a_failed_test(monkeypatch):
    import subprocess

    from reviewbench import sandbox

    # docker 29 exits with 1 here, like a program whose tests fail
    monkeypatch.setattr(sandbox.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        a, 1, "", "failed to connect to the docker API at npipe:////./pipe/x; check if the daemon is running"))
    with pytest.raises(RuntimeError, match="Docker"):
        run_tests("x = 1\n", "", "f", container=True)


def test_a_killed_container_says_so_instead_of_looking_like_a_failed_test(monkeypatch):
    import subprocess

    from reviewbench import sandbox

    monkeypatch.setattr(sandbox.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 137, "", ""))
    r = run_tests("x = 1\n", "", "f", container=True)
    assert not r.passed and "memory" in r.stderr
