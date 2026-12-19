
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    JSON,
    Boolean,
    Float,
)
from sqlalchemy.sql import func

from database.connection import Base


class Exam(Base):
    __tablename__ = "exams"

    id = Column(Integer, primary_key=True, index=True)

    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)

    subject = Column(String(100), nullable=True)

    duration_minutes = Column(Integer, nullable=False)

    created_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    start_time = Column(DateTime(timezone=True), nullable=True)
    end_time = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=True
    )

    difficulty_distribution = Column(JSON, nullable=True)
    question_type_distribution = Column(JSON, nullable=True)

    randomization_mode = Column(
        String(30),
        default="per_student",
        nullable=False
    )

    negative_marking_enabled = Column(
        Boolean,
        default=True,
        nullable=False
    )

    webcam_monitoring_enabled = Column(
        Boolean,
        default=False,
        nullable=False
    )

    gaze_tracking_enabled = Column(
        Boolean,
        default=False,
        nullable=False
    )

    gaze_sensitivity_threshold = Column(
        Float,
        default=0.7,
        nullable=False
    )

    max_tab_switch_warnings = Column(
        Integer,
        default=3,
        nullable=False
    )
