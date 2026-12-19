
from datetime import datetime, timezone
from typing import Optional, Dict, Any

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    WebSocket,
    WebSocketDisconnect
)
from sqlalchemy.orm import Session
from sqlalchemy import desc
from pydantic import BaseModel

from database.connection import get_db
from models.proctor_event import ProctorEvent
from models.exam_session import ExamSession
from models.exam import Exam
from models.user import User
from services.dependencies import get_exam_access
from services.auth import SECRET_KEY, ALGORITHM
from services.exam_submission import submit_exam_session
from jose import jwt, JWTError


router = APIRouter(
    prefix="/proctor",
    tags=["Automated Proctoring"]
)


class ProctorEventCreate(BaseModel):
    event_type: str
    description: Optional[str] = None
    suspicion_score: int = 0
    snapshot_path: Optional[str] = None
    event_data: Optional[Dict[str, Any]] = None


# Existing REST API - retained for compatibility
@router.post("/events")
def create_proctor_event(
    event: ProctorEventCreate,
    db: Session = Depends(get_db),
    exam_session=Depends(get_exam_access)
):
    allowed_events = [
        "webcam_snapshot",
        "gaze_log",
        "tab_switch"
    ]

    if event.event_type not in allowed_events:
        raise HTTPException(
            status_code=400,
            detail="Invalid proctor event type"
        )

    if event.suspicion_score < 0 or event.suspicion_score > 100:
        raise HTTPException(
            status_code=400,
            detail="Suspicion score must be between 0 and 100"
        )

    if event.event_type == "webcam_snapshot" and not event.snapshot_path:
        raise HTTPException(
            status_code=400,
            detail="Snapshot path is required"
        )

    new_event = ProctorEvent(
        session_id=exam_session.id,
        event_type=event.event_type,
        description=event.description,
        suspicion_score=event.suspicion_score,
        snapshot_path=event.snapshot_path,
        event_data=event.event_data
    )

    db.add(new_event)
    db.commit()
    db.refresh(new_event)

    return {
        "message": "Proctoring event recorded successfully",
        "event_id": new_event.id,
        "session_id": new_event.session_id,
        "event_type": new_event.event_type
    }


# Calculate suspicion points only when a suspicious
# condition begins.
def calculate_suspicion_increment(
    signals: dict,
    previous_signals: Optional[dict] = None
) -> int:

    if previous_signals is None:
        previous_signals = {}

    score = 0

    # Browser tab becomes hidden
    if (
        signals.get("tab_visible") is False
        and previous_signals.get("tab_visible") is not False
    ):
        score += 25

    # Window focus is recorded but does not add points.

    current_face_count = signals.get("face_count")
    previous_face_count = previous_signals.get("face_count")

    # No face detected
    if (
        current_face_count == 0
        and previous_face_count != 0
    ):
        score += 20

    # Multiple faces detected
    if (
        current_face_count is not None
        and current_face_count > 1
        and not (
            isinstance(previous_face_count, int)
            and not isinstance(previous_face_count, bool)
            and previous_face_count > 1
        )
    ):
        score += 35

    # Gaze moves away from the screen
    current_gaze = signals.get("gaze_direction")
    previous_gaze = previous_signals.get("gaze_direction")

    away_directions = ["left", "right", "up", "down"]

    if (
        current_gaze in away_directions
        and previous_gaze not in away_directions
    ):
        score += 10

    return score


# Recover suspicion points only when all monitoring
# signals are available and normal.
def calculate_suspicion_recovery(
    signals: dict,
    previous_signals: dict
) -> int:

    tab_visible = signals.get("tab_visible")
    face_count = signals.get("face_count")
    gaze_direction = signals.get("gaze_direction")

    all_conditions_normal = (
        tab_visible is True
        and face_count == 1
        and (
            "gaze_direction" not in signals
            or gaze_direction == "center"
        )
    )

    if all_conditions_normal:
        return 10

    return 0


def validate_heartbeat_signals(signals):
    if not isinstance(signals, dict):
        return False

    for field in ["tab_visible", "window_focused"]:
        if field in signals and not isinstance(signals[field], bool):
            return False

    if "face_count" in signals:
        face_count = signals["face_count"]

        if (
            not isinstance(face_count, int)
            or isinstance(face_count, bool)
            or face_count < 0
            or face_count > 10
        ):
            return False

    if "gaze_direction" in signals:
        allowed_directions = [
            "center",
            "left",
            "right",
            "up",
            "down",
            "unknown"
        ]

        if signals["gaze_direction"] not in allowed_directions:
            return False

    return True


@router.websocket("/ws")
async def proctor_websocket(
    websocket: WebSocket,
    db: Session = Depends(get_db)
):
    await websocket.accept()

    try:
        # First message must contain the exam access token.
        auth_data = await websocket.receive_json()

        if not isinstance(auth_data, dict):
            await websocket.close(
                code=4401,
                reason="Invalid authentication message"
            )
            return

        token = auth_data.get("token")

        if (
            auth_data.get("type") != "authenticate"
            or not isinstance(token, str)
            or not token
        ):
            await websocket.close(
                code=4401,
                reason="Exam authentication required"
            )
            return

        # Validate JWT
        try:
            payload = jwt.decode(
                token,
                SECRET_KEY,
                algorithms=[ALGORITHM]
            )

            if payload.get("token_type") != "exam_access":
                raise ValueError("Invalid token type")

            student_id = int(payload.get("student_id"))
            exam_id = int(payload.get("exam_id"))
            session_id = int(payload.get("session_id"))

            if payload.get("sub") != str(student_id):
                raise ValueError("Student identity mismatch")

        except (JWTError, ValueError, TypeError):
            await websocket.close(
                code=4401,
                reason="Invalid or expired exam token"
            )
            return

        # Validate student
        student = db.query(User).filter(
            User.id == student_id,
            User.is_active == True
        ).first()

        if not student or student.role != "student":
            await websocket.close(
                code=4403,
                reason="Student access denied"
            )
            return

        # Validate exam session
        exam_session = db.query(ExamSession).filter(
            ExamSession.id == session_id,
            ExamSession.exam_id == exam_id,
            ExamSession.student_id == student_id
        ).first()

        if not exam_session:
            await websocket.close(
                code=4403,
                reason="Invalid exam session"
            )
            return

        exam = db.query(Exam).filter(
            Exam.id == exam_id
        ).first()

        if not exam:
            await websocket.close(
                code=4403,
                reason="Exam not found"
            )
            return

        if exam_session.status != "in_progress":
            await websocket.close(
                code=4403,
                reason="Exam session is not active"
            )
            return

        # Check server-side deadline
        started_at = exam_session.started_at

        if started_at is None:
            await websocket.close(
                code=4403,
                reason="Exam start time unavailable"
            )
            return

        if started_at.tzinfo is None:
            started_at = started_at.replace(
                tzinfo=timezone.utc
            )

        deadline = started_at.timestamp() + (
            exam.duration_minutes * 60
        )

        if datetime.now(timezone.utc).timestamp() >= deadline:
            submit_exam_session(db, exam_session)

            await websocket.close(
                code=4403,
                reason="Exam time has expired"
            )
            return

        # Configured tab-switch limit.
        # A value of 0 disables automatic tab-switch termination.
        max_tab_switch_warnings = (
            exam.max_tab_switch_warnings or 0
        )

        await websocket.send_json({
            "type": "authenticated",
            "message": "Proctoring connection established",
            "session_id": session_id,
            "tab_switch_count": exam_session.tab_switch_count or 0,
            "max_tab_switch_warnings": max_tab_switch_warnings
        })

        # Backend duplicate-heartbeat protection.
        last_heartbeat_time = 0.0
        minimum_heartbeat_gap = 1.0

        # Heartbeat processing
        while True:

            data = await websocket.receive_json()

            if (
                not isinstance(data, dict)
                or data.get("type") != "heartbeat"
            ):
                await websocket.send_json({
                    "type": "error",
                    "message": "Invalid heartbeat message"
                })
                continue

            signals = data.get("signals", {})

            if not validate_heartbeat_signals(signals):
                await websocket.send_json({
                    "type": "error",
                    "message": "Invalid heartbeat signals"
                })
                continue

            # Ignore repeated heartbeat messages received
            # within one second on this connection.
            now = datetime.now(timezone.utc).timestamp()

            if (
                now - last_heartbeat_time
                < minimum_heartbeat_gap
            ):
                await websocket.send_json({
                    "type": "heartbeat_ack",
                    "message": "Duplicate heartbeat ignored",
                    "duplicate": True,
                    "tab_switch_count": exam_session.tab_switch_count or 0,
                    "max_tab_switch_warnings": max_tab_switch_warnings
                })
                continue

            last_heartbeat_time = now

            # Recheck session status and deadline
            db.refresh(exam_session)

            if exam_session.status != "in_progress":
                await websocket.close(
                    code=4403,
                    reason="Exam session is no longer active"
                )
                return

            if datetime.now(timezone.utc).timestamp() >= deadline:
                submit_exam_session(db, exam_session)

                await websocket.close(
                    code=4403,
                    reason="Exam time has expired"
                )
                return

            # Retrieve latest heartbeat for this session.
            previous_event = db.query(ProctorEvent).filter(
                ProctorEvent.session_id == session_id,
                ProctorEvent.event_type == "heartbeat"
            ).order_by(
                desc(ProctorEvent.created_at),
                desc(ProctorEvent.id)
            ).first()

            previous_score = (
                previous_event.suspicion_score
                if previous_event
                else 0
            )

            previous_signals = (
                previous_event.event_data
                if previous_event and isinstance(
                    previous_event.event_data, dict
                )
                else {}
            )

            # Detect a distinct tab switch:
            # visible -> hidden.
            # Repeated hidden heartbeats do not increase the count.
            tab_switch_detected = (
                previous_signals.get("tab_visible") is True
                and signals.get("tab_visible") is False
            )

            if tab_switch_detected:
                exam_session.tab_switch_count = (
                    (exam_session.tab_switch_count or 0) + 1
                )

            tab_switch_count = exam_session.tab_switch_count or 0

            # Calculate suspicion score using signal transitions.
            increment = calculate_suspicion_increment(
                signals,
                previous_signals
            )

            recovery = calculate_suspicion_recovery(
                signals,
                previous_signals
            )

            current_score = max(
                0,
                min(
                    100,
                    previous_score + increment - recovery
                )
            )

            # Store heartbeat and current signals.
            heartbeat_event = ProctorEvent(
                session_id=session_id,
                event_type="heartbeat",
                description="Proctoring heartbeat received",
                suspicion_score=current_score,
                event_data=signals
            )

            db.add(heartbeat_event)

            # Save heartbeat and tab-switch count.
            db.commit()
            db.refresh(heartbeat_event)
            db.refresh(exam_session)

            # Automatically terminate when the configured
            # positive tab-switch limit is reached.
            if (
                max_tab_switch_warnings > 0
                and tab_switch_count >= max_tab_switch_warnings
            ):
                termination_reason = (
                    "Exam stopped automatically due to "
                    f"{max_tab_switch_warnings} tab switches."
                )

                exam_session.termination_reason = termination_reason

                # Persist the reason before submitting.
                db.commit()

                result = submit_exam_session(
                    db,
                    exam_session
                )

                submission_data = None

                if result is not None:
                    submission_data = {
                        "session_id": exam_session.id,
                        "total_marks": result.total_marks,
                        "obtained_marks": result.obtained_marks,
                        "evaluation_status": result.status
                    }

                await websocket.send_json({
                    "type": "exam_terminated",
                    "message": termination_reason,
                    "reason": termination_reason,
                    "tab_switch_count": tab_switch_count,
                    "max_tab_switch_warnings": max_tab_switch_warnings,
                    "submission": submission_data
                })

                await websocket.close(
                    code=4403,
                    reason=termination_reason
                )
                return

            # Send monitoring status to the frontend.
            # Suspicion scores and internal event details
            # are not exposed to the student.
            await websocket.send_json({
                "type": "heartbeat_ack",
                "message": "Heartbeat recorded",
                "event_id": heartbeat_event.id,
                "tab_switch_detected": tab_switch_detected,
                "tab_switch_count": tab_switch_count,
                "max_tab_switch_warnings": max_tab_switch_warnings
            })

    except WebSocketDisconnect:
        pass

    except Exception:
        db.rollback()

        try:
            await websocket.close(
                code=1011,
                reason="Proctoring connection error"
            )
        except Exception:
            pass
