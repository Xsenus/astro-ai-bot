"""Проверки кодов выхода, изоляции и повторов локального запуска pytest."""

import signal
from subprocess import CompletedProcess, TimeoutExpired
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import run_tests_chunked as runner


def test_cli_groups_and_retries_only_interrupted_chunks(monkeypatch, tmp_path):
    """Повторяет прерванный процесс, останавливается на реальном падении и сохраняет код."""
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    for name in (".coverage", "coverage.json"):
        (tmp_path / name).write_text("previous run", encoding="utf-8")
    monkeypatch.setenv("ALLOW_LIVE_PAYMENT_CALLS", "true")
    monkeypatch.setenv("PYTEST_HARD_EXIT", "1")
    paths = ["tests/a.py", "tests/b.py", "tests/c.py", "tests/d.py", "tests/e.py"]
    monkeypatch.setattr(runner, "discover_test_files", lambda: paths)
    run = Mock(side_effect=[-signal.SIGTERM, 0, 1])
    monkeypatch.setattr(runner, "run_one_chunk", run)
    args = ["--coverage", "--chunk-size", "2", "--retries", "1", "--mode", "files"]
    assert runner.main(args) == 1
    assert [call.args[0] for call in run.call_args_list] == [paths[:2], paths[:2], paths[2:4]]
    assert not list(tmp_path.iterdir())
    options = run.call_args.kwargs
    assert options["total"] == 3
    assert options["env"]["ALLOW_LIVE_PAYMENT_CALLS"] == "false"
    assert options["env"]["DATABASE_URL"].endswith(":memory:")
    assert "pytest_cov.plugin" in options["env"]["PYTEST_PLUGINS"]
    assert "scripts.pytest_hard_exit_plugin" in runner._pytest_command(paths, coverage=False)
    command = runner._pytest_command(paths, coverage=True)
    assert "--cov-append" in command
    assert "scripts.pytest_hard_exit_plugin" not in command


def test_collection_rejects_failure_and_empty_results(monkeypatch):
    """Не принимает пустой набор, ошибку импорта и строки статистики за пройденные тесты."""
    nodes = ["tests/test_x.py::test_1", "tests/test_x.py::test_2"]
    run = Mock(
        side_effect=[
            CompletedProcess([], 2, "collection failed"),
            CompletedProcess([], 0, "no tests collected"),
            CompletedProcess([], 0, "\n".join([*nodes, "2 tests collected"])),
        ]
    )
    launch = Mock(return_value=0)
    monkeypatch.setattr(runner.subprocess, "run", run)
    monkeypatch.setattr(runner, "run_one_chunk", launch)
    with pytest.raises(SystemExit) as exc:
        runner.collect_tests()
    assert exc.value.code == 2
    assert runner.run_chunks(chunk_size=0, mode="nodes") == 1
    launch.assert_not_called()
    assert runner.run_chunks(chunk_size=1, mode="nodes") == 0
    assert [call.args[0] for call in launch.call_args_list] == [[n] for n in nodes]


def run_once():
    """Запускает один тест с заменённым транспортом дочернего процесса."""
    return runner.run_one_chunk(
        ["tests/test_x.py"], index=1, total=1, timeout_seconds=5, coverage=False, env={}
    )


@pytest.mark.parametrize("platform", ["nt", "linux", "darwin"])
def test_timeouts_are_reported_across_platforms(monkeypatch, platform, capsys):
    """Учитывает разное назначение timeout.exe и GNU timeout и остановку группы на macOS."""
    timeout = TimeoutExpired("pytest", 5)
    fake_os = SimpleNamespace(name="nt" if platform == "nt" else "posix", environ={}, killpg=Mock())
    monkeypatch.setattr(runner, "os", fake_os)
    monkeypatch.setattr(
        runner,
        "sys",
        SimpleNamespace(platform=platform, executable="python", stderr=runner.sys.stderr),
    )
    monkeypatch.setattr(runner, "signal", SimpleNamespace(SIGTERM=15, SIGKILL=9))
    which = Mock(return_value="/bin/timeout")
    monkeypatch.setattr(runner.shutil, "which", which)
    run = Mock(return_value=CompletedProcess([], 124))
    popen = Mock()
    monkeypatch.setattr(runner.subprocess, "run", run)
    monkeypatch.setattr(runner.subprocess, "Popen", popen)
    if platform == "nt":
        run.side_effect = [CompletedProcess([], 3), timeout]
        assert run_once() == 3
    if platform == "darwin":
        proc = popen.return_value
        proc.pid = 123
        proc.wait.side_effect = [0, timeout, timeout, 0]
        assert run_once() == 0
    assert run_once() == 124
    assert "timed out after 5s" in capsys.readouterr().err
    if platform == "linux":
        assert run.call_args.args[0][:3] == ["/bin/timeout", "--kill-after=10", "5"]
    elif platform == "nt":
        which.assert_not_called()
        assert run.call_args.kwargs["timeout"] == 5
    else:
        run.assert_not_called()
        assert popen.call_args.kwargs["start_new_session"]
        assert [call.args for call in fake_os.killpg.call_args_list] == [(123, 15), (123, 9)]
