
from sqlalchemy import (
    Column, Integer, Text, String,
    DateTime, ForeignKey, JSON, Float
)
from sqlalchemy.sql import func
from database.connection import Base


class Answer(Base):
    __tablename__ = "answers"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(
        Integer,
        ForeignKey("exam_sessions.id"),
        nullable=False
    )

    question_id = Column(
        Integer,
        ForeignKey("question_bank.id"),
        nullable=False
    )

    answer_text = Column(Text)
    selected_options = Column(JSON)

    # Original uploaded image
    image_path = Column(String(255))

    # Server-generated image thumbnail
    thumbnail_path = Column(String(255), nullable=True)

    # Text extracted from handwritten answer using OCR
    ocr_text = Column(Text, nullable=True)

    marks_awarded = Column(Float, nullable=True)
    feedback = Column(Text, nullable=True)

    evaluated_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True
    )

    evaluated_at = Column(
        DateTime(timezone=True),
        nullable=True
    )

    submitted_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
