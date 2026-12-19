
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.sql import func

from database.connection import Base


class ExamSession(Base):
    __tablename__ = "exam_sessions"

    id = Column(Integer, primary_key=True, index=True)

    exam_id = Column(
        Integer,
        ForeignKey("exams.id"),
        nullable=False
    )

    student_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    status = Column(String(20), default="in_progress")

    started_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    submitted_at = Column(DateTime(timezone=True))

    # Milestone 3: Tab-switch tracking
    tab_switch_count = Column(
        Integer,
        default=0,
        server_default="0",
        nullable=False
    )

    # Milestone 3: Reason for automatic exam termination
    termination_reason = Column(
        String(255),
        nullable=True
    )
