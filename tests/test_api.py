from fastapi.testclient import TestClient

from memory_os import db
from memory_os.main import app


def test_memory_api_crud_and_context(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "api.db")
    with TestClient(app) as client:
        created = client.post("/api/memories", json={
            "title": "Study plan", "content": "Learn German to B2 with spaced repetition",
            "memory_type": "goal", "importance": 5, "tags": ["German", "B2"]
        })
        assert created.status_code == 201
        memory_id = created.json()["id"]
        found = client.get("/api/memories", params={"q": "German B2"})
        assert found.status_code == 200 and found.json()[0]["id"] == memory_id
        context = client.post("/api/context", json={"query": "German study plan"})
        assert context.status_code == 200 and "Study plan" in context.json()["context"]
        updated = client.patch(f"/api/memories/{memory_id}", json={"pinned": True})
        assert updated.status_code == 200 and updated.json()["pinned"] is True
        deleted = client.delete(f"/api/memories/{memory_id}")
        assert deleted.status_code == 200 and deleted.json()["deleted"] is True
