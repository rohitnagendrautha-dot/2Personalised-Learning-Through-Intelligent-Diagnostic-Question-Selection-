"""FastAPI TestClient tests for exact diagnostic endpoints, CORS, validation, and seeding."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_concepts_and_startup_seed(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "diag.db")
    with TestClient(app) as client:
        # Startup seed check via /health
        h = client.get("/health", headers={"Origin": "http://localhost:5173"})
        assert h.status_code == 200
        assert h.headers.get("access-control-allow-origin") == "http://localhost:5173"
        health = h.json()
        assert health["status"] == "ok"
        assert health["questions_loaded"] == 48
        assert health["seeded_session_id"] is not None

        # Seeded session report should already exist on fresh startup
        seeded_rep = client.get(f"/sessions/{health['seeded_session_id']}/report")
        assert seeded_rep.status_code == 200
        assert seeded_rep.json()["questions_answered"] == 3
        assert len(seeded_rep.json()["misconceptions_detected"]) >= 1

        # /concepts returns BKT params, mastery thresholds, and misconceptions
        c = client.get("/concepts")
        assert c.status_code == 200
        body = c.json()
        assert body["total_concepts"] == 12
        first = body["concepts"][0]
        assert "bkt_parameters" in first
        assert "mastery_thresholds" in first
        assert len(first["misconceptions"]) >= 1


def test_full_session_start_answer_report_flow(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "diag_flow.db")
    with TestClient(app) as client:
        # Start a 3-question adaptive session
        start = client.post(
            "/sessions/start",
            json={
                "learner_name": "Riya Verma",
                "subject_filter": "All Subjects",
                "max_questions": 3,
                "strategy": "active_eig",
            },
        )
        assert start.status_code == 201
        s_data = start.json()
        session_id = s_data["session_id"]
        assert s_data["next_question"] is not None
        assert s_data["next_question"]["expected_information_gain_bits"] >= 0.0

        # Answer step 1 wrong (pick a distractor) to verify misconception diagnosis
        q_cur = s_data["next_question"]
        catalog = {q["question_id"]: q for q in client.get("/api/questions").json()}
        corr_1 = catalog[q_cur["question_id"]]["correct_option"]
        wrong_1 = next(opt for opt in ("A", "B", "C", "D") if opt != corr_1)

        a1 = client.post(
            f"/sessions/{session_id}/answer",
            json={"question_id": q_cur["question_id"], "selected_option": wrong_1, "response_time_ms": 9200},
        )
        assert a1.status_code == 200
        d1 = a1.json()
        assert d1["completed"] is False
        assert d1["diagnosis"]["is_correct"] is False
        assert d1["diagnosis"]["detected_misconception"] is not None
        assert d1["next_question"] is not None
        assert d1["next_question"]["question_id"] != q_cur["question_id"]

        # Answer step 2 & 3 correctly (omitting question_id tests current_question_id default)
        q_next = d1["next_question"]
        for step in (2, 3):
            corr = catalog[q_next["question_id"]]["correct_option"]
            res = client.post(
                f"/sessions/{session_id}/answer",
                json={"selected_option": corr, "response_time_ms": 8100},
            )
            assert res.status_code == 200
            payload = res.json()
            assert payload["diagnosis"]["is_correct"] is True
            if step == 2:
                assert payload["completed"] is False
                q_next = payload["next_question"]
            else:
                assert payload["completed"] is True
                assert payload["next_question"] is None
                assert payload["completion_summary"]["correct_count"] == 2
                assert payload["completion_summary"]["questions_answered"] == 3

        # Attempting to answer a completed session returns 400
        extra = client.post(
            f"/sessions/{session_id}/answer",
            json={"selected_option": "A", "response_time_ms": 5000},
        )
        assert extra.status_code == 400

        # Retrieve personalised report
        rep = client.get(f"/sessions/{session_id}/report")
        assert rep.status_code == 200
        r = rep.json()
        assert r["completed"] is True
        assert r["questions_answered"] == 3
        assert len(r["misconceptions_detected"]) == 1
        assert len(r["personalised_learning_pathway"]) >= 2
        assert len(r["recommended_practice_order"]) >= 2


def test_validation_and_error_codes(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "diag_val.db")
    with TestClient(app) as client:
        # Unknown subject filter -> 400
        bad_subj = client.post("/sessions/start", json={"subject_filter": "Nonexistent Subject"})
        assert bad_subj.status_code == 400

        # Invalid max_questions -> 422
        bad_max = client.post("/sessions/start", json={"max_questions": 999})
        assert bad_max.status_code == 422

        # Unknown session -> 404
        assert client.get("/sessions/does-not-exist/report").status_code == 404
        assert client.post("/sessions/does-not-exist/answer", json={"selected_option": "A"}).status_code == 404

        # Invalid option letter -> 422
        start = client.post("/sessions/start", json={"max_questions": 3}).json()
        bad_opt = client.post(
            f"/sessions/{start['session_id']}/answer",
            json={"selected_option": "Z"},
        )
        assert bad_opt.status_code == 422

        # Duplicate answer -> 400
        qid = start["next_question"]["question_id"]
        first = client.post(
            f"/sessions/{start['session_id']}/answer",
            json={"question_id": qid, "selected_option": "A"},
        )
        assert first.status_code == 200
        dup = client.post(
            f"/sessions/{start['session_id']}/answer",
            json={"question_id": qid, "selected_option": "B"},
        )
        assert dup.status_code == 400


def test_evaluate_benchmark_endpoint(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "diag_bench.db")
    with TestClient(app) as client:
        res = client.post(
            "/evaluate/benchmark",
            json={"test_ratio": 0.2, "n_sim_students": 16, "horizon": 8, "seed": 11},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["response_metrics"]["roc_auc"] > 0.65
        assert body["distractor_metrics"]["mrr"] > body["distractor_metrics"]["random_baseline_mrr"]
        assert len(body["convergence_summary"]) == 4
        assert len(body["convergence_curves"]) == 8
