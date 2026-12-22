"""End-to-end API tests using FastAPI TestClient with an isolated temporary SQLite DB."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def test_full_diagnostic_session_lifecycle(tmp_path: Path) -> None:
    test_db = tmp_path / "test_diagnostic.db"
    app = create_app(db_path=test_db)

    with TestClient(app) as client:
        # 1. Health & catalog
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["questions_loaded"] == 120

        concepts = client.get("/api/concepts")
        assert concepts.status_code == 200
        assert len(concepts.json()["concepts"]) == 28

        questions = client.get("/api/questions", params={"subject": "Fractions & Decimals"})
        assert questions.status_code == 200
        assert len(questions.json()) == 12

        # 2. Start adaptive session
        create = client.post(
            "/api/sessions",
            json={
                "display_name": "Test Student",
                "grade_level": "Year 8",
                "subject_filter": "All Subjects",
                "max_questions": 4,
                "strategy": "hybrid",
            },
        )
        assert create.status_code == 201
        session_id = create.json()["session_id"]

        # 3. Answer 4 questions (intentionally pick a wrong distractor on Q1)
        catalog_by_id = {q["question_id"]: q for q in client.get("/api/questions").json()}
        triggered_any = False

        for step in range(4):
            nxt = client.get(f"/api/sessions/{session_id}/next-question")
            assert nxt.status_code == 200
            payload = nxt.json()
            assert payload["completed"] is False
            qid = payload["question_id"]
            assert payload["rationale"]["selection_reason"]

            correct_opt = catalog_by_id[qid]["correct_option"]
            if step == 0:
                chosen = next(opt for opt in ("A", "B", "C", "D") if opt != correct_opt)
            else:
                chosen = correct_opt

            ans = client.post(
                f"/api/sessions/{session_id}/answer",
                json={"question_id": qid, "selected_option": chosen, "response_time_ms": 9500},
            )
            assert ans.status_code == 200
            ans_json = ans.json()
            if step == 0:
                assert ans_json["is_correct"] is False
                assert ans_json["triggered_misconception"] is not None
                triggered_any = True
            else:
                assert ans_json["is_correct"] is True

        assert triggered_any is True

        # 4. Verify session completes and returns no more questions
        done_nxt = client.get(f"/api/sessions/{session_id}/next-question")
        assert done_nxt.status_code == 200
        assert done_nxt.json()["completed"] is True

        # 5. Report endpoint
        report = client.get(f"/api/sessions/{session_id}/report")
        assert report.status_code == 200
        rep_json = report.json()
        assert rep_json["questions_answered"] == 4
        assert len(rep_json["study_plan"]) >= 1
        assert len(rep_json["detected_misconceptions"]) >= 1

        # 6. Analytics overview & benchmark
        overview = client.get("/api/analytics/overview")
        assert overview.status_code == 200
        assert overview.json()["kpis"]["live_responses"] == 4

        bench = client.get("/api/analytics/benchmark")
        assert bench.status_code == 200
        assert len(bench.json()["strategy_summary"]) == 4
        assert len(bench.json()["convergence_curve"]) == 12
