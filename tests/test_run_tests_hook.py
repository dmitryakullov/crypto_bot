"""Tests for the Stop hook .claude/hooks/run_tests.py: pytest runs only if the watched
files changed since the last green run."""

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

HOOK_PATH = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "run_tests.py"
spec = importlib.util.spec_from_file_location("run_tests_hook", HOOK_PATH)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "bot").mkdir()
    (tmp_path / "bot" / "a.py").write_text("x = 1\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "notes.md").write_text("notes\n")
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".gitignore").write_text(".claude/.last_green_tests\n")  # as in the real repo
    git(tmp_path, "add", ".")
    return tmp_path


class FakePytest:
    def __init__(self, returncode=0, output=""):
        self.calls = 0
        self.returncode = returncode
        self.output = output

    def __call__(self, root):
        self.calls += 1
        return subprocess.CompletedProcess([], self.returncode, self.output, "")


@needs_git
def test_fingerprint_changes_with_code_not_with_docs(repo):
    base = hook.fingerprint(repo)
    assert base is not None
    (repo / "docs" / "notes.md").write_text("other notes\n")
    assert hook.fingerprint(repo) == base
    (repo / "bot" / "a.py").write_text("x = 2\n")
    assert hook.fingerprint(repo) != base


@needs_git
@pytest.mark.parametrize("name", ["evals/run_evals.py", ".claude/settings.json", "CLAUDE.md",
                                  "requirements-research.txt"])
def test_fingerprint_sees_files_the_tests_read(repo, name):
    base = hook.fingerprint(repo)
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text("changed\n")
    assert hook.fingerprint(repo) != base


@needs_git
def test_fingerprint_ignores_its_own_state_file(repo):
    base = hook.fingerprint(repo)
    hook.write_state(repo, "abc")
    assert hook.fingerprint(repo) == base


@needs_git
def test_fingerprint_sees_new_untracked_test_and_deleted_file(repo):
    base = hook.fingerprint(repo)
    (repo / "tests").mkdir()
    (repo / "tests" / "test_new.py").write_text("def test_x(): pass\n")
    with_test = hook.fingerprint(repo)
    assert with_test != base
    (repo / "bot" / "a.py").unlink()
    assert hook.fingerprint(repo) not in (base, with_test)


def test_fingerprint_is_none_outside_git(tmp_path):
    assert hook.fingerprint(tmp_path) is None


@needs_git
def test_green_run_is_remembered_and_skipped_next_time(repo, monkeypatch):
    fake = FakePytest(returncode=0)
    monkeypatch.setattr(hook, "run_pytest", fake)
    assert hook.decide({}, repo) is None
    assert hook.decide({}, repo) is None
    assert fake.calls == 1
    (repo / "bot" / "a.py").write_text("x = 3\n")
    assert hook.decide({}, repo) is None
    assert fake.calls == 2


@needs_git
def test_failing_run_blocks_and_is_not_remembered(repo, monkeypatch):
    fake = FakePytest(returncode=1, output="1 failed")
    monkeypatch.setattr(hook, "run_pytest", fake)
    first = hook.decide({}, repo)
    assert first["decision"] == "block" and "1 failed" in first["reason"]
    second = hook.decide({"stop_hook_active": True}, repo)
    assert "decision" not in second and "still failing" in second["systemMessage"]
    assert fake.calls == 2
    assert hook.read_state(repo) is None


def test_without_git_runs_every_time(tmp_path, monkeypatch):
    fake = FakePytest(returncode=0)
    monkeypatch.setattr(hook, "run_pytest", fake)
    hook.decide({}, tmp_path)
    hook.decide({}, tmp_path)
    assert fake.calls == 2


def test_missing_pytest_warns_without_blocking(tmp_path, monkeypatch):
    monkeypatch.setattr(hook.importlib.util, "find_spec", lambda name: None)
    out = hook.decide({}, tmp_path)
    assert "decision" not in out and "pytest is not installed" in out["systemMessage"]
