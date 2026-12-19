from sqlalchemy import Column, Integer, Float, String, DateTime, ForeignKey
from sqlalchemy.sql import func
from database.connection import Base


class Result(Base):
    __tablename__ = "results"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(
        Integer,
        ForeignKey("exam_sessions.id"),
        nullable=False
    )
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    total_marks = Column(Float, default=0)
    obtained_marks = Column(Float, default=0)
    status = Column(String(30), default="pending")
    evaluated_at = Column(DateTime(timezone=True), server_default=func.now())