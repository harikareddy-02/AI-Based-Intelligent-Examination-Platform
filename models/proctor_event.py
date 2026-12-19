
from sqlalchemy import (
    Column, Integer, String, Text,
    DateTime, ForeignKey, JSON
)
from sqlalchemy.sql import func

from database.connection import Base


class ProctorEvent(Base):
    __tablename__ = "proctor_events"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(
        Integer,
        ForeignKey("exam_sessions.id"),
        nullable=False
    )

    event_type = Column(String(50), nullable=False)

    description = Column(Text)

    suspicion_score = Column(Integer, default=0)

    snapshot_path = Column(String(255))

    event_data = Column(JSON)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
