
from models.exam_session import ExamSession
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from jose import jwt, JWTError
from datetime import datetime, timezone

from models.exam import Exam
from services.exam_submission import submit_exam_session
import os
from dotenv import load_dotenv

from database.connection import get_db
from models.user import User

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM", "HS256")

security = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("sub")

        if user_id is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid token"
            )

    except JWTError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    user = db.query(User).filter(
        User.id == int(user_id)
    ).first()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="User not found or inactive"
        )

    return user


def require_roles(*allowed_roles):
    def role_checker(
        current_user: User = Depends(get_current_user)
    ):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail="Permission denied"
            )

        return current_user

    return role_checker


def get_exam_access(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        if payload.get("token_type") != "exam_access":
            raise HTTPException(
                status_code=401,
                detail="Invalid exam access token"
            )

        student_id = int(payload.get("student_id"))
        exam_id = int(payload.get("exam_id"))
        session_id = int(payload.get("session_id"))

        if payload.get("sub") != str(student_id):
            raise HTTPException(
                status_code=401,
                detail="Student identity mismatch"
            )

    except HTTPException:
        raise

    except (JWTError, ValueError, TypeError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired exam token"
        )

    student = db.query(User).filter(
        User.id == student_id,
        User.is_active == True
    ).first()

    if not student or student.role != "student":
        raise HTTPException(
            status_code=403,
            detail="Student access denied"
        )

    exam_session = db.query(ExamSession).filter(
        ExamSession.id == session_id,
        ExamSession.exam_id == exam_id,
        ExamSession.student_id == student_id
    ).first()

    if not exam_session:
        raise HTTPException(
            status_code=403,
            detail="Invalid exam session"
        )

    # Get exam details
    exam = db.query(Exam).filter(
        Exam.id == exam_id
    ).first()

    if not exam:
        raise HTTPException(
            status_code=404,
            detail="Exam not found"
        )

    # Allow an already-submitted session through.
    # The final submission endpoint can retrieve its existing result.
    if exam_session.status == "submitted":
        return exam_session

    if exam_session.status != "in_progress":
        raise HTTPException(
            status_code=403,
            detail="Exam session is no longer active"
        )

    # Get server-recorded start time
    started_at = exam_session.started_at

    if started_at is None:
        raise HTTPException(
            status_code=500,
            detail="Exam start time is unavailable"
        )

    # Handle timezone differences from SQLite
    if started_at.tzinfo is None:
        started_at = started_at.replace(
            tzinfo=timezone.utc
        )

    # Calculate exam deadline
    deadline = started_at.timestamp() + (
        exam.duration_minutes * 60
    )

    now = datetime.now(timezone.utc)

    # Automatically submit if the deadline has passed
    if now.timestamp() >= deadline:

        result = submit_exam_session(
            db,
            exam_session
        )

        # Return the session so the final submission
        # endpoint can retrieve the generated result.
        if result is not None:
            return exam_session

        # If another process already submitted it,
        # retrieve the existing session.
        db.refresh(exam_session)

        if exam_session.status == "submitted":
            return exam_session

        raise HTTPException(
            status_code=403,
            detail="Exam time has expired"
        )

    return exam_session

def get_active_exam_access(
    exam_session=Depends(get_exam_access)
):
    if exam_session.status != "in_progress":
        raise HTTPException(
            status_code=403,
            detail="This exam session is no longer active. Answers cannot be modified."
        )

    return exam_session
