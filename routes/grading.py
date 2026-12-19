from datetime import datetime, timezone
from pathlib import Path
import mimetypes
import os
from models.answer import Answer
from models.answer_annotation import AnswerAnnotation
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from database.connection import get_db
from models.user import User
from models.answer import Answer
from models.exam_session import ExamSession
from models.exam import Exam
from models.exam_question import ExamQuestion
from models.question import Question
from models.result import Result
from schemas.grading import (
    ManualGrade,
    AnnotationCreate,
    AnnotationUpdate,
)
from services.dependencies import require_roles
from services.subjective_evaluation import evaluate_subjective_answer


router = APIRouter(
    prefix="/grading",
    tags=["Manual Grading"]
)


# --------------------------------------------------
# HELPER: SECURELY FIND AN UPLOADED IMAGE
# --------------------------------------------------
def get_answer_image_file(image_path: str):
    project_root = Path(__file__).resolve().parent.parent

    upload_root = Path(
        os.getenv("UPLOAD_DIR", str(project_root / "uploads"))
    ).resolve()

    relative_path = image_path.replace("\\", "/")

    if not relative_path.startswith("uploads/"):
        raise HTTPException(
            status_code=403,
            detail="Invalid image path"
        )

    stored_file_path = relative_path[len("uploads/"):]

    image_file = (upload_root / stored_file_path).resolve()

    if upload_root not in image_file.parents:
        raise HTTPException(
            status_code=403,
            detail="Invalid image path"
        )

    if not image_file.is_file():
        raise HTTPException(
            status_code=404,
            detail="Image file not found"
        )

    return image_file


# --------------------------------------------------
# 1. GET ALL PENDING SUBJECTIVE ANSWERS
# --------------------------------------------------

@router.get("/pending")
def get_pending_answers(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):

    query = db.query(
        Answer,
        ExamSession,
        Exam,
        Question,
        ExamQuestion,
        User
    ).join(
        ExamSession,
        Answer.session_id == ExamSession.id
    ).join(
        Exam,
        Exam.id == ExamSession.exam_id
    ).join(
        Question,
        Question.id == Answer.question_id
    ).join(
        ExamQuestion,
        (ExamQuestion.exam_id == Exam.id) &
        (ExamQuestion.question_id == Question.id)
    ).join(
        User,
        User.id == ExamSession.student_id
    ).filter(
        ExamSession.status == "submitted",
        Answer.marks_awarded.is_(None),
        Question.question_type.in_([
            "short_answer",
            "long_answer",
            "image_upload"
        ])
    )

    # Examiners can view their own exams and Admin-created exams.
    # Admins can view all exams.
    if current_user.role != "admin":
        admin_ids = db.query(User.id).filter(
            User.role == "admin"
        )

        query = query.filter(
            (Exam.created_by == current_user.id) |
            (Exam.created_by.in_(admin_ids))
        )

    records = query.order_by(
        ExamSession.submitted_at.desc()
    ).all()

    pending_answers = []

    for answer, session, exam, question, exam_question, student in records:

        pending_answers.append({
            "answer_id": answer.id,
            "session_id": session.id,
            "student_id": student.id,
            "student_name": student.full_name,
            "student_email": student.email,
            "exam_id": exam.id,
            "exam_title": exam.title,
            "question_id": question.id,
            "question_text": question.question_text,
            "question_type": question.question_type.value,
            "answer_text": answer.answer_text,
            "selected_options": answer.selected_options,
            "image_path": answer.image_path,
            "thumbnail_path": answer.thumbnail_path,
            "ocr_text": answer.ocr_text,
            "maximum_marks": exam_question.marks,
            "marks_awarded": answer.marks_awarded,
            "feedback": answer.feedback,
            "submitted_at": session.submitted_at,
            "tab_switch_count": session.tab_switch_count or 0,
            "termination_reason": session.termination_reason
        })

    return {
        "total_pending": len(pending_answers),
        "answers": pending_answers
    }


# --------------------------------------------------
# 2. OFFLINE SUBJECTIVE ANSWER EVALUATION
# --------------------------------------------------

@router.post("/answers/{answer_id}/suggest-evaluation")
def suggest_answer_evaluation(
    answer_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):

    # Find the answer
    answer = db.query(Answer).filter(
        Answer.id == answer_id
    ).first()

    if not answer:
        raise HTTPException(
            status_code=404,
            detail="Answer not found"
        )

    # Find the exam session
    exam_session = db.query(ExamSession).filter(
        ExamSession.id == answer.session_id
    ).first()

    if not exam_session or exam_session.status != "submitted":
        raise HTTPException(
            status_code=400,
            detail="Exam session is not submitted"
        )

    # Find the exam
    exam = db.query(Exam).filter(
        Exam.id == exam_session.exam_id
    ).first()

    if not exam:
        raise HTTPException(
            status_code=404,
            detail="Exam not found"
        )

    # Examiners can access their own exams and Admin-created exams.
    if current_user.role != "admin":
        creator = db.query(User).filter(
            User.id == exam.created_by
        ).first()

        if exam.created_by != current_user.id and (
            not creator or creator.role != "admin"
        ):
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to access this exam"
            )

    # Find the question
    question = db.query(Question).filter(
        Question.id == answer.question_id
    ).first()

    if not question:
        raise HTTPException(
            status_code=404,
            detail="Question not found"
        )

    question_type = getattr(
        question.question_type,
        "value",
        question.question_type
    )

    if question_type not in [
        "short_answer",
        "long_answer",
        "image_upload"
    ]:
        raise HTTPException(
            status_code=400,
            detail="Only subjective answers can be evaluated"
        )

    # Find maximum marks for this exam question
    exam_question = db.query(ExamQuestion).filter(
        ExamQuestion.exam_id == exam.id,
        ExamQuestion.question_id == question.id
    ).first()

    if not exam_question:
        raise HTTPException(
            status_code=404,
            detail="Question is not part of this exam"
        )

    # Do not generate a new suggestion for an already graded answer
    if answer.marks_awarded is not None:
        raise HTTPException(
            status_code=400,
            detail="This answer has already been graded"
        )

    # Use typed answer first.
    # If it is an image answer, use OCR-extracted text.
    student_answer = (
        answer.answer_text
        if answer.answer_text and answer.answer_text.strip()
        else answer.ocr_text
    )

    if not student_answer or not student_answer.strip():
        raise HTTPException(
            status_code=400,
            detail="No answer text is available for evaluation"
        )

    # Perform offline rule-based evaluation
    evaluation = evaluate_subjective_answer(
        student_answer=student_answer,
        expected_answer=question.expected_answer,
        model_answer=question.model_answer,
        maximum_marks=exam_question.marks
    )

    # Return suggestions without saving final marks
    return {
        "message": "Offline evaluation suggestion generated successfully",
        "answer_id": answer.id,
        "question_id": question.id,
        "question_text": question.question_text,
        "answer_source": (
            "typed_answer"
            if answer.answer_text and answer.answer_text.strip()
            else "ocr_text"
        ),
        "student_answer": student_answer,
        "evaluation_method": "offline_keyword_matching",
        "suggested_marks": evaluation["suggested_marks"],
        "maximum_marks": evaluation["maximum_marks"],
        "match_percentage": evaluation["match_percentage"],
        "matched_key_points": evaluation["matched_key_points"],
        "missed_key_points": evaluation["missed_key_points"],
        "justification": evaluation["justification"],
        "requires_examiner_approval": True
    }


# --------------------------------------------------
# 3. MANUALLY GRADE A STUDENT ANSWER
# --------------------------------------------------

@router.put("/answers/{answer_id}")
def grade_answer(
    answer_id: int,
    grade_data: ManualGrade,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):

    # Find the submitted answer
    answer = db.query(Answer).filter(
        Answer.id == answer_id
    ).first()

    if not answer:
        raise HTTPException(
            status_code=404,
            detail="Answer not found"
        )

    # Find the exam session
    exam_session = db.query(ExamSession).filter(
        ExamSession.id == answer.session_id
    ).first()

    if not exam_session or exam_session.status != "submitted":
        raise HTTPException(
            status_code=400,
            detail="Exam session is not submitted"
        )

    # Find the exam
    exam = db.query(Exam).filter(
        Exam.id == exam_session.exam_id
    ).first()

    if not exam:
        raise HTTPException(
            status_code=404,
            detail="Exam not found"
        )

    # Examiners can access their own exams and Admin-created exams.
    if current_user.role != "admin":
        creator = db.query(User).filter(
            User.id == exam.created_by
        ).first()

        if exam.created_by != current_user.id and (
            not creator or creator.role != "admin"
        ):
            raise HTTPException(
                status_code=403,
                detail="You cannot grade this exam"
            )

    # Find the question
    question = db.query(Question).filter(
        Question.id == answer.question_id
    ).first()

    if not question:
        raise HTTPException(
            status_code=404,
            detail="Question not found"
        )

    question_type = getattr(
        question.question_type,
        "value",
        question.question_type
    )

    if question_type not in [
        "short_answer",
        "long_answer",
        "image_upload"
    ]:
        raise HTTPException(
            status_code=400,
            detail="Only subjective answers can be manually graded"
        )

    # Get maximum marks for this exam question
    exam_question = db.query(ExamQuestion).filter(
        ExamQuestion.exam_id == exam.id,
        ExamQuestion.question_id == question.id
    ).first()

    if not exam_question:
        raise HTTPException(
            status_code=404,
            detail="Question is not part of this exam"
        )

    # Validate awarded marks
    if grade_data.marks_awarded < 0:
        raise HTTPException(
            status_code=400,
            detail="Awarded marks cannot be negative"
        )

    if grade_data.marks_awarded > exam_question.marks:
        raise HTTPException(
            status_code=400,
            detail="Awarded marks cannot exceed maximum marks"
        )

    # Find the existing result
    result = db.query(Result).filter(
        Result.session_id == exam_session.id
    ).first()

    if not result:
        raise HTTPException(
            status_code=404,
            detail="Exam result not found"
        )

    # Update total obtained marks.
    # Preserve existing marks correctly, including zero and negative values.
    previous_marks = (
        answer.marks_awarded
        if answer.marks_awarded is not None
        else 0
    )

    result.obtained_marks = (
        result.obtained_marks
        - previous_marks
        + grade_data.marks_awarded
    )

    # Save examiner evaluation
    answer.marks_awarded = grade_data.marks_awarded
    answer.feedback = grade_data.feedback
    answer.evaluated_by = current_user.id
    answer.evaluated_at = datetime.now(timezone.utc)

    # Check whether all submitted subjective answers are evaluated
    subjective_answers = db.query(Answer).join(
        Question,
        Answer.question_id == Question.id
    ).filter(
        Answer.session_id == exam_session.id,
        Question.question_type.in_([
            "short_answer",
            "long_answer",
            "image_upload"
        ])
    ).all()

    all_evaluated = all(
        item.marks_awarded is not None
        for item in subjective_answers
    )

    result.status = (
        "evaluated"
        if all_evaluated
        else "pending"
    )

    # Permanently save changes
    db.commit()
    db.refresh(result)
    db.refresh(answer)

    return {
        "message": "Answer evaluated successfully",
        "answer_id": answer.id,
        "marks_awarded": answer.marks_awarded,
        "feedback": answer.feedback,
        "obtained_marks": result.obtained_marks,
        "evaluation_status": result.status
    }


# --------------------------------------------------
# 4. VIEW ORIGINAL UPLOADED STUDENT ANSWER IMAGE
# --------------------------------------------------

@router.get("/answers/{answer_id}/image")
def view_answer_image(
    answer_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):

    answer = db.query(Answer).filter(
        Answer.id == answer_id
    ).first()

    if not answer:
        raise HTTPException(
            status_code=404,
            detail="Answer not found"
        )

    if not answer.image_path:
        raise HTTPException(
            status_code=404,
            detail="No uploaded image found"
        )

    exam_session = db.query(ExamSession).filter(
        ExamSession.id == answer.session_id
    ).first()

    if not exam_session or exam_session.status != "submitted":
        raise HTTPException(
            status_code=400,
            detail="Exam session is not submitted"
        )

    exam = db.query(Exam).filter(
        Exam.id == exam_session.exam_id
    ).first()

    if not exam:
        raise HTTPException(
            status_code=404,
            detail="Exam not found"
        )

    if current_user.role != "admin":
        creator = db.query(User).filter(
            User.id == exam.created_by
        ).first()

        if exam.created_by != current_user.id and (
            not creator or creator.role != "admin"
        ):
            raise HTTPException(
                status_code=403,
                detail="You cannot view this answer image"
            )

    image_file = get_answer_image_file(answer.image_path)

    media_type, _ = mimetypes.guess_type(str(image_file))

    return FileResponse(
        path=str(image_file),
        media_type=media_type or "application/octet-stream"
    )


# --------------------------------------------------
# 5. VIEW THUMBNAIL OF STUDENT ANSWER IMAGE
# --------------------------------------------------

@router.get("/answers/{answer_id}/thumbnail")
def view_answer_thumbnail(
    answer_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):

    answer = db.query(Answer).filter(
        Answer.id == answer_id
    ).first()

    if not answer:
        raise HTTPException(
            status_code=404,
            detail="Answer not found"
        )

    if not answer.thumbnail_path:
        raise HTTPException(
            status_code=404,
            detail="No thumbnail found"
        )

    exam_session = db.query(ExamSession).filter(
        ExamSession.id == answer.session_id
    ).first()

    if not exam_session or exam_session.status != "submitted":
        raise HTTPException(
            status_code=400,
            detail="Exam session is not submitted"
        )

    exam = db.query(Exam).filter(
        Exam.id == exam_session.exam_id
    ).first()

    if not exam:
        raise HTTPException(
            status_code=404,
            detail="Exam not found"
        )

    if current_user.role != "admin":
        creator = db.query(User).filter(
            User.id == exam.created_by
        ).first()

        if exam.created_by != current_user.id and (
            not creator or creator.role != "admin"
        ):
            raise HTTPException(
                status_code=403,
                detail="You cannot view this answer thumbnail"
            )

    thumbnail_file = get_answer_image_file(
        answer.thumbnail_path
    )

    return FileResponse(
        path=str(thumbnail_file),
        media_type="image/jpeg"
    )

# --------------------------------------------------
# 6. HELPER: CHECK ANNOTATION ACCESS PERMISSIONS
# --------------------------------------------------

def get_annotation_access(
    answer_id: int,
    db: Session,
    current_user
):
    answer = db.query(Answer).filter(
        Answer.id == answer_id
    ).first()

    if not answer:
        raise HTTPException(
            status_code=404,
            detail="Answer not found"
        )

    if not answer.image_path:
        raise HTTPException(
            status_code=400,
            detail="This answer does not contain an uploaded image"
        )

    exam_session = db.query(ExamSession).filter(
        ExamSession.id == answer.session_id
    ).first()

    if not exam_session or exam_session.status != "submitted":
        raise HTTPException(
            status_code=400,
            detail="Exam session is not submitted"
        )

    exam = db.query(Exam).filter(
        Exam.id == exam_session.exam_id
    ).first()

    if not exam:
        raise HTTPException(
            status_code=404,
            detail="Exam not found"
        )

    if current_user.role != "admin":
        creator = db.query(User).filter(
            User.id == exam.created_by
        ).first()

        if exam.created_by != current_user.id and (
            not creator or creator.role != "admin"
        ):
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to access this exam"
            )

    return answer


# --------------------------------------------------
# 7. HELPER: CHECK ANNOTATION OWNERSHIP
# --------------------------------------------------

def get_annotation_for_edit(
    annotation_id: int,
    db: Session,
    current_user
):
    annotation = db.query(AnswerAnnotation).filter(
        AnswerAnnotation.id == annotation_id
    ).first()

    if not annotation:
        raise HTTPException(
            status_code=404,
            detail="Annotation not found"
        )

    # Check that the user can access the associated exam.
    get_annotation_access(
        annotation.answer_id,
        db,
        current_user
    )

    # Examiners can edit only their own annotations.
    if (
        current_user.role != "admin"
        and annotation.examiner_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="You can only edit annotations created by you"
        )

    return annotation


# --------------------------------------------------
# 8. GET SAVED ANNOTATIONS FOR AN ANSWER IMAGE
# --------------------------------------------------

@router.get("/answers/{answer_id}/annotations")
def get_answer_annotations(
    answer_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):
    get_annotation_access(
        answer_id,
        db,
        current_user
    )

    annotations = db.query(AnswerAnnotation).filter(
        AnswerAnnotation.answer_id == answer_id
    ).order_by(
        AnswerAnnotation.created_at.asc()
    ).all()

    return {
        "answer_id": answer_id,
        "total_annotations": len(annotations),
        "annotations": [
            {
                "id": item.id,
                "answer_id": item.answer_id,
                "examiner_id": item.examiner_id,
                "annotation_type": item.annotation_type,
                "x_position": item.x_position,
                "y_position": item.y_position,
                "annotation_text": item.annotation_text,
                "created_at": item.created_at,
                "updated_at": item.updated_at,
            }
            for item in annotations
        ]
    }


# --------------------------------------------------
# 9. CREATE AND SAVE AN IMAGE ANNOTATION
# --------------------------------------------------

@router.post("/answers/{answer_id}/annotations")
def create_answer_annotation(
    answer_id: int,
    annotation_data: AnnotationCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):
    get_annotation_access(
        answer_id,
        db,
        current_user
    )

    annotation = AnswerAnnotation(
        answer_id=answer_id,
        examiner_id=current_user.id,
        annotation_type=annotation_data.annotation_type,
        x_position=annotation_data.x_position,
        y_position=annotation_data.y_position,
        annotation_text=annotation_data.annotation_text,
    )

    db.add(annotation)
    db.commit()
    db.refresh(annotation)

    return {
        "message": "Annotation saved successfully",
        "annotation": {
            "id": annotation.id,
            "answer_id": annotation.answer_id,
            "examiner_id": annotation.examiner_id,
            "annotation_type": annotation.annotation_type,
            "x_position": annotation.x_position,
            "y_position": annotation.y_position,
            "annotation_text": annotation.annotation_text,
            "created_at": annotation.created_at,
            "updated_at": annotation.updated_at,
        }
    }


# --------------------------------------------------
# 10. UPDATE AN EXISTING IMAGE ANNOTATION
# --------------------------------------------------

@router.put("/annotations/{annotation_id}")
def update_answer_annotation(
    annotation_id: int,
    annotation_data: AnnotationUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):
    annotation = get_annotation_for_edit(
        annotation_id,
        db,
        current_user
    )

    annotation.annotation_type = annotation_data.annotation_type
    annotation.x_position = annotation_data.x_position
    annotation.y_position = annotation_data.y_position
    annotation.annotation_text = annotation_data.annotation_text

    annotation.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(annotation)

    return {
        "message": "Annotation updated successfully",
        "annotation": {
            "id": annotation.id,
            "answer_id": annotation.answer_id,
            "examiner_id": annotation.examiner_id,
            "annotation_type": annotation.annotation_type,
            "x_position": annotation.x_position,
            "y_position": annotation.y_position,
            "annotation_text": annotation.annotation_text,
            "created_at": annotation.created_at,
            "updated_at": annotation.updated_at,
        }
    }


# --------------------------------------------------
# 11. DELETE AN EXISTING IMAGE ANNOTATION
# --------------------------------------------------

@router.delete("/annotations/{annotation_id}")
def delete_answer_annotation(
    annotation_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):
    annotation = get_annotation_for_edit(
        annotation_id,
        db,
        current_user
    )

    db.delete(annotation)
    db.commit()

    return {
        "message": "Annotation deleted successfully",
        "annotation_id": annotation_id
    }
