import json
import sqlite3


def parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(
            line.split(": ", 1)
            for line in block.splitlines()
            if ": " in line and not line.startswith(":")
        )
        if "event" in fields:
            events.append((fields["event"], json.loads(fields["data"])))
    return events


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_overview_counts_support_only_by_default(client):
    data = client.get("/api/stats/overview").json()
    assert data["total"] == 3
    assert data["new_today"] == 1
    assert data["new_7d"] == 2  # 게시일 없는 기준선 공고(3번)는 기간 집계에서 빠진다
    assert data["open_now"] == 1
    assert data["support_ratio"] == 0.75
    assert (data["sources_enabled"], data["sources_total"], data["sources_ok"]) == (2, 3, 1)
    assert data["last_run"]["success_rate"] == 0.5
    assert data["last_run"]["duration_sec"] == 300

    assert client.get("/api/stats/overview?kind=all").json()["total"] == 4


def test_timeline_fills_missing_days(client):
    points = client.get("/api/stats/timeline?days=7").json()
    assert len(points) == 7
    assert points[-1] == {"date": "2026-11-25", "count": 1}
    assert sum(p["count"] for p in points) == 2


def test_breakdown(client):
    assert client.get("/api/stats/breakdown?by=region&kind=all").json() == [
        {"key": "경기", "count": 3},
        {"key": "서울", "count": 1},
    ]


def test_announcements_filters_sort_and_pagination(client):
    page = client.get("/api/announcements?size=2").json()
    assert page["total"] == 3 and len(page["items"]) == 2
    assert [i["id"] for i in page["items"]] == [1, 2]  # 최신 게시일순, 날짜 없는 공고는 뒤로
    assert page["items"][0]["is_new"] is True
    assert page["items"][0]["org_name"] == "경기테크노파크"

    assert client.get("/api/announcements?page=2&size=2").json()["items"][0]["id"] == 3
    assert client.get("/api/announcements?kind=general").json()["total"] == 1
    assert client.get("/api/announcements?kind=all&region=서울").json()["items"][0]["id"] == 4
    assert [i["id"] for i in client.get("/api/announcements?status=open").json()["items"]] == [1]
    assert [i["id"] for i in client.get("/api/announcements?status=closed").json()["items"]] == [2]
    deadline = client.get("/api/announcements?sort=deadline").json()["items"]
    assert [i["id"] for i in deadline] == [2, 1, 3]


def test_announcement_search_uses_fts_and_like(client):
    def ids(q: str) -> list[int]:
        return [
            i["id"]
            for i in client.get("/api/announcements", params={"q": q, "kind": "all"}).json()[
                "items"
            ]
        ]

    assert ids("바우처") == [1]  # trigram FTS
    assert ids("공고") == [2, 4, 3]  # 2글자 → LIKE
    assert ids("스마트공장 공고") == [2]
    assert ids('"따옴표') == []


def test_closing_soon(client):
    items = client.get("/api/announcements/closing-soon?days=7").json()
    assert [i["id"] for i in items] == [1]


def test_sources_health_and_summary(client):
    data = client.get("/api/sources").json()
    by_id = {s["id"]: s for s in data["items"]}
    assert by_id[1]["health"] == "ok" and by_id[1]["history"] == ["ok"]
    assert by_id[1]["announcement_count"] == 3
    assert by_id[2]["health"] == "error" and by_id[2]["last_error_type"] == "timeout"
    assert by_id[3]["health"] == "disabled"
    assert data["summary"] == {"ok": 1, "empty": 0, "error": 1, "unknown": 0, "disabled": 1}

    errors = client.get("/api/sources?health=error").json()["items"]
    assert [s["id"] for s in errors] == [2]
    assert [s["id"] for s in client.get("/api/sources?q=테크노").json()["items"]] == [1]


def test_source_detail_and_toggle(client):
    detail = client.get("/api/sources/1").json()
    assert len(detail["recent_results"]) == 1
    assert [a["id"] for a in detail["recent_announcements"]] == [3, 2, 1]
    assert client.get("/api/sources/999").status_code == 404

    patched = client.patch("/api/sources/2", json={"enabled": False}).json()
    assert patched["enabled"] is False and patched["health"] == "disabled"


def test_runs_list_detail_results(client):
    assert [r["id"] for r in client.get("/api/runs").json()] == [1]
    detail = client.get("/api/runs/1").json()
    assert detail["error_types"] == [{"key": "timeout", "count": 1}]
    results = client.get("/api/runs/1/results?status=error").json()
    assert [r["source_id"] for r in results] == [2]
    assert client.get("/api/runs/42").status_code == 404


def test_create_run_enqueues_and_rejects_duplicates(client, db_path):
    created = client.post("/api/runs", json={"region": "경기", "max_pages": 1})
    assert created.status_code == 202
    body = created.json()
    assert body["status"] == "queued" and body["params"] == {"region": "경기", "max_pages": 1}
    assert client.post("/api/runs", json={}).status_code == 409
    assert client.post("/api/runs", json={"max_pages": 99}).status_code == 422

    with sqlite3.connect(db_path) as conn:
        assert conn.execute(
            "SELECT status FROM crawl_run WHERE id = ?", (body["id"],)
        ).fetchone() == ("queued",)


def test_run_events_stream_finishes_with_done(client):
    with client.stream("GET", "/api/runs/1/events") as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        body = "".join(response.iter_text())
    events = parse_sse(body)
    names = [name for name, _ in events]
    assert names.count("result") == 2
    assert names[-2:] == ["progress", "done"]
    assert events[-1][1]["status"] == "completed"


def test_run_events_resume_from_last_event_id(client):
    with client.stream("GET", "/api/runs/1/events") as response:
        first = parse_sse("".join(response.iter_text()))
    result_ids = [data["id"] for name, data in first if name == "result"]
    assert len(result_ids) == 2

    # 첫 결과까지 받았다고 알리면 그 뒤 결과만 다시 받는다
    with client.stream(
        "GET", "/api/runs/1/events", headers={"Last-Event-ID": f"r{result_ids[0]}"}
    ) as response:
        resumed = parse_sse("".join(response.iter_text()))
    assert [data["id"] for name, data in resumed if name == "result"] == result_ids[1:]
    assert resumed[-1][0] == "done"


def test_run_events_drain_all_results_beyond_batch(client, db_path):
    import sqlite3

    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            "INSERT INTO crawl_result (run_id, source_id, status, pages_fetched, items_found, "
            "items_new, duration_ms, started_at, finished_at) "
            "VALUES (1, 1, 'ok', 1, 1, 0, 10, '2026-11-25 03:00:00', '2026-11-25 03:00:00')",
            [()] * 450,
        )
    with client.stream("GET", "/api/runs/1/events") as response:
        events = parse_sse("".join(response.iter_text()))
    assert sum(1 for name, _ in events if name == "result") == 452
    assert events[-1][0] == "done"
