import os
import time

import pytest
from fastapi.testclient import TestClient

from app import main, space


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """Three saved answers of 1,000 bytes, a, b and c, from the oldest to the newest. The user's trades are nearby."""
    where = tmp_path / "edgar" / "_tcache"
    monkeypatch.setattr(space, "FOLDER", where)
    (where / "www.sec.gov").mkdir(parents=True)
    (tmp_path / "portfolio.db").write_text("trades")
    (tmp_path / "edgar" / "other.txt").write_text("not a saved answer")
    for age, name in ((300, "a.htm-1"), (200, "b.json-2"), (100, "c.htm-3")):
        for ending, size in (("", 900), (".meta", 100), (".lock", 0)):
            path = where / "www.sec.gov" / (name + ending)
            path.write_bytes(b"x" * size)
            os.utime(path, (time.time() - age * 60,) * 2)
    return where / "www.sec.gov"


def names(folder):
    return sorted(p.name for p in folder.iterdir())


def test_the_oldest_go_first_with_their_notes(folder):
    assert space.used() == 3000
    assert space.trim(3000) == 0
    assert space.trim(2500) == 1000
    assert names(folder) == ["b.json-2", "b.json-2.lock", "b.json-2.meta", "c.htm-3", "c.htm-3.lock", "c.htm-3.meta"]


def test_an_old_file_that_was_confirmed_lately_counts_as_new(folder):
    os.utime(folder / "a.htm-1.meta", (time.time() - 120,) * 2)
    space.trim(1000)
    assert names(folder) == ["a.htm-1", "a.htm-1.lock", "a.htm-1.meta"]


def test_clearing_leaves_what_is_in_use_and_everything_else(folder, tmp_path):
    os.utime(folder / "c.htm-3")
    client = TestClient(main.app)
    assert client.get("/api/space").json() == {"used": 3000, "limit": space.LIMIT}
    assert client.delete("/api/space").json() == {"freed": 2000}
    assert names(folder) == ["c.htm-3", "c.htm-3.lock", "c.htm-3.meta"]
    assert (tmp_path / "portfolio.db").read_text() == "trades" and (tmp_path / "edgar" / "other.txt").exists()
    assert client.delete("/api/space", headers={"sec-fetch-site": "cross-site"}).status_code == 403


def test_a_file_that_cannot_be_deleted_stays(folder, monkeypatch):
    real = space.Path.unlink

    def unlink(path, **how):
        if path.name == "a.htm-1":
            raise PermissionError
        real(path, **how)

    monkeypatch.setattr(space.Path, "unlink", unlink)
    assert space.trim(0) == 2000
    assert names(folder) == ["a.htm-1", "a.htm-1.lock", "a.htm-1.meta"]


def test_no_folder_yet(tmp_path, monkeypatch):
    monkeypatch.setattr(space, "FOLDER", tmp_path / "none")
    assert space.used() == space.trim(0) == 0
