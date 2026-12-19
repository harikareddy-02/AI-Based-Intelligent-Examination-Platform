
from enum import Enum as PyEnum

from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Boolean,
    DateTime,
    Float,
    JSON,
    Enum as SQLAlchemyEnum
)
from sqlalchemy.sql import func

from database.connection import Base


class QuestionType(str, PyEnum):
    MCQ = "MCQ"
    MULTI_SELECT = "multi_select"
    SHORT_ANSWER = "short_answer"
    LONG_ANSWER = "long_answer"
    IMAGE_UPLOAD = "image_upload"


class Question(Base):
    __tablename__ = "question_bank"

    id = Column(Integer, primary_key=True, index=True)

    question_text = Column(Text, nullable=False)

    question_type = Column(
        SQLAlchemyEnum(
            QuestionType,
            name="question_type_enum",
            values_callable=lambda enum_cls: [
                item.value for item in enum_cls
            ]
        ),
        nullable=False
    )

    subject = Column(String(100))
    subject_tags = Column(
    JSON,
    nullable=False,
    default=list,
    server_default="[]"
)

    difficulty = Column(String(20))

    marks = Column(Integer, nullable=False)
    max_marks = Column(Integer)

    expected_answer = Column(Text)
    model_answer = Column(Text)

    negative_marks = Column(
    Float,
    nullable=False,
    default=0,
    server_default="0"
)

    is_active = Column(Boolean, default=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
