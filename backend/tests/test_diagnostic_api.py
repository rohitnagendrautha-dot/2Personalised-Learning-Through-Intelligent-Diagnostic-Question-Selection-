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
        assert health["questions_loaded"] == 120
        assert set(health["tracks"]) == {
            "B.Tech (Engineering)",
            "GATE CS (2024 & 2025)",
            "Intermediate (Inter 11-12)",
            "School Foundation",
        }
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
        assert body["total_concepts"] == 28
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


def test_track_and_multi_subject_selection(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "diag_tracks.db")
    with TestClient(app) as client:
        # 1. B.Tech custom multi-subject session
        chosen_subjects = ["Data Structures & Algorithms", "Computer Networks"]
        start = client.post(
            "/sessions/start",
            json={
                "learner_name": "BTech Student",
                "track_filter": "B.Tech (Engineering)",
                "subject_filters": chosen_subjects,
                "max_questions": 4,
                "strategy": "active_eig",
            },
        )
        assert start.status_code == 201
        data = start.json()
        sid = data["session_id"]
        q = data["next_question"]
        assert q["track"] == "B.Tech (Engineering)"
        assert q["subject"] in chosen_subjects

        # Answer and verify next adaptive question also stays within chosen subjects
        ans = client.post(
            f"/sessions/{sid}/answer",
            json={"question_id": q["question_id"], "selected_option": "A"},
        )
        assert ans.status_code == 200
        nxt = ans.json()["next_question"]
        assert nxt["track"] == "B.Tech (Engineering)"
        assert nxt["subject"] in chosen_subjects

        # 2. Intermediate (Inter 11-12) single-subject session
        inter = client.post(
            "/sessions/start",
            json={
                "learner_name": "Inter Student",
                "track_filter": "Intermediate (Inter 11-12)",
                "subject_filters": ["Inter Physics"],
                "max_questions": 4,
                "strategy": "active_eig",
            },
        )
        assert inter.status_code == 201
        assert inter.json()["next_question"]["track"] == "Intermediate (Inter 11-12)"
        assert inter.json()["next_question"]["subject"] == "Inter Physics"

        # 3. GATE CS (2024 & 2025) track + projected_candidates check
        gate = client.post(
            "/sessions/start",
            json={
                "learner_name": "GATE Aspirant",
                "track_filter": "GATE CS (2024 & 2025)",
                "max_questions": 4,
                "strategy": "active_eig",
            },
        )
        assert gate.status_code == 201
        gq = gate.json()["next_question"]
        assert gq["track"] == "GATE CS (2024 & 2025)"
        projected = gq["selection_rationale"]["projected_candidates"]
        assert 1 <= len(projected) <= 3
        assert projected[0]["selected"] is True


def test_login_phase_and_custom_question(tmp_path: Path) -> None:
    from app.config import ADMIN_EMAIL, ADMIN_PASSWORD

    app = create_app(db_path=tmp_path / "diag_login.db")
    with TestClient(app) as client:
        # 1. Self-register learner account -> role='user' + JWT token
        reg_res = client.post(
            "/auth/register",
            json={
                "username": "rohit_learner",
                "email": "rohit@example.com",
                "password": "password123",
                "learning_goal": "Master OS deadlocks and graph algorithms",
                "preferred_track": "B.Tech (Engineering)",
                "preferred_subjects": ["OS & DBMS"],
            },
        )
        assert reg_res.status_code == 201
        reg_body = reg_res.json()
        user_token = reg_body["token"]
        user = reg_body["user"]
        assert user["username"] == "rohit_learner"
        assert user["role"] == "user"
        assert user["preferred_track"] == "B.Tech (Engineering)"

        # 2. Authenticate with wrong password -> 401
        bad_login = client.post(
            "/auth/login",
            json={"identifier": "rohit@example.com", "password": "wrongpassword"},
        )
        assert bad_login.status_code == 401

        # 3. Regular user cannot access admin endpoints -> 403
        forbidden = client.get(
            "/admin/overview",
            headers={"Authorization": f"Bearer {user_token}"},
        )
        assert forbidden.status_code == 403

        # 4. Seeded admin can sign in and access overview, users, and insights
        admin_login = client.post(
            "/auth/login",
            json={"identifier": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        )
        assert admin_login.status_code == 200
        admin_token = admin_login.json()["token"]
        assert admin_login.json()["user"]["role"] == "admin"

        users_res = client.get(
            "/auth/users",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert users_res.status_code == 200
        usernames = [u["username"] for u in users_res.json()]
        assert "rohit_learner" in usernames

        ov_res = client.get(
            "/admin/overview",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert ov_res.status_code == 200
        assert "totals" in ov_res.json()

        insights_res = client.get(
            f"/admin/users/{user['user_id']}/insights",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert insights_res.status_code == 200
        assert insights_res.json()["user"]["username"] == "rohit_learner"

        # 5. Add a custom diagnostic question
        cq_res = client.post(
            "/questions/custom",
            json={
                "created_by": "rohit_learner",
                "track": "B.Tech (Engineering)",
                "subject": "Custom OS Lab",
                "concept_name": "Deadlock Prevention",
                "question_text": "Which Coffman condition is broken by imposing a strict total ordering on resource acquisition?",
                "options": {
                    "A": "Circular Wait",
                    "B": "Mutual Exclusion",
                    "C": "Hold and Wait",
                    "D": "No Preemption",
                },
                "correct_option": "A",
                "explanation": "Total resource ordering prevents cycles in the resource-allocation graph.",
                "misconception_name": "Coffman Condition Confusion",
            },
        )
        assert cq_res.status_code == 201
        cq = cq_res.json()
        assert cq["subject"] == "Custom OS Lab"
        assert cq["track"] == "B.Tech (Engineering)"

        # 4. Start a session filtered to the custom subject and verify it is selected
        sess_res = client.post(
            "/sessions/start",
            json={
                "learner_name": "rohit_learner",
                "track_filter": "B.Tech (Engineering)",
                "subject_filters": ["Custom OS Lab"],
                "max_questions": 2,
                "strategy": "active_eig",
            },
        )
        assert sess_res.status_code == 201
        q = sess_res.json()["next_question"]
        assert q["question_id"] == cq["question_id"]
        assert q["subject"] == "Custom OS Lab"
