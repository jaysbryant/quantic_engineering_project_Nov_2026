from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["mcp_server"] == "geddes-hr-tools" and body["mcp_tool_count"] == 8


def test_chat_contract():
    r = client.post("/chat", json={"message": "Can I take three days of PTO next week?", "employee_id": "GC-1042"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] and body["citations"] and body["trace"] and body["tools_used"]
    assert body["trace"][0]["type"] == "discovery"
    assert {s["type"] for s in body["trace"]} <= {"discovery", "tool_call", "tool_result", "decision"}


def test_missing_employee_id_asks():
    r = client.post("/chat", json={"message": "Can I take three days of PTO next week?"})
    body = r.json()
    assert body["tools_used"] == []
    assert body["trace"][-1]["detail"]["action"] == "clarify"


def test_bad_employee_id_rejected():
    assert client.post("/chat", json={"message": "hi", "employee_id": "1042"}).status_code == 422


def test_write_needs_confirmation():
    sid = "s1"
    first = client.post("/chat", json={"message": "Can I work remotely from another state for six weeks?",
                                       "employee_id": "GC-1042", "session_id": sid}).json()
    assert "create_mock_hr_ticket" not in first["tools_used"]
    assert first["trace"][-1]["detail"]["action"] == "blocked_unconfirmed_write"
    second = client.post("/chat", json={"message": "confirm", "employee_id": "GC-1042", "session_id": sid}).json()
    assert second["tools_used"] == ["create_mock_hr_ticket"]


def test_home_page():
    r = client.get("/")
    assert r.status_code == 200 and "Ask Glenn" in r.text
