
from models.proctor_event import ProctorEvent
from services.auth import create_exam_access_token


def get_exam_headers(exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]
    session = exam_setup["session"]

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    return {"Authorization": f"Bearer {token}"}


def test_tab_switch_event_success(client, db, exam_setup):
    headers = get_exam_headers(exam_setup)

    response = client.post(
        "/proctor/events",
        json={
            "event_type": "tab_switch",
            "description": "Student switched browser tab",
            "suspicion_score": 30
        },
        headers=headers
    )

    assert response.status_code == 200
    data = response.json()

    assert data["message"] == "Proctoring event recorded successfully"
    assert data["event_type"] == "tab_switch"

    event = db.query(ProctorEvent).first()
    assert event is not None
    assert event.suspicion_score == 30


def test_gaze_log_event_success(client, db, exam_setup):
    headers = get_exam_headers(exam_setup)

    response = client.post(
        "/proctor/events",
        json={
            "event_type": "gaze_log",
            "description": "Student looking away from screen",
            "suspicion_score": 40,
            "event_data": {"direction": "left"}
        },
        headers=headers
    )

    assert response.status_code == 200

    event = db.query(ProctorEvent).first()
    assert event.event_type == "gaze_log"
    assert event.event_data["direction"] == "left"


def test_webcam_snapshot_success(client, db, exam_setup):
    headers = get_exam_headers(exam_setup)

    response = client.post(
        "/proctor/events",
        json={
            "event_type": "webcam_snapshot",
            "description": "Webcam snapshot captured",
            "suspicion_score": 10,
            "snapshot_path": "snapshots/test_image.jpg"
        },
        headers=headers
    )

    assert response.status_code == 200

    event = db.query(ProctorEvent).first()
    assert event.snapshot_path == "snapshots/test_image.jpg"


def test_invalid_proctor_event_rejected(client, exam_setup):
    headers = get_exam_headers(exam_setup)

    response = client.post(
        "/proctor/events",
        json={
            "event_type": "unknown_event",
            "suspicion_score": 10
        },
        headers=headers
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid proctor event type"


def test_invalid_suspicion_score_rejected(client, exam_setup):
    headers = get_exam_headers(exam_setup)

    response = client.post(
        "/proctor/events",
        json={
            "event_type": "tab_switch",
            "suspicion_score": 120
        },
        headers=headers
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Suspicion score must be between 0 and 100"
    )


def test_negative_suspicion_score_rejected(client, exam_setup):
    headers = get_exam_headers(exam_setup)

    response = client.post(
        "/proctor/events",
        json={
            "event_type": "tab_switch",
            "suspicion_score": -5
        },
        headers=headers
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Suspicion score must be between 0 and 100"
    )


def test_webcam_snapshot_path_required(client, exam_setup):
    headers = get_exam_headers(exam_setup)

    response = client.post(
        "/proctor/events",
        json={
            "event_type": "webcam_snapshot",
            "suspicion_score": 20
        },
        headers=headers
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Snapshot path is required"
