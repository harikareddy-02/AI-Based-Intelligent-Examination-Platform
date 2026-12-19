from sqlalchemy import Column, Integer, String, Boolean, ForeignKey
from database.connection import Base


class QuestionOption(Base):
    __tablename__ = "question_options"

    id = Column(Integer, primary_key=True, index=True)
    question_id = Column(
        Integer,
        ForeignKey("question_bank.id"),
        nullable=False
    )
    option_text = Column(String(500), nullable=False)
    is_correct = Column(Boolean, default=False)