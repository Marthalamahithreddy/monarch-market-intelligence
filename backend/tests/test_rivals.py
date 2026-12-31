"""Companies saved to be compared again."""

import pytest
from fastapi.testclient import TestClient

from app import rivals
from app.main import app

client = TestClient(app)
COLA = {"name": "Coke or Pepsi", "symbols": ["KO", "PEP"]}


def test_they_are_saved_in_their_order_and_removed():
    assert client.get("/api/rivals").json() == []
    assert client.post("/api/rivals", json={"name": " Shops ", "symbols": ["WMT", "cost"]}).status_code == 201
    found = client.post("/api/rivals", json=COLA).json()
    assert [(r["name"], r["symbols"]) for r in found] == [("Coke or Pepsi", ["KO", "PEP"]), ("Shops", ["WMT", "COST"])]
    assert client.delete(f"/api/rivals/{found[0]['id']}").status_code == 204
    assert client.delete(f"/api/rivals/{found[0]['id']}").status_code == 404
    assert [r["name"] for r in rivals.saved()] == ["Shops"]


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "  ", "symbols": ["KO", "PEP"]},
        {"name": "coke OR pepsi", "symbols": ["KO", "MSFT"]},
        {"name": "One", "symbols": ["KO", "ko"]},
        {"name": "One", "symbols": ["KO"]},
        {"name": "Six", "symbols": ["A", "B", "C", "D", "E", "F"]},
        {"name": "x" * 41, "symbols": ["KO", "PEP"]},
        {"name": "Bad", "symbols": ["KO", "../x"]},
    ],
)
def test_what_cannot_be_saved(bad):
    client.post("/api/rivals", json=COLA)
    assert client.post("/api/rivals", json=bad).status_code == 422 and len(rivals.saved()) == 1


def test_there_is_a_limit(monkeypatch):
    monkeypatch.setattr(rivals, "LIMIT", 1)
    client.post("/api/rivals", json=COLA)
    answer = client.post("/api/rivals", json={"name": "More", "symbols": ["A", "B"]})
    assert answer.status_code == 422 and "up to 1" in answer.json()["detail"]
