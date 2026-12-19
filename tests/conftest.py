
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from database.connection import Base, get_db
from main import app


# Separate temporary SQLite test database
SQLALCHEMY_DATABASE_URL = "sqlite://"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)

TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


@pytest.fixture
def db():
    Base.metadata.create_all(bind=engine)

    database = TestingSessionLocal()

    try:
        yield database
    finally:
        database.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()

from models.user import User
from models.exam import Exam
from models.exam_session import ExamSession
from models.question import Question, QuestionType
from models.question_option import QuestionOption
from models.exam_question import ExamQuestion


@pytest.fixture
def exam_setup(db):
    # Create a student
    student = User(
        full_name="Test Student",
        email="teststudent@example.com",
        password_hash="test_hash",
        role="student",
        is_active=True
    )
    db.add(student)
    db.flush()

    # Create an examiner
    examiner = User(
        full_name="Test Examiner",
        email="examiner@example.com",
        password_hash="test_hash",
        role="examiner",
        is_active=True
    )
    db.add(examiner)
    db.flush()

    # Create an exam
    exam = Exam(
        title="Python API Test",
        duration_minutes=30,
        created_by=examiner.id
    )
    db.add(exam)
    db.flush()

    # Create an MCQ question
    question = Question(
        question_text="Which is a programming language?",
        question_type=QuestionType.MCQ,
        subject="Python",
        marks=5,
        negative_marks=1,
        is_active=True
    )
    db.add(question)
    db.flush()

    # Create options
    correct_option = QuestionOption(
        question_id=question.id,
        option_text="Python",
        is_correct=True
    )

    wrong_option = QuestionOption(
        question_id=question.id,
        option_text="HTML",
        is_correct=False
    )

    db.add_all([correct_option, wrong_option])
    db.flush()

    # Assign question to exam
    exam_question = ExamQuestion(
        exam_id=exam.id,
        question_id=question.id,
        question_order=1,
        marks=5
    )
    db.add(exam_question)

    # Create active exam session
    session = ExamSession(
        exam_id=exam.id,
        student_id=student.id,
        status="in_progress"
    )
    db.add(session)

    db.commit()

    return {
        "student": student,
        "exam": exam,
        "question": question,
        "correct_option": correct_option,
        "wrong_option": wrong_option,
        "session": session
    }

@pytest.fixture
def subjective_exam_setup(db):
    student = User(
        full_name="Subjective Test Student",
        email="subjective@example.com",
        password_hash="test_hash",
        role="student",
        is_active=True
    )
    db.add(student)
    db.flush()

    examiner = User(
        full_name="Subjective Test Examiner",
        email="subjective_examiner@example.com",
        password_hash="test_hash",
        role="examiner",
        is_active=True
    )
    db.add(examiner)
    db.flush()

    exam = Exam(
        title="Subjective Test",
        duration_minutes=30,
        created_by=examiner.id
    )
    db.add(exam)
    db.flush()

    question = Question(
        question_text="What is Python?",
        question_type=QuestionType.SHORT_ANSWER,
        subject="Python",
        marks=5,
        negative_marks=0,
        is_active=True
    )
    db.add(question)
    db.flush()

    db.add(
        ExamQuestion(
            exam_id=exam.id,
            question_id=question.id,
            question_order=1,
            marks=5
        )
    )

    session = ExamSession(
        exam_id=exam.id,
        student_id=student.id,
        status="in_progress"
    )
    db.add(session)
    db.commit()

    return {
        "student": student,
        "exam": exam,
        "question": question,
        "session": session
    }
