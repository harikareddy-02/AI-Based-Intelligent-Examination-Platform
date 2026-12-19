
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database.connection import get_db
from models.question import Question
from models.question_option import QuestionOption
from schemas.question import QuestionCreate, QuestionResponse
from services.dependencies import require_roles

router = APIRouter(prefix="/questions", tags=["Question Bank"])


@router.post("/", response_model=QuestionResponse)
def create_question(
    question_data: QuestionCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):
    new_question = Question(
        question_text=question_data.question_text,
        question_type=question_data.question_type,
        subject=question_data.subject,
        subject_tags=question_data.subject_tags,
        difficulty=question_data.difficulty,
        marks=question_data.marks,
        max_marks=question_data.max_marks,
        negative_marks=question_data.negative_marks,
        expected_answer=question_data.expected_answer,
        model_answer=question_data.model_answer
    )

    db.add(new_question)
    db.flush()

    for option in question_data.options:
        new_option = QuestionOption(
            question_id=new_question.id,
            option_text=option.option_text,
            is_correct=option.is_correct
        )
        db.add(new_option)

    db.commit()
    db.refresh(new_question)

    return new_question


@router.get("/", response_model=list[QuestionResponse])
def get_questions(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):
    return db.query(Question).filter(
        Question.is_active == True
    ).all()
