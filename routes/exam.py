
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime, timezone

from models.question_option import QuestionOption
from services.dependencies import get_exam_access
from services.exam import (
    randomize_questions,
    select_exam_questions
)
from models.exam_session import ExamSession
from services.auth import create_exam_access_token
from database.connection import get_db
from models.exam import Exam
from models.exam_question import ExamQuestion
from models.question import Question
from schemas.exam import ExamCreate, ExamResponse
from services.dependencies import require_roles


router = APIRouter(prefix="/exams", tags=["Exam Configuration"])


# =========================================================
# CREATE EXAM
# =========================================================

@router.post("/", response_model=ExamResponse)
def create_exam(
    exam_data: ExamCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):
    if exam_data.duration_minutes <= 0:
        raise HTTPException(
            status_code=400,
            detail="Exam duration must be greater than zero"
        )

    has_difficulty = bool(exam_data.difficulty_distribution)
    has_type = bool(exam_data.question_type_distribution)
    has_manual_ids = bool(exam_data.question_ids)

    if has_manual_ids and (has_difficulty or has_type):
        raise HTTPException(
            status_code=400,
            detail="Use either manual question IDs or automatic distributions, not both"
        )

    if has_difficulty != has_type:
        raise HTTPException(
            status_code=400,
            detail="Both difficulty and question-type distributions are required"
        )

    questions = []

    if has_manual_ids:
        questions = db.query(Question).filter(
            Question.id.in_(exam_data.question_ids),
            Question.is_active == True
        ).all()

        if len(questions) != len(set(exam_data.question_ids)):
            raise HTTPException(
                status_code=400,
                detail="One or more question IDs are invalid"
            )

    elif has_difficulty and has_type:
        try:
            questions = select_exam_questions(
                db=db,
                subject=exam_data.subject,
                difficulty_distribution=exam_data.difficulty_distribution,
                question_type_distribution=exam_data.question_type_distribution
            )
        except ValueError as error:
            raise HTTPException(
                status_code=400,
                detail=str(error)
            )

    else:
        raise HTTPException(
            status_code=400,
            detail="Provide question IDs or both automatic selection distributions"
        )

    new_exam = Exam(
        title=exam_data.title,
        description=exam_data.description,
        subject=exam_data.subject,
        duration_minutes=exam_data.duration_minutes,
        created_by=current_user.id,
        start_time=exam_data.start_time,
        end_time=exam_data.end_time,
        difficulty_distribution=exam_data.difficulty_distribution,
        question_type_distribution=exam_data.question_type_distribution,
        randomization_mode=exam_data.randomization_mode,
        negative_marking_enabled=exam_data.negative_marking_enabled,
        webcam_monitoring_enabled=exam_data.webcam_monitoring_enabled,
        gaze_tracking_enabled=exam_data.gaze_tracking_enabled,
        gaze_sensitivity_threshold=exam_data.gaze_sensitivity_threshold,
        max_tab_switch_warnings=exam_data.max_tab_switch_warnings
    )

    db.add(new_exam)
    db.flush()

    for index, question in enumerate(questions, start=1):
        exam_question = ExamQuestion(
            exam_id=new_exam.id,
            question_id=question.id,
            question_order=index,
            marks=question.marks
        )
        db.add(exam_question)

    db.commit()
    db.refresh(new_exam)

    return new_exam


# =========================================================
# VIEW ALL EXAMS
# =========================================================

@router.get("/", response_model=list[ExamResponse])
def get_exams(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):
    return db.query(Exam).all()


# =========================================================
# VIEW EXAMS AVAILABLE TO STUDENTS
# =========================================================

@router.get("/available")
def get_available_exams(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("student"))
):
    exams = db.query(Exam).order_by(Exam.id.desc()).all()

    now = datetime.now(timezone.utc)
    result = []

    for exam in exams:
        start_time = exam.start_time
        end_time = exam.end_time

        if start_time and start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=timezone.utc)

        if end_time and end_time.tzinfo is None:
            end_time = end_time.replace(tzinfo=timezone.utc)

        if start_time and now < start_time:
            status = "upcoming"
        elif end_time and now > end_time:
            status = "ended"
        else:
            status = "available"

        result.append({
            "id": exam.id,
            "title": exam.title,
            "description": exam.description,
            "subject": exam.subject,
            "duration_minutes": exam.duration_minutes,
            "start_time": exam.start_time,
            "end_time": exam.end_time,
            "status": status
        })

    return result


# =========================================================
# START EXAM - SINGLE ACTIVE SESSION + NO REATTEMPTS
# =========================================================

@router.post("/{exam_id}/start")
def start_exam(
    exam_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("student"))
):
    # Lock the exam row while checking and creating sessions
    exam = (
        db.query(Exam)
        .filter(Exam.id == exam_id)
        .with_for_update()
        .first()
    )

    if not exam:
        raise HTTPException(
            status_code=404,
            detail="Exam not found"
        )

    now = datetime.now(timezone.utc)

    start_time = exam.start_time
    end_time = exam.end_time

    if start_time and start_time.tzinfo is None:
        start_time = start_time.replace(tzinfo=timezone.utc)

    if end_time and end_time.tzinfo is None:
        end_time = end_time.replace(tzinfo=timezone.utc)

    if start_time and now < start_time:
        raise HTTPException(
            status_code=403,
            detail="Exam has not started yet"
        )

    if end_time and now > end_time:
        raise HTTPException(
            status_code=403,
            detail="Exam has ended"
        )

    # IMPORTANT: Check submitted sessions BEFORE active sessions.
    # This prevents a student from starting another attempt.
    submitted_session = (
        db.query(ExamSession)
        .filter(
            ExamSession.exam_id == exam_id,
            ExamSession.student_id == current_user.id,
            ExamSession.status == "submitted"
        )
        .first()
    )

    if submitted_session:
        raise HTTPException(
            status_code=403,
            detail="You have already submitted this exam. Reattempts are not allowed."
        )

    # Reuse an existing active session
    exam_session = (
        db.query(ExamSession)
        .filter(
            ExamSession.exam_id == exam_id,
            ExamSession.student_id == current_user.id,
            ExamSession.status == "in_progress"
        )
        .order_by(ExamSession.id.asc())
        .first()
    )

    # Create a session only when no active session exists
    if not exam_session:
        exam_session = ExamSession(
            exam_id=exam_id,
            student_id=current_user.id,
            status="in_progress"
        )

        db.add(exam_session)
        db.flush()

    db.commit()
    db.refresh(exam_session)

    token = create_exam_access_token(
        exam_id=exam_id,
        student_id=current_user.id,
        session_id=exam_session.id,
        duration_minutes=exam.duration_minutes
    )

    return {
        "message": "Exam started successfully",
        "exam_id": exam_id,
        "session_id": exam_session.id,
        "exam_access_token": token,
        "token_type": "bearer"
    }


# =========================================================
# GET RANDOMIZED QUESTION PAPER FOR A STUDENT
# =========================================================

@router.get("/{exam_id}/questions")
def get_student_exam_questions(
    exam_id: int,
    db: Session = Depends(get_db),
    exam_session=Depends(get_exam_access)
):
    if exam_session.exam_id != exam_id:
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this exam"
        )

    exam = db.query(Exam).filter(
        Exam.id == exam_id
    ).first()

    if not exam:
        raise HTTPException(
            status_code=404,
            detail="Exam not found"
        )

    exam_questions = db.query(ExamQuestion).filter(
        ExamQuestion.exam_id == exam_id
    ).order_by(ExamQuestion.question_order).all()

    question_ids = [
        item.question_id for item in exam_questions
    ]

    if exam.randomization_mode == "per_student":
        randomized_ids = randomize_questions(
            question_ids,
            exam_id,
            exam_session.student_id
        )
    else:
        randomized_ids = question_ids

    questions = db.query(Question).filter(
        Question.id.in_(randomized_ids),
        Question.is_active == True
    ).all() if randomized_ids else []

    question_map = {
        question.id: question for question in questions
    }

    options = db.query(QuestionOption).filter(
        QuestionOption.question_id.in_(randomized_ids)
    ).all() if randomized_ids else []

    options_map = {}

    for option in options:
        options_map.setdefault(option.question_id, []).append({
            "id": option.id,
            "option_text": option.option_text
        })

    marks_map = {
        item.question_id: item.marks
        for item in exam_questions
    }

    result = []

    for question_id in randomized_ids:
        question = question_map.get(question_id)

        if not question:
            continue

        result.append({
            "id": question.id,
            "question_text": question.question_text,
            "question_type": question.question_type.value,
            "subject": question.subject,
            "subject_tags": question.subject_tags,
            "difficulty": question.difficulty,
            "marks": marks_map[question_id],
            "negative_marks": (
                question.negative_marks
                if exam.negative_marking_enabled
                else 0
            ),
            "options": options_map.get(question_id, [])
        })

    return {
        "exam_id": exam.id,
        "session_id": exam_session.id,
        "duration_minutes": exam.duration_minutes,
        "questions": result,
        "subject": exam.subject,
        "negative_marking_enabled": exam.negative_marking_enabled,
        "webcam_monitoring_enabled": exam.webcam_monitoring_enabled,
        "gaze_tracking_enabled": exam.gaze_tracking_enabled,
        "gaze_sensitivity_threshold": exam.gaze_sensitivity_threshold,
        "max_tab_switch_warnings": exam.max_tab_switch_warnings,
    }


# =========================================================
# GET REMAINING EXAM TIME - SERVER SIDE
# =========================================================

@router.get("/{exam_id}/remaining-time")
def get_remaining_exam_time(
    exam_id: int,
    db: Session = Depends(get_db),
    exam_session=Depends(get_exam_access)
):
    if exam_session.exam_id != exam_id:
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this exam"
        )

    exam = db.query(Exam).filter(
        Exam.id == exam_id
    ).first()

    if not exam:
        raise HTTPException(
            status_code=404,
            detail="Exam not found"
        )

    started_at = exam_session.started_at

    if started_at is None:
        raise HTTPException(
            status_code=500,
            detail="Exam start time is unavailable"
        )

    if started_at.tzinfo is None:
        started_at = started_at.replace(
            tzinfo=timezone.utc
        )

    deadline = started_at.timestamp() + (
        exam.duration_minutes * 60
    )

    now = datetime.now(timezone.utc)

    if deadline <= now.timestamp():
        raise HTTPException(
            status_code=403,
            detail="Exam time has expired. Your exam was automatically submitted."
        )

    remaining_seconds = int(
        deadline - now.timestamp()
    )

    return {
        "exam_id": exam.id,
        "session_id": exam_session.id,
        "duration_minutes": exam.duration_minutes,
        "remaining_seconds": remaining_seconds,
        "status": exam_session.status
    }
