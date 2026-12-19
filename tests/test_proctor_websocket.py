
from datetime import datetime, timedelta, timezone

import pytest

from starlette.websockets import WebSocketDisconnect

from models.proctor_event import ProctorEvent
from services.auth import create_exam_access_token


def get_exam_token(exam_setup):
    return create_exam_access_token(
        exam_id=exam_setup["exam"].id,
        student_id=exam_setup["student"].id,
        session_id=exam_setup["session"].id
    )


def test_websocket_authentication_success(client, exam_setup):
    token = get_exam_token(exam_setup)

    with client.websocket_connect("/proctor/ws") as websocket:
        websocket.send_json({
            "type": "authenticate",
            "token": token
        })

        response = websocket.receive_json()

        assert response["type"] == "authenticated"
        assert response["session_id"] == exam_setup["session"].id


def test_websocket_heartbeat_success(client, db, exam_setup):
    token = get_exam_token(exam_setup)

    with client.websocket_connect("/proctor/ws") as websocket:
        websocket.send_json({
            "type": "authenticate",
            "token": token
        })

        websocket.receive_json()

        websocket.send_json({
            "type": "heartbeat",
            "signals": {
                "tab_visible": False,
                "window_focused": False,
                "face_count": 1,
                "gaze_direction": "center"
            }
        })

        response = websocket.receive_json()

        assert response["type"] == "heartbeat_ack"
        assert "suspicion_score" not in response
        assert response["tab_switch_detected"] is False

    event = db.query(ProctorEvent).filter(
        ProctorEvent.event_type == "heartbeat"
    ).first()

    assert event is not None
    assert event.suspicion_score == 25
    assert event.event_data["tab_visible"] is False


def test_websocket_invalid_token_rejected(client):
    with client.websocket_connect("/proctor/ws") as websocket:
        websocket.send_json({
            "type": "authenticate",
            "token": "invalid-token"
        })

        with pytest.raises(WebSocketDisconnect) as error:
            websocket.receive_json()

        assert error.value.code == 4401


def test_websocket_submitted_session_rejected(
    client, db, exam_setup
):
    exam_setup["session"].status = "submitted"
    db.commit()

    token = get_exam_token(exam_setup)

    with client.websocket_connect("/proctor/ws") as websocket:
        websocket.send_json({
            "type": "authenticate",
            "token": token
        })

        with pytest.raises(WebSocketDisconnect) as error:
            websocket.receive_json()

        assert error.value.code == 4403


def test_websocket_expired_session_rejected(
    client, db, exam_setup
):
    exam_setup["session"].started_at = (
        datetime.now(timezone.utc) - timedelta(minutes=31)
    )
    db.commit()

    token = get_exam_token(exam_setup)

    with client.websocket_connect("/proctor/ws") as websocket:
        websocket.send_json({
            "type": "authenticate",
            "token": token
        })

        with pytest.raises(WebSocketDisconnect) as error:
            websocket.receive_json()

        assert error.value.code == 4403

    assert exam_setup["session"].status == "submitted"


def test_websocket_invalid_heartbeat_signals(
    client, exam_setup
):
    token = get_exam_token(exam_setup)

    with client.websocket_connect("/proctor/ws") as websocket:
        websocket.send_json({
            "type": "authenticate",
            "token": token
        })

        websocket.receive_json()

        websocket.send_json({
            "type": "heartbeat",
            "signals": {
                "tab_visible": "false",
                "face_count": -1
            }
        })

        response = websocket.receive_json()

        assert response["type"] == "error"
        assert response["message"] == "Invalid heartbeat signals"
