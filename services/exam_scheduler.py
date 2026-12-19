
import logging
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler

from database.connection import SessionLocal
from models.exam import Exam
from models.exam_session import ExamSession
from services.exam_submission import submit_exam_session

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
scheduler = BackgroundScheduler(timezone="UTC")


def submit_expired_exams():
    db = SessionLocal()

    try:
        # Find all exams that are currently in progress
        sessions = db.query(ExamSession).filter(
            ExamSession.status == "in_progress"
        ).all()

        now = datetime.now(timezone.utc)

        for exam_session in sessions:
            exam = db.query(Exam).filter(
                Exam.id == exam_session.exam_id
            ).first()

            if not exam or not exam_session.started_at:
                continue

            started_at = exam_session.started_at

            # SQLite may return a naive datetime.
            # Treat it as UTC because the database timestamp is UTC.
            if started_at.tzinfo is None:
                started_at = started_at.replace(
                    tzinfo=timezone.utc
                )

            # Calculate the deadline using server-side timestamps
            deadline = started_at.timestamp() + (
                exam.duration_minutes * 60
            )

            if now.timestamp() >= deadline:
                try:
                    result = submit_exam_session(
                        db,
                        exam_session
                    )

                    if result:
                        logger.info(
                            "Automatically submitted expired exam session %s",
                            exam_session.id
                        )

                except Exception:
                    db.rollback()
                    logger.exception(
                        "Failed to submit expired exam session %s",
                        exam_session.id
                    )

    except Exception:
        db.rollback()
        logger.exception("Error while checking expired exams")

    finally:
        db.close()


def start_exam_scheduler():
    if not scheduler.running:
        scheduler.add_job(
            submit_expired_exams,
            trigger="interval",
            seconds=10,
            id="expired_exam_checker",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )

        scheduler.start()
        logger.info("Exam scheduler started")


def stop_exam_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=True)
        logger.info("Exam scheduler stopped")
