from sqlalchemy import Column, Integer, ForeignKey
from database.connection import Base


class ExamQuestion(Base):
    __tablename__ = "exam_questions"

    id = Column(Integer, primary_key=True, index=True)
    exam_id = Column(Integer, ForeignKey("exams.id"), nullable=False)
    question_id = Column(
        Integer,
        ForeignKey("question_bank.id"),
        nullable=False
    )
    question_order = Column(Integer, nullable=False)
    marks = Column(Integer, nullable=False)