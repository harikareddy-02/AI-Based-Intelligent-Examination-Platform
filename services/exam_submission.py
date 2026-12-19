
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from models.answer import Answer
from models.question import Question
from models.question_option import QuestionOption
from models.exam_question import ExamQuestion
from models.exam_session import ExamSession
from models.result import Result


def submit_exam_session(db: Session, exam_session: ExamSession):

    # Prevent duplicate submission
    if exam_session.status != "in_progress":
        return None

    # Get all questions belonging to this exam
    exam_questions = db.query(ExamQuestion).filter(
        ExamQuestion.exam_id == exam_session.exam_id
    ).all()

    if not exam_questions:
        raise ValueError("This exam has no questions")

    # Get all submitted answers
    answers = db.query(Answer).filter(
        Answer.session_id == exam_session.id
    ).all()

    answer_map = {
        answer.question_id: answer
        for answer in answers
    }

    total_marks = 0
    obtained_marks = 0
    manual_evaluation_required = False

    for exam_question in exam_questions:

        question = db.query(Question).filter(
            Question.id == exam_question.question_id
        ).first()

        if not question:
            continue

        question_type = getattr(
            question.question_type,
            "value",
            question.question_type
        )

        question_marks = exam_question.marks
        total_marks += question_marks

        answer = answer_map.get(question.id)

        # Subjective questions require manual evaluation
        if question_type in [
            "short_answer",
            "long_answer",
            "image_upload"
        ]:

            manual_evaluation_required = True
            continue

        # Unanswered objective questions receive zero marks
        if not answer:
            continue

        # Get selected option IDs
        selected_ids = set(answer.selected_options or [])

        # Get correct option IDs
        correct_options = db.query(QuestionOption).filter(
            QuestionOption.question_id == question.id,
            QuestionOption.is_correct == True
        ).all()

        correct_ids = {
            option.id for option in correct_options
        }

        # Compare selected options with correct options
        if selected_ids == correct_ids and correct_ids:

            question_score = question_marks
            answer.feedback = "Correct answer"

        else:

            question_score = -question.negative_marks
            answer.feedback = "Incorrect answer"

        # Save individual question score
        answer.marks_awarded = question_score

        # Add question score to total
        obtained_marks += question_score

    # Create final result
    result = Result(
        session_id=exam_session.id,
        student_id=exam_session.student_id,
        total_marks=total_marks,
        obtained_marks=obtained_marks,
        status=(
            "pending"
            if manual_evaluation_required
            else "evaluated"
        )
    )

    db.add(result)

    # Close the exam session
    exam_session.status = "submitted"
    exam_session.submitted_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(result)

    return result
