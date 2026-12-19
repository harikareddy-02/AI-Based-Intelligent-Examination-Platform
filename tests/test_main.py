from services.exam import randomize_questions
from fastapi.testclient import TestClient
from main import app
import pytest
from pydantic import ValidationError
from schemas.question import QuestionCreate
from schemas.exam import ExamCreate
client = TestClient(app)


def test_home():
    response = client.get("/")
    assert response.status_code == 200


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "Backend is running successfully"


def test_mcq_exactly_one_correct_option():
    question = QuestionCreate(
        question_text="Which is a programming language?",
        question_type="MCQ",
        marks=2,
        options=[
            {"option_text": "Python", "is_correct": True},
            {"option_text": "HTML", "is_correct": False}
        ]
    )

    assert question.question_type == "MCQ"


def test_mcq_multiple_correct_options_invalid():
    with pytest.raises(ValidationError):
        QuestionCreate(
            question_text="Which is a programming language?",
            question_type="MCQ",
            marks=2,
            options=[
                {"option_text": "Python", "is_correct": True},
                {"option_text": "Java", "is_correct": True}
            ]
        )


def test_image_upload_requires_max_marks():
    with pytest.raises(ValidationError):
        QuestionCreate(
            question_text="Upload your diagram",
            question_type="image_upload",
            marks=5
        )


def test_image_upload_with_max_marks_valid():
    question = QuestionCreate(
        question_text="Upload your diagram",
        question_type="image_upload",
        marks=5,
        max_marks=10
    )

    assert question.max_marks == 10

def test_exam_valid_configuration():
    exam = ExamCreate(
        title="Python Test",
        duration_minutes=60
    )
    assert exam.duration_minutes == 60


def test_exam_duration_must_be_positive():
    with pytest.raises(ValidationError):
        ExamCreate(
            title="Python Test",
            duration_minutes=0
        )


def test_exam_end_time_must_be_later():
    with pytest.raises(ValidationError):
        ExamCreate(
            title="Python Test",
            duration_minutes=60,
            start_time="2026-11-15T10:00:00",
            end_time="2026-11-15T09:00:00"
        )


def test_exam_valid_time_range():
    exam = ExamCreate(
        title="Python Test",
        duration_minutes=60,
        start_time="2026-11-15T09:00:00",
        end_time="2026-11-15T10:00:00"
    )
    assert exam.duration_minutes == 60
def test_randomization_is_deterministic():
    questions = [1, 2, 3, 4, 5, 6]

    first = randomize_questions(questions, 10, 101)
    second = randomize_questions(questions, 10, 101)

    assert first == second


def test_randomization_does_not_modify_original_list():
    questions = [1, 2, 3, 4, 5, 6]

    randomize_questions(questions, 10, 101)

    assert questions == [1, 2, 3, 4, 5, 6]