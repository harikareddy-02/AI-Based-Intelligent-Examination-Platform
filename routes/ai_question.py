
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import ValidationError

from database.connection import get_db
from models.question import Question
from models.question_option import QuestionOption

from schemas.ai_question import AIQuestionGenerationRequest
from schemas.question import QuestionCreate, QuestionResponse

from services.ai_question_generator import generate_questions
from services.dependencies import require_roles


router = APIRouter(
    prefix="/ai-questions",
    tags=["AI Question Generation"]
)


@router.post(
    "/generate",
    response_model=list[QuestionResponse],
    status_code=status.HTTP_201_CREATED
)
def generate_and_save_questions(
    request: AIQuestionGenerationRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("examiner", "admin"))
):

    # Step 1: Generate questions using OpenAI
    try:
        generated_batch = generate_questions(request)

    except ValueError as error:
        raise HTTPException(
            status_code=503,
            detail=str(error)
        )

    except Exception as error:
        print("OPENAI GENERATION ERROR:", repr(error))

        raise HTTPException(
            status_code=502,
            detail="Unable to generate questions using OpenAI"
        )

    # Step 2: Validate all generated questions
    validated_questions = []

    try:
        for generated in generated_batch.questions:

            question_data = QuestionCreate(
                question_text=generated.question_text,
                question_type=generated.question_type,
                subject=request.subject,
                subject_tags=generated.subject_tags,
                difficulty=request.difficulty,
                marks=request.marks,
                negative_marks=request.negative_marks,
                expected_answer=generated.expected_answer,
                model_answer=generated.model_answer,
                options=generated.options
            )

            validated_questions.append(question_data)

    except ValidationError as error:
        raise HTTPException(
            status_code=502,
            detail={
                "message": "OpenAI generated invalid question data",
                "errors": error.errors()
            }
        )

    # Step 3: Save questions and options
    saved_questions = []

    try:
        for question_data in validated_questions:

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

            saved_questions.append(new_question)

        db.commit()

        for question in saved_questions:
            db.refresh(question)

        return saved_questions

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Failed to save generated questions"
        )
