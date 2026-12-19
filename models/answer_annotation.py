
from sqlalchemy import (
    Column,
    Integer,
    Float,
    String,
    Text,
    DateTime,
    ForeignKey,
    CheckConstraint,
)
from sqlalchemy.sql import func

from database.connection import Base


class AnswerAnnotation(Base):
    __tablename__ = "answer_annotations"

    __table_args__ = (
        CheckConstraint(
            "x_position >= 0 AND x_position <= 100",
            name="check_annotation_x_position",
        ),
        CheckConstraint(
            "y_position >= 0 AND y_position <= 100",
            name="check_annotation_y_position",
        ),
        CheckConstraint(
            "annotation_type IN ('highlight', 'note')",
            name="check_annotation_type",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    answer_id = Column(
        Integer,
        ForeignKey("answers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    examiner_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    annotation_type = Column(String(20), nullable=False)

    # Positions are stored as percentages of the displayed image.
    x_position = Column(Float, nullable=False)
    y_position = Column(Float, nullable=False)

    annotation_text = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
