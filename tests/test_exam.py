import pytest

from models.question import Question, QuestionType
from services.exam import select_exam_questions
from datetime import datetime, timezone, timedelta

from models.exam import Exam
from models.exam_question import ExamQuestion
from models.exam_session import ExamSession
from models.question import Question
from models.question_option import QuestionOption

from services.auth import create_access_token, create_exam_access_token


def get_headers(user):
    token = create_access_token({
        "sub": str(user.id),
        "role": user.role
    })
    return {"Authorization": f"Bearer {token}"}


def test_create_exam_success(client, exam_setup):
    examiner = exam_setup["student"]
    examiner.role = "examiner"

    response = client.post(
        "/exams/",
        json={
            "title": "Python Examination",
            "description": "Python fundamentals",
            "duration_minutes": 60,
            "question_ids": [exam_setup["question"].id]
        },
        headers=get_headers(examiner)
    )

    assert response.status_code == 200
    data = response.json()

    assert data["title"] == "Python Examination"
    assert data["duration_minutes"] == 60
    assert data["created_by"] == examiner.id


def test_student_cannot_create_exam(client, exam_setup):
    student = exam_setup["student"]

    response = client.post(
        "/exams/",
        json={
            "title": "Unauthorized Exam",
            "duration_minutes": 30,
            "question_ids": []
        },
        headers=get_headers(student)
    )

    assert response.status_code == 403


def test_create_exam_with_invalid_question(client, exam_setup):
    examiner = exam_setup["student"]
    examiner.role = "examiner"

    response = client.post(
        "/exams/",
        json={
            "title": "Invalid Exam",
            "duration_minutes": 30,
            "question_ids": [99999]
        },
        headers=get_headers(examiner)
    )

    assert response.status_code == 400


def test_get_exams_success(client, exam_setup):
    examiner = exam_setup["student"]
    examiner.role = "examiner"

    response = client.get(
        "/exams/",
        headers=get_headers(examiner)
    )

    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_student_cannot_view_all_exams(client, exam_setup):
    student = exam_setup["student"]

    response = client.get(
        "/exams/",
        headers=get_headers(student)
    )

    assert response.status_code == 403


def test_start_exam_success(client, exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]

    response = client.post(
        f"/exams/{exam.id}/start",
        headers=get_headers(student)
    )

    assert response.status_code == 200
    data = response.json()

    assert data["exam_id"] == exam.id
    assert data["session_id"] is not None
    assert data["exam_access_token"] is not None


def test_start_nonexistent_exam(client, exam_setup):
    student = exam_setup["student"]

    response = client.post(
        "/exams/99999/start",
        headers=get_headers(student)
    )

    assert response.status_code == 404


def test_start_exam_before_start_time(client, exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]

    exam.start_time = datetime.now(timezone.utc) + timedelta(hours=1)

    response = client.post(
        f"/exams/{exam.id}/start",
        headers=get_headers(student)
    )

    assert response.status_code == 403


def test_start_exam_after_end_time(client, exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]

    exam.end_time = datetime.now(timezone.utc) - timedelta(hours=1)

    response = client.post(
        f"/exams/{exam.id}/start",
        headers=get_headers(student)
    )

    assert response.status_code == 403


def test_start_exam_requires_student_role(client, exam_setup):
    examiner = exam_setup["student"]
    examiner.role = "examiner"

    response = client.post(
        f"/exams/{exam_setup['exam'].id}/start",
        headers=get_headers(examiner)
    )

    assert response.status_code == 403


def test_start_exam_reuses_existing_session(client, exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]

    response = client.post(
        f"/exams/{exam.id}/start",
        headers=get_headers(student)
    )

    assert response.status_code == 200
    assert response.json()["session_id"] == exam_setup["session"].id


def test_get_student_questions_success(client, exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]
    session = exam_setup["session"]

    from services.auth import create_exam_access_token

    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    response = client.get(
        f"/exams/{exam.id}/questions",
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200

    data = response.json()
    assert data["exam_id"] == exam.id
    assert len(data["questions"]) >= 1

    question = data["questions"][0]

    assert "question_text" in question
    assert "options" in question
    assert "is_correct" not in question
    assert "expected_answer" not in question
    assert "model_answer" not in question


def test_student_cannot_access_another_exam_questions(client, exam_setup):
    student = exam_setup["student"]
    session = exam_setup["session"]

    token = create_access_token({
        "sub": str(student.id),
        "role": "student"
    })

    response = client.get(
        f"/exams/{session.exam_id + 100}/questions",
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401


def test_get_questions_with_invalid_exam_token(client, exam_setup):
    student = exam_setup["student"]

    token = create_access_token({
        "sub": str(student.id),
        "role": "student"
    })

    response = client.get(
        f"/exams/{exam_setup['exam'].id}/questions",
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401

def test_automatic_question_selection_matches_both_distributions(db):

    questions = [
        Question(
            question_text="Easy MCQ",
            question_type=QuestionType.MCQ,
            subject="Python",
            difficulty="easy",
            marks=2,
            is_active=True
        ),
        Question(
            question_text="Easy Short Answer",
            question_type=QuestionType.SHORT_ANSWER,
            subject="Python",
            difficulty="easy",
            marks=3,
            is_active=True
        ),
        Question(
            question_text="Medium Short Answer",
            question_type=QuestionType.SHORT_ANSWER,
            subject="Python",
            difficulty="medium",
            marks=3,
            is_active=True
        )
    ]

    db.add_all(questions)
    db.commit()

    selected = select_exam_questions(
        db=db,
        subject="Python",
        difficulty_distribution={
            "easy": 2,
            "medium": 1
        },
        question_type_distribution={
            "MCQ": 1,
            "short_answer": 2
        }
    )

    assert len(selected) == 3

    difficulty_counts = {}
    type_counts = {}

    for question in selected:
        difficulty_counts[question.difficulty] = (
            difficulty_counts.get(question.difficulty, 0) + 1
        )

        question_type = question.question_type.value

        type_counts[question_type] = (
            type_counts.get(question_type, 0) + 1
        )

    assert difficulty_counts == {
        "easy": 2,
        "medium": 1
    }

    assert type_counts == {
        "MCQ": 1,
        "short_answer": 2
    }

    assert len({q.id for q in selected}) == 3


def test_automatic_selection_rejects_insufficient_questions(db):

    questions = [
        Question(
            question_text="Easy MCQ",
            question_type=QuestionType.MCQ,
            subject="Python",
            difficulty="easy",
            marks=2,
            is_active=True
        ),
        Question(
            question_text="Hard Short Answer",
            question_type=QuestionType.SHORT_ANSWER,
            subject="Python",
            difficulty="hard",
            marks=3,
            is_active=True
        )
    ]

    db.add_all(questions)
    db.commit()

    with pytest.raises(ValueError):
        select_exam_questions(
            db=db,
            subject="Python",
            difficulty_distribution={
                "easy": 1,
                "hard": 1
            },
            question_type_distribution={
                "MCQ": 2
            }
        )
def test_create_exam_with_automatic_selection(client, exam_setup, db):
    examiner = exam_setup["student"]
    examiner.role = "examiner"

    questions = [
        Question(
            question_text="Easy MCQ",
            question_type=QuestionType.MCQ,
            subject="Python",
            difficulty="easy",
            marks=2,
            is_active=True
        ),
        Question(
            question_text="Medium Short Answer",
            question_type=QuestionType.SHORT_ANSWER,
            subject="Python",
            difficulty="medium",
            marks=3,
            is_active=True
        )
    ]

    db.add_all(questions)
    db.commit()

    response = client.post(
        "/exams/",
        json={
            "title": "Automatic Python Exam",
            "subject": "Python",
            "duration_minutes": 60,
            "difficulty_distribution": {
                "easy": 1,
                "medium": 1
            },
            "question_type_distribution": {
                "MCQ": 1,
                "short_answer": 1
            }
        },
        headers=get_headers(examiner)
    )

    assert response.status_code == 200

    data = response.json()

    assert data["title"] == "Automatic Python Exam"

    exam_id = data["id"]

    assigned_questions = db.query(ExamQuestion).filter(
        ExamQuestion.exam_id == exam_id
    ).all()

    assert len(assigned_questions) == 2
def test_create_exam_with_insufficient_automatic_questions(
    client, exam_setup
):
    examiner = exam_setup["student"]
    examiner.role = "examiner"

    response = client.post(
        "/exams/",
        json={
            "title": "Insufficient Questions Exam",
            "subject": "Python",
            "duration_minutes": 60,
            "difficulty_distribution": {
                "hard": 2
            },
            "question_type_distribution": {
                "MCQ": 2
            }
        },
        headers=get_headers(examiner)
    )

    assert response.status_code == 400

    assert (
        response.json()["detail"]
        == "Not enough matching questions to satisfy both distributions"
    )

def get_exam_headers(student, exam, session):
    token = create_exam_access_token(
        exam_id=exam.id,
        student_id=student.id,
        session_id=session.id
    )

    return {
        "Authorization": f"Bearer {token}"
    }


def test_get_remaining_time_success(client, exam_setup):
    student = exam_setup["student"]
    exam = exam_setup["exam"]
    session = exam_setup["session"]

    response = client.get(
        f"/exams/{exam.id}/remaining-time",
        headers=get_exam_headers(student, exam, session)
    )

    assert response.status_code == 200

    data = response.json()

    assert data["exam_id"] == exam.id
    assert data["session_id"] == session.id
    assert data["duration_minutes"] == exam.duration_minutes
    assert 0 < data["remaining_seconds"] <= exam.duration_minutes * 60
    assert data["status"] == "in_progress"


def test_remaining_time_rejects_invalid_exam_token(
    client, exam_setup
):
    student = exam_setup["student"]
    exam = exam_setup["exam"]

    # Normal login token is not an exam access token
    token = create_access_token({
        "sub": str(student.id),
        "role": "student"
    })

    response = client.get(
        f"/exams/{exam.id}/remaining-time",
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401


def test_student_cannot_access_another_exam_remaining_time(
    client, exam_setup
):
    student = exam_setup["student"]
    exam = exam_setup["exam"]
    session = exam_setup["session"]

    response = client.get(
        f"/exams/{exam.id + 100}/remaining-time",
        headers=get_exam_headers(student, exam, session)
    )

    assert response.status_code == 403


def test_remaining_time_expired_session(
    client, exam_setup, db
):
    student = exam_setup["student"]
    exam = exam_setup["exam"]
    session = exam_setup["session"]

    # Set the session start time before its deadline
    session.started_at = (
        datetime.now(timezone.utc)
        - timedelta(minutes=exam.duration_minutes + 1)
    )

    db.commit()

    response = client.get(
        f"/exams/{exam.id}/remaining-time",
        headers=get_exam_headers(student, exam, session)
    )

    assert response.status_code == 403

    assert (
        response.json()["detail"]
        == "Exam time has expired. Your exam was automatically submitted."
    )
