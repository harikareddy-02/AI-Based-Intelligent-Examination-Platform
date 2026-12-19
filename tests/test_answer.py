
import os
import io
import pytest

from PIL import Image
from pydantic import ValidationError

from models.question import Question, QuestionType
from models.exam_question import ExamQuestion
from models.answer import Answer
from models.result import Result
from models.exam_session import ExamSession

from schemas.answer import AnswerSubmit
from services.auth import create_exam_access_token


def create_image_question(db, exam_setup):
    question = Question(
        question_text="Upload your handwritten solution",
        question_type=QuestionType.IMAGE_UPLOAD,
        subject="Python",
        difficulty="easy",
        marks=5,
        max_marks=5,
        is_active=True
    )

    db.add(question)
    db.flush()

    exam_question = ExamQuestion(
        exam_id=exam_setup["exam"].id,
        question_id=question.id,
        question_order=2,
        marks=5
    )

    db.add(exam_question)
    db.commit()

    return question


# --------------------------------------------------
# ANSWER SCHEMA TESTS
# --------------------------------------------------

def test_answer_submit_with_text():
    answer = AnswerSubmit(
        answer_text="Python is a programming language.",
        selected_options=[]
    )

    assert answer.answer_text == "Python is a programming language."


def test_answer_submit_with_selected_options():
    answer = AnswerSubmit(
        selected_options=[1]
    )

    assert answer.selected_options == [1]


def test_answer_submit_with_both_fields():
    answer = AnswerSubmit(
        answer_text="Sample answer",
        selected_options=[1, 2]
    )

    assert answer.answer_text == "Sample answer"
    assert answer.selected_options == [1, 2]


def test_answer_submit_empty_defaults():
    answer = AnswerSubmit()

    assert answer.answer_text is None
    assert answer.selected_options == []


def test_test_database_connection(db):
    from sqlalchemy import text

    result = db.execute(text("SELECT 1")).scalar()

    assert result == 1


# --------------------------------------------------
# OBJECTIVE ANSWER TESTS
# --------------------------------------------------

def test_submit_mcq_answer_success(client, db, exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]
    question = exam_setup["question"]
    session = exam_setup["session"]
    correct_option = exam_setup["correct_option"]

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    response = client.post(
        f"/answers/{question.id}",
        json={
            "selected_options": [correct_option.id]
        },
        headers=headers
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Answer saved successfully"

    saved_answer = db.query(Answer).filter(
        Answer.session_id == session.id,
        Answer.question_id == question.id
    ).first()

    assert saved_answer is not None
    assert saved_answer.selected_options == [correct_option.id]


def test_submit_invalid_option_rejected(client, exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]
    question = exam_setup["question"]
    session = exam_setup["session"]

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    response = client.post(
        f"/answers/{question.id}",
        json={
            "selected_options": [9999]
        },
        headers=headers
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "One or more selected options are invalid"
    )


def test_mcq_rejects_multiple_options(client, exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]
    question = exam_setup["question"]
    session = exam_setup["session"]

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    response = client.post(
        f"/answers/{question.id}",
        json={
            "selected_options": [
                exam_setup["correct_option"].id,
                exam_setup["wrong_option"].id
            ]
        },
        headers=headers
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "MCQ requires exactly one selected option"
    )


def test_duplicate_options_rejected(client, exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]
    question = exam_setup["question"]
    session = exam_setup["session"]
    correct_option = exam_setup["correct_option"]

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    response = client.post(
        f"/answers/{question.id}",
        json={
            "selected_options": [
                correct_option.id,
                correct_option.id
            ]
        },
        headers=headers
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Duplicate option IDs are not allowed"
    )


# --------------------------------------------------
# SUBJECTIVE ANSWER TESTS
# --------------------------------------------------

def test_submit_short_answer_success(client, db, subjective_exam_setup):
    student = subjective_exam_setup["student"]
    exam = subjective_exam_setup["exam"]
    question = subjective_exam_setup["question"]
    session = subjective_exam_setup["session"]

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    answer_text = "Python is a high-level programming language."

    response = client.post(
        f"/answers/{question.id}",
        json={
            "answer_text": answer_text
        },
        headers=headers
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Answer saved successfully"

    saved_answer = db.query(Answer).filter(
        Answer.session_id == session.id,
        Answer.question_id == question.id
    ).first()

    assert saved_answer is not None
    assert saved_answer.answer_text == answer_text


def test_empty_short_answer_rejected(client, subjective_exam_setup):
    student = subjective_exam_setup["student"]
    exam = subjective_exam_setup["exam"]
    question = subjective_exam_setup["question"]
    session = subjective_exam_setup["session"]

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    response = client.post(
        f"/answers/{question.id}",
        json={
            "answer_text": "   "
        },
        headers=headers
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Answer text is required"


def test_short_answer_word_limit_rejected(
    client, subjective_exam_setup
):
    student = subjective_exam_setup["student"]
    exam = subjective_exam_setup["exam"]
    question = subjective_exam_setup["question"]
    session = subjective_exam_setup["session"]

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    answer_text = " ".join(["Python"] * 151)

    response = client.post(
        f"/answers/{question.id}",
        json={
            "answer_text": answer_text
        },
        headers=headers
    )

    assert response.status_code == 400


def test_update_existing_short_answer(client, db, subjective_exam_setup):
    student = subjective_exam_setup["student"]
    exam = subjective_exam_setup["exam"]
    question = subjective_exam_setup["question"]
    session = subjective_exam_setup["session"]

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    # Submit the first answer
    client.post(
        f"/answers/{question.id}",
        json={"answer_text": "Python is a language."},
        headers=headers
    )

    # Update the answer
    updated_text = "Python is a high-level programming language."

    response = client.post(
        f"/answers/{question.id}",
        json={"answer_text": updated_text},
        headers=headers
    )

    assert response.status_code == 200

    # Verify that the existing record was updated
    saved_answers = db.query(Answer).filter(
        Answer.session_id == session.id,
        Answer.question_id == question.id
    ).all()

    assert len(saved_answers) == 1
    assert saved_answers[0].answer_text == updated_text


def test_submit_long_answer_success(client, db, subjective_exam_setup):
    student = subjective_exam_setup["student"]
    exam = subjective_exam_setup["exam"]
    question = subjective_exam_setup["question"]
    session = subjective_exam_setup["session"]

    # Change the existing subjective question to long_answer
    question.question_type = QuestionType.LONG_ANSWER
    db.commit()

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    answer_text = (
        "Python is a high-level, interpreted programming language. "
        "It supports object-oriented programming and is widely used "
        "in data science, machine learning, web development and automation."
    )

    response = client.post(
        f"/answers/{question.id}",
        json={
            "answer_text": answer_text
        },
        headers=headers
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Answer saved successfully"

    saved_answer = db.query(Answer).filter(
        Answer.session_id == session.id,
        Answer.question_id == question.id
    ).first()

    assert saved_answer is not None
    assert saved_answer.answer_text == answer_text


def test_long_answer_word_limit_rejected(
    client, db, subjective_exam_setup
):
    student = subjective_exam_setup["student"]
    exam = subjective_exam_setup["exam"]
    question = subjective_exam_setup["question"]
    session = subjective_exam_setup["session"]

    question.question_type = QuestionType.LONG_ANSWER
    db.commit()

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    answer_text = " ".join(["Python"] * 1001)

    response = client.post(
        f"/answers/{question.id}",
        json={
            "answer_text": answer_text
        },
        headers=headers
    )

    assert response.status_code == 400


# --------------------------------------------------
# EXAM SUBMISSION AND EVALUATION TESTS
# --------------------------------------------------

def test_submit_exam_success(client, db, exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]
    question = exam_setup["question"]
    session = exam_setup["session"]
    correct_option = exam_setup["correct_option"]

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    # First save the correct answer
    answer_response = client.post(
        f"/answers/{question.id}",
        json={
            "selected_options": [correct_option.id]
        },
        headers=headers
    )

    assert answer_response.status_code == 200

    # Submit the exam
    response = client.post(
        "/answers/submit",
        headers=headers
    )

    assert response.status_code == 200

    data = response.json()

    assert data["message"] == "Exam submitted successfully"
    assert data["total_marks"] == 5
    assert data["obtained_marks"] == 5
    assert data["evaluation_status"] == "evaluated"

    # Verify result was created
    result = db.query(Result).filter(
        Result.session_id == session.id
    ).first()

    assert result is not None
    assert result.obtained_marks == 5

    # Verify exam session was closed
    db.refresh(session)
    assert session.status == "submitted"
    assert session.submitted_at is not None


def test_incorrect_answer_negative_marking(client, db, exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]
    question = exam_setup["question"]
    session = exam_setup["session"]
    wrong_option = exam_setup["wrong_option"]

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    # Submit an incorrect answer
    answer_response = client.post(
        f"/answers/{question.id}",
        json={
            "selected_options": [wrong_option.id]
        },
        headers=headers
    )

    assert answer_response.status_code == 200

    # Submit the exam
    response = client.post(
        "/answers/submit",
        headers=headers
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_marks"] == 5
    assert data["obtained_marks"] == -1
    assert data["evaluation_status"] == "evaluated"

    # Verify individual question marks
    saved_answer = db.query(Answer).filter(
        Answer.session_id == session.id,
        Answer.question_id == question.id
    ).first()

    assert saved_answer is not None
    assert saved_answer.marks_awarded == -1
    assert saved_answer.feedback == "Incorrect answer"


def test_subjective_exam_pending_evaluation(
    client, db, subjective_exam_setup
):
    student = subjective_exam_setup["student"]
    exam = subjective_exam_setup["exam"]
    question = subjective_exam_setup["question"]
    session = subjective_exam_setup["session"]

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    # Submit a short answer
    answer_response = client.post(
        f"/answers/{question.id}",
        json={
            "answer_text": "Python is a high-level programming language."
        },
        headers=headers
    )

    assert answer_response.status_code == 200

    # Submit the exam
    response = client.post(
        "/answers/submit",
        headers=headers
    )

    assert response.status_code == 200

    data = response.json()

    assert data["message"] == "Exam submitted successfully"
    assert data["total_marks"] == 5
    assert data["obtained_marks"] == 0
    assert data["evaluation_status"] == "pending"

    # Verify result in the database
    result = db.query(Result).filter(
        Result.session_id == session.id
    ).first()

    assert result is not None
    assert result.status == "pending"

    # Verify that the exam session is closed
    db.refresh(session)

    assert session.status == "submitted"
    assert session.submitted_at is not None


# --------------------------------------------------
# IMAGE ANSWER UPLOAD TESTS
# --------------------------------------------------

def test_image_upload_success(client, db, exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]
    session = exam_setup["session"]

    question = create_image_question(db, exam_setup)

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    image_buffer = io.BytesIO()

    Image.new("RGB", (2, 2), color="white").save(
        image_buffer,
        format="PNG"
    )

    png_data = image_buffer.getvalue()

    response = client.post(
        f"/answers/{question.id}/upload-image",
        files={
            "file": ("answer.png", png_data, "image/png")
        },
        headers=headers
    )

    assert response.status_code == 200
    assert response.json()["message"] == (
        "Image answer uploaded successfully"
    )

    saved_answer = db.query(Answer).filter(
        Answer.session_id == session.id,
        Answer.question_id == question.id
    ).first()

    assert saved_answer is not None

    # Verify original image
    assert saved_answer.image_path is not None
    assert os.path.exists(saved_answer.image_path)

    # Verify generated thumbnail
    assert saved_answer.thumbnail_path is not None
    assert os.path.exists(saved_answer.thumbnail_path)

    # Clean up uploaded files
    if os.path.exists(saved_answer.image_path):
        os.remove(saved_answer.image_path)

    if os.path.exists(saved_answer.thumbnail_path):
        os.remove(saved_answer.thumbnail_path)


def test_invalid_image_upload_rejected(client, db, exam_setup):
    question = create_image_question(db, exam_setup)

    token = create_exam_access_token(
        exam_id=exam_setup["exam"].id,
        student_id=exam_setup["student"].id,
        session_id=exam_setup["session"].id
    )

    response = client.post(
        f"/answers/{question.id}/upload-image",
        files={
            "file": ("document.txt", b"This is not an image", "text/plain")
        },
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Only valid JPG, PNG, and WEBP images are allowed"
    )


def test_oversized_image_upload_rejected(client, db, exam_setup):
    question = create_image_question(db, exam_setup)

    token = create_exam_access_token(
        exam_id=exam_setup["exam"].id,
        student_id=exam_setup["student"].id,
        session_id=exam_setup["session"].id
    )

    large_image = (
        b"\x89PNG\r\n\x1a\n"
        + b"x" * (5 * 1024 * 1024)
    )

    response = client.post(
        f"/answers/{question.id}/upload-image",
        files={
            "file": ("large.png", large_image, "image/png")
        },
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Image size must not exceed 5 MB"
    )


def test_image_upload_rejected_for_mcq(client, exam_setup):
    question = exam_setup["question"]

    token = create_exam_access_token(
        exam_id=exam_setup["exam"].id,
        student_id=exam_setup["student"].id,
        session_id=exam_setup["session"].id
    )

    response = client.post(
        f"/answers/{question.id}/upload-image",
        files={
            "file": (
                "answer.png",
                b"\x89PNG\r\n\x1a\n" + b"\x00" * 16,
                "image/png"
            )
        },
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "This question does not accept image uploads"
    )


def test_image_upload_for_question_outside_exam_rejected(
    client, db, exam_setup
):
    question = Question(
        question_text="External image question",
        question_type=QuestionType.IMAGE_UPLOAD,
        subject="Python",
        difficulty="easy",
        marks=5,
        max_marks=5,
        is_active=True
    )

    db.add(question)
    db.commit()

    token = create_exam_access_token(
        exam_id=exam_setup["exam"].id,
        student_id=exam_setup["student"].id,
        session_id=exam_setup["session"].id
    )

    response = client.post(
        f"/answers/{question.id}/upload-image",
        files={
            "file": (
                "answer.png",
                b"\x89PNG\r\n\x1a\n" + b"\x00" * 16,
                "image/png"
            )
        },
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Question does not belong to this exam"
    )
