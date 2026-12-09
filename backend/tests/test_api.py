def _mk(client, title="Meeting", content="hello world from voxflow", **kw):
    r = client.post("/api/transcriptions", json={"title": title, "content": content, "duration_seconds": 12.5, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["database"] == "ok" and body["model"] == "small"


def test_create(client):
    t = _mk(client, language="en")
    assert t["word_count"] == 4 and t["id"] and t["language"] == "en"


def test_create_validation(client):
    assert client.post("/api/transcriptions", json={"title": "  ", "content": "x"}).status_code == 422
    assert client.post("/api/transcriptions", json={"content": "x"}).status_code == 422


def test_history_pagination_search_sort(client):
    for i in range(5):
        _mk(client, title=f"Note {i}", content="alpha beta" if i % 2 else "gamma मैं हूँ")
    r = client.get("/api/transcriptions", params={"page_size": 2, "page": 1}).json()
    assert r["total"] == 5 and len(r["items"]) == 2 and r["items"][0]["title"] == "Note 4"
    old = client.get("/api/transcriptions", params={"sort": "oldest"}).json()
    assert old["items"][0]["title"] == "Note 0"
    s = client.get("/api/transcriptions/search", params={"q": "ALPHA"}).json()
    assert s["total"] == 2
    assert client.get("/api/transcriptions", params={"q": "हूँ"}).json()["total"] == 3
    assert client.get("/api/transcriptions", params={"q": "50%"}).json()["total"] == 0
    assert client.get("/api/transcriptions", params={"date_from": "2999-01-01"}).json()["total"] == 0


def test_get_update_delete(client):
    t = _mk(client)
    assert client.get(f"/api/transcriptions/{t['id']}").json()["title"] == "Meeting"
    r = client.put(f"/api/transcriptions/{t['id']}", json={"title": "Renamed", "content": "one two"})
    assert r.status_code == 200 and r.json()["title"] == "Renamed" and r.json()["word_count"] == 2
    assert client.delete(f"/api/transcriptions/{t['id']}").status_code == 204
    assert client.get(f"/api/transcriptions/{t['id']}").status_code == 404
    assert client.delete(f"/api/transcriptions/{t['id']}").status_code == 404
    assert client.get("/api/transcriptions/not-a-uuid").status_code == 422


def test_dashboard_stats(client):
    assert client.get("/api/dashboard/stats").json()["total_transcriptions"] == 0
    _mk(client, content="a b c")
    _mk(client, content="d e")
    s = client.get("/api/dashboard/stats").json()
    assert s["total_transcriptions"] == 2 and s["total_words"] == 5 and s["total_sessions"] == 2
    assert len(s["recent"]) == 2


def test_language_filter_and_breakdown(client):
    _mk(client, title="a", language="kn+en")
    _mk(client, title="b", language="hi")
    _mk(client, title="c", language="kn")
    assert client.get("/api/transcriptions", params={"language": "kn"}).json()["total"] == 2
    assert client.get("/api/transcriptions", params={"language": "en"}).json()["total"] == 1
    by = {x["language"]: x["count"] for x in client.get("/api/dashboard/stats").json()["by_language"]}
    assert by == {"kn": 2, "en": 1, "hi": 1}
    assert _mk(client, language="kn+en+hi+ta")["language"] == "kn+en+hi+ta"   # widened column
