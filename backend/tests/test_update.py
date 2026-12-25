import hashlib
import io
import json
import os
import sys
import time
import zipfile
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import versions
from app import backup, update
from app.config import ROOT
from app.main import app

client = TestClient(app)
WHOLE = {
    "backend/pyproject.toml": '[project]\nname = "x"\nversion = "2.1.0"\n',
    "backend/launch.py": "",
    "frontend/dist/index.html": "<div id=",
}


def packed(files: dict[str, str], inside: str = f"{update.INSIDE}/") -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in files.items():
            z.writestr(inside + name, text)
    return out.getvalue()


def make(root, version):
    for name, text in WHOLE.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text.replace("2.1.0", version))
    versions.python(root).parent.mkdir(parents=True)
    versions.python(root).touch()


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A downloaded copy of version 2.0.0, started by its Start MMI file."""
    root = tmp_path / "mmi"
    make(root, "2.0.0")
    monkeypatch.setattr(versions, "HOME", root)
    monkeypatch.setattr(versions, "FOLDER", root / "versions")
    monkeypatch.setattr(versions, "CURRENT", root / "versions" / "current.json")
    monkeypatch.setattr(update, "ROOT", root)
    monkeypatch.setattr(update, "restart", lambda: None)
    monkeypatch.setattr(update, "_now", {"step": None, "problem": None})
    monkeypatch.setattr(update, "_uv", lambda: "uv")
    monkeypatch.setattr(backup, "version", lambda: "2.0.0")
    return root


@pytest.fixture
def github(home, monkeypatch):
    """What GitHub says and sends. The packages and the trial are taken to work."""
    state = SimpleNamespace(file=packed(WHOLE), version="2.1.0", digest=None, ran=[], problem=None)

    def get(url, **options):
        assert options["headers"] == {"User-Agent": "MMI"}
        if url == update.LATEST:
            digest = state.digest or f"sha256:{hashlib.sha256(state.file).hexdigest()}"
            asset = {"name": "MMI.zip", "browser_download_url": "https://github.com/MMI.zip", "digest": digest}
            answer = {"tag_name": f"v{state.version}", "assets": [asset]}
            return SimpleNamespace(raise_for_status=lambda: None, json=lambda: answer)
        out = io.BytesIO(state.file)
        out.raise_for_status = lambda: None
        out.iter_content = lambda size: iter(lambda: out.read(size), b"")
        return out

    def run(command, root, env, seconds, problem):
        state.ran.append((command, env))
        versions.python(root).parent.mkdir(parents=True, exist_ok=True)
        versions.python(root).touch()
        if state.problem and state.problem in command:
            raise update.CannotUpdate(problem)

    monkeypatch.setattr(update.requests, "get", get)
    monkeypatch.setattr(update, "_run", run)
    return state


def go() -> dict:
    assert update._lock.acquire(blocking=False)
    update._now.update(step=None, problem=None)  # as `start` does
    update._work()
    return client.get("/api/update").json()


def test_a_good_version_is_switched_to(home, github, monkeypatch):
    done = []
    monkeypatch.setattr(update, "restart", lambda: done.append(versions.state()))
    monkeypatch.setattr(update, "port", 8003)
    out = go()
    assert out["problem"] is None and out["step"] == "restart"
    assert done == [{"version": "2.1.0", "before": None, "port": 8003, "failed": None}]
    assert versions.current() == home / "versions" / "2.1.0"
    assert versions.of(home) == "2.0.0"  # the first copy is as it was


@pytest.mark.parametrize("bad", ["2.0.0", "1.9.9", "2.1", "2.1.0-beta", "../../x"])
def test_only_a_newer_version_is_taken(home, github, bad):
    github.version = bad
    assert go()["problem"] and versions.current() == home and not versions.FOLDER.exists()


@pytest.mark.parametrize("digest", ["sha256:" + "0" * 64, "md5:" + "0" * 64, "sha256:12", "none"])
def test_a_file_without_the_right_fingerprint_is_refused(home, github, digest):
    github.digest = digest
    assert go()["problem"] and not versions.FOLDER.exists() and github.ran == []


@pytest.mark.parametrize("name", ["../../evil.py", "backend/../../../evil.py", "backend\\..\\evil.py", "C:evil.py"])
def test_a_file_that_would_land_elsewhere_is_refused(home, github, name):
    github.file = packed({**WHOLE, name: "x"})
    assert "whole copy" in go()["problem"]
    assert not versions.FOLDER.exists() and not list(home.parent.rglob("*evil*"))


def test_links_other_folders_and_parts_are_refused(home, github):
    link = zipfile.ZipInfo(f"{update.INSIDE}/link")
    link.external_attr = 0o120777 << 16
    out = io.BytesIO(packed(WHOLE))
    with zipfile.ZipFile(out, "a") as z:
        z.writestr(link, "/etc")
    without = {k: v for k, v in WHOLE.items() if "index" not in k}
    wrong = packed({**WHOLE, "backend/pyproject.toml": '[project]\nversion = "2.2.0"\n'})
    for file in (out.getvalue(), packed(WHOLE, "/"), packed(WHOLE, "Other/"), packed(without), wrong, b"not a zip"):
        github.file = file
        assert "whole copy" in go()["problem"] and versions.current() == home


def test_a_file_that_is_too_large_is_refused(home, github, monkeypatch):
    monkeypatch.setattr(update, "BIGGEST", 100)
    assert "larger" in go()["problem"]


@pytest.mark.parametrize("step", ["sync", "--check"])
def test_a_version_that_fails_on_the_way_leaves_nothing(home, github, step):
    github.problem = step
    assert go()["problem"] and versions.current() == home and not (home / "versions" / "2.1.0").exists()
    github.problem = None
    assert go()["problem"] is None  # and it can be tried again


def test_no_backup_means_no_update(home, github, monkeypatch):
    def full(*_):
        raise backup.BackupFailed("Is the disk full?")

    monkeypatch.setattr(backup, "make", full)
    assert go()["problem"] == "Is the disk full?" and github.ran == [] and not versions.FOLDER.exists()


def test_the_trial_gets_a_copy_of_the_data_and_no_keys(home, github, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "secret")
    monkeypatch.setenv("SMTP_PASSWORD", "secret")
    monkeypatch.setenv("SEC_IDENTITY", "secret")
    monkeypatch.setenv("VIRTUAL_ENV", "/of/this/version")
    go()
    for _, env in github.ran:
        assert "secret" not in env.values() and "VIRTUAL_ENV" not in env
    env = github.ran[-1][1]
    assert env["MMI_DATA"] == env["MMI_HOME"] and str(home) not in env["MMI_DATA"]


def test_what_an_update_runs_does_not_share_the_input_of_mmi(home):
    """On Windows, a program that shares it hangs, because launch.py is reading it."""
    ours, starter = os.pipe()  # stays open and says nothing, as from launch.py
    before = os.dup(0)
    os.dup2(ours, 0)
    try:
        command = [sys.executable, "-c", "import sys; sys.stdin.read()"]
        update._run(command, home, dict(os.environ), 10, "It waited for an input.")
    finally:
        os.dup2(before, 0)
        for end in (ours, starter, before):
            os.close(end)


def test_a_copy_that_cannot_update_says_why(home, monkeypatch):
    assert update.why_not() is None
    monkeypatch.setattr(update, "restart", None)
    assert "Start MMI" in client.post("/api/update").json()["detail"]
    (home / ".git").mkdir()
    answer = client.post("/api/update")
    assert answer.status_code == 409 and "git pull" in answer.json()["detail"]
    assert versions.current() == home


def test_another_website_cannot_start_an_update(home):
    assert client.post("/api/update", headers={"sec-fetch-site": "cross-site"}).status_code == 403


# --- Which version runs -----------------------------------------------------------------------------


def test_the_newest_whole_version_runs(home):
    make(home / "versions" / "2.1.0", "2.1.0")
    assert versions.current() == home  # nobody chose it yet
    versions.save(version="2.1.0")
    assert versions.current() == home / "versions" / "2.1.0"
    for strange in ("../2.1.0", "2.1.0/", 5, None, "2.3.0", ["2.1.0"]):
        versions.CURRENT.write_text(json.dumps({"version": strange}))
        assert versions.current() == home
    for text in ("", "[]", "{", "null"):
        versions.CURRENT.write_text(text)
        assert versions.current() == home and versions.state()["version"] is None


def test_a_newer_download_put_over_the_old_one_comes_first(home):
    make(home / "versions" / "2.1.0", "2.1.0")
    versions.save(version="2.1.0")
    (home / "backend" / "pyproject.toml").write_text(WHOLE["backend/pyproject.toml"].replace("2.1.0", "2.5.0"))
    assert versions.current() == home


def test_going_back_ends_at_the_first_version(home):
    for v in ("2.1.0", "2.2.0"):
        make(home / "versions" / v, v)
    versions.save(version="2.2.0", before="2.1.0")
    versions.go_back(versions.current())
    assert versions.current().name == "2.1.0" and versions.state()["failed"] == "2.2.0"
    versions.go_back(versions.current())
    assert versions.current() == home and versions.state()["failed"] == "2.1.0"


def test_only_old_updates_are_deleted(home):
    for v in ("2.1.0", "2.2.0", "2.3.0"):
        make(home / "versions" / v, v)
    (home / "versions" / "mine").mkdir()
    versions.save(version="2.3.0", before="2.2.0")
    versions.tidy(versions.current())
    assert {p.name for p in versions.FOLDER.iterdir()} == {"2.2.0", "2.3.0", "mine", "current.json"}
    assert versions.of(home) == "2.0.0"


def test_the_clean_up_after_a_start_never_deletes_an_update_being_made(home, github, monkeypatch):
    """Pressing Update right after a start once lost the new version while it was tried. GitHub's Linux found it."""
    make(versions.FOLDER / "2.0.5", "2.0.5")  # an old try
    monkeypatch.setattr(update, "_trial", lambda root: update.tidy())
    update._lock.acquire()
    update._work()
    assert update.view()["problem"] is None and versions.state()["version"] == "2.1.0"
    assert (versions.FOLDER / "2.0.5").exists()  # left for the next start
    versions.save(version=None)
    update.tidy()
    assert not any(versions.FOLDER.glob("2.*"))


def test_an_update_waits_until_the_clean_up_is_over(home, github):
    with update._folders:
        update.start()
        time.sleep(0.2)
        assert not github.ran and not (versions.FOLDER / "2.1.0").exists()
    for _ in range(100):
        if versions.state()["version"]:
            break
        time.sleep(0.05)
    assert versions.state()["version"] == "2.1.0"


def test_what_the_starter_needs_is_in_the_download():
    assert "backend/versions.py" in (ROOT / ".github" / "make-download.sh").read_text()
    # It runs before anything is set up, so it may use nothing but Python's own library.
    assert "from app" not in (ROOT / "backend" / "versions.py").read_text()
