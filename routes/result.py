
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from models.answer import Answer
from models.question import Question
from database.connection import get_db
from models.result import Result
from models.exam_session import ExamSession
from models.exam import Exam
from models.user import User
from services.dependencies import require_roles


router = APIRouter(
    prefix="/results",
    tags=["Results"]
)


# Student: View all personal examination results
@router.get("/my")
def get_my_results(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("student"))
):
    results = (
        db.query(Result, ExamSession, Exam)
        .join(
            ExamSession,
            Result.session_id == ExamSession.id
        )
        .join(
            Exam,
            ExamSession.exam_id == Exam.id
        )
        .filter(Result.student_id == current_user.id)
        .order_by(Result.id.desc())
        .all()
    )

    response = []

    for result, exam_session, exam in results:
        answers = (
            db.query(Answer, Question)
            .join(
                Question,
                Answer.question_id == Question.id
            )
            .filter(Answer.session_id == exam_session.id)
            .all()
        )

        question_results = []

        for answer, question in answers:
            question_results.append({
                "question_id": question.id,
                "question_text": question.question_text,
                "question_type": (
                    question.question_type.value
                    if hasattr(question.question_type, "value")
                    else question.question_type
                ),
                "maximum_marks": question.marks,
                "marks_awarded": answer.marks_awarded,
                "answer_text": answer.answer_text or answer.ocr_text,
                "selected_options": answer.selected_options,
                "feedback": answer.feedback,
                "evaluation_status": (
                    "evaluated"
                    if answer.marks_awarded is not None
                    else "pending"
                )
            })

        # Calculate cohort percentile for evaluated results
        cohort_percentile = None
        cohort_size = 0

        if result.status == "evaluated":
            cohort_scores = (
                db.query(Result.obtained_marks)
                .join(
                    ExamSession,
                    Result.session_id == ExamSession.id
                )
                .filter(
                    ExamSession.exam_id == exam.id,
                    Result.status == "evaluated",
                    Result.obtained_marks.isnot(None)
                )
                .all()
            )

            scores = [score[0] for score in cohort_scores]
            cohort_size = len(scores)

            if cohort_size > 0:
                below = sum(
                    1 for score in scores
                    if score < result.obtained_marks
                )

                equal = sum(
                    1 for score in scores
                    if score == result.obtained_marks
                )

                cohort_percentile = round(
                    ((below + 0.5 * equal) / cohort_size) * 100,
                    2
                )

        response.append({
            "result_id": result.id,
            "session_id": exam_session.id,
            "exam_id": exam.id,
            "exam_title": exam.title,
            "total_marks": result.total_marks,
            "obtained_marks": result.obtained_marks,
            "evaluation_status": result.status,
            "evaluated_at": result.evaluated_at,
            "cohort_percentile": cohort_percentile,
            "cohort_size": cohort_size,
            "question_results": question_results
        })

    return response


# Examiner/Admin: View a particular exam result
@router.get("/{session_id}")
def get_exam_result(
    session_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):
    exam_session = db.query(ExamSession).filter(
        ExamSession.id == session_id
    ).first()

    if not exam_session:
        raise HTTPException(
            status_code=404,
            detail="Exam session not found"
        )

    exam = db.query(Exam).filter(
        Exam.id == exam_session.exam_id
    ).first()

    if not exam:
        raise HTTPException(
            status_code=404,
            detail="Exam not found"
        )

    if current_user.role == "examiner":
        if exam.created_by != current_user.id:
            creator = db.query(User).filter(
                User.id == exam.created_by
            ).first()

            if not creator or creator.role != "admin":
                raise HTTPException(
                    status_code=403,
                    detail="You cannot view this exam result"
                )

    result = db.query(Result).filter(
        Result.session_id == session_id
    ).first()

    if not result:
        raise HTTPException(
            status_code=404,
            detail="Exam result not found"
        )

    return {
        "result_id": result.id,
        "session_id": result.session_id,
        "exam_id": exam.id,
        "exam_title": exam.title,
        "student_id": result.student_id,
        "total_marks": result.total_marks,
        "obtained_marks": result.obtained_marks,
        "evaluation_status": result.status,
        "evaluated_at": result.evaluated_at,
        "tab_switch_count": exam_session.tab_switch_count or 0,
        "termination_reason": exam_session.termination_reason
    }
