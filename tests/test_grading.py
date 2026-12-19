
from models.answer import Answer
from models.result import Result
from models.user import User
from services.auth import create_access_token


def prepare_grading_data(db, setup):
    student = setup["student"]
    exam = setup["exam"]
    question = setup["question"]
    session = setup["session"]

    session.status = "submitted"

    answer = Answer(
        session_id=session.id,
        question_id=question.id,
        answer_text="Python is a programming language."
    )
    db.add(answer)

    result = Result(
        session_id=session.id,
        student_id=student.id,
        total_marks=5,
        obtained_marks=0,
        status="pending"
    )
    db.add(result)

    db.commit()
    db.refresh(answer)

    return answer, result


def get_examiner_headers(examiner):
    token = create_access_token({
        "sub": str(examiner.id),
        "role": examiner.role
    })

    return {"Authorization": f"Bearer {token}"}


def test_manual_grading_success(client, db, subjective_exam_setup):
    setup = subjective_exam_setup
    answer, result = prepare_grading_data(db, setup)

    examiner = db.query(User).filter(
        User.email == "subjective_examiner@example.com"
    ).first()

    headers = get_examiner_headers(examiner)

    response = client.put(
        f"/grading/answers/{answer.id}",
        json={
            "marks_awarded": 4,
            "feedback": "Good explanation"
        },
        headers=headers
    )

    assert response.status_code == 200

    data = response.json()

    assert data["message"] == "Answer evaluated successfully"
    assert data["marks_awarded"] == 4
    assert data["obtained_marks"] == 4
    assert data["evaluation_status"] == "evaluated"

    db.refresh(answer)
    assert answer.feedback == "Good explanation"
    assert answer.evaluated_by == examiner.id
    assert answer.evaluated_at is not None


def test_grading_marks_cannot_exceed_maximum(
    client, db, subjective_exam_setup
):
    setup = subjective_exam_setup
    answer, result = prepare_grading_data(db, setup)

    examiner = db.query(User).filter(
        User.email == "subjective_examiner@example.com"
    ).first()

    headers = get_examiner_headers(examiner)

    response = client.put(
        f"/grading/answers/{answer.id}",
        json={
            "marks_awarded": 10,
            "feedback": "Excellent"
        },
        headers=headers
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Awarded marks cannot exceed maximum marks"
    )


def test_grading_unsubmitted_exam_rejected(
    client, db, subjective_exam_setup
):
    setup = subjective_exam_setup
    answer, result = prepare_grading_data(db, setup)

    setup["session"].status = "in_progress"
    db.commit()

    examiner = db.query(User).filter(
        User.email == "subjective_examiner@example.com"
    ).first()

    headers = get_examiner_headers(examiner)

    response = client.put(
        f"/grading/answers/{answer.id}",
        json={"marks_awarded": 3},
        headers=headers
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Exam session is not submitted"


def test_student_cannot_grade_answer(
    client, db, subjective_exam_setup
):
    setup = subjective_exam_setup
    answer, result = prepare_grading_data(db, setup)

    headers = get_examiner_headers(setup["student"])

    response = client.put(
        f"/grading/answers/{answer.id}",
        json={"marks_awarded": 3},
        headers=headers
    )

    assert response.status_code == 403


def test_examiner_cannot_grade_another_examiners_exam(
    client, db, subjective_exam_setup
):
    setup = subjective_exam_setup
    answer, result = prepare_grading_data(db, setup)

    another_examiner = User(
        full_name="Another Examiner",
        email="another_examiner@example.com",
        password_hash="test_hash",
        role="examiner",
        is_active=True
    )

    db.add(another_examiner)
    db.commit()
    db.refresh(another_examiner)

    headers = get_examiner_headers(another_examiner)

    response = client.put(
        f"/grading/answers/{answer.id}",
        json={"marks_awarded": 3},
        headers=headers
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "You cannot grade this exam"
    )

def test_nonexistent_answer_rejected(db, client, subjective_exam_setup):
    examiner = db.query(User).filter(
        User.email == "subjective_examiner@example.com"
    ).first()

    headers = get_examiner_headers(examiner)

    response = client.put(
        "/grading/answers/99999",
        json={"marks_awarded": 3},
        headers=headers
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Answer not found"


