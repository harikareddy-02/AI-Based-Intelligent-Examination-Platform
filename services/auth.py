import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from jose import jwt
from passlib.context import CryptContext

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
)

pwd_context = CryptContext(
    schemes=["pbkdf2_sha256"],
    deprecated="auto"
)


# Hash password
def hash_password(password: str):
    return pwd_context.hash(password)


# Verify password
def verify_password(plain_password: str, hashed_password: str):
    return pwd_context.verify(plain_password, hashed_password)


# Generate JWT access token
def create_access_token(data: dict):
    to_encode = data.copy()

    expire = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    to_encode.update({"exp": expire})

    return jwt.encode(
        to_encode,
        SECRET_KEY,
        algorithm=ALGORITHM
    )
# Generate exam-specific access token

# Generate exam-specific access token
def create_exam_access_token(
    exam_id: int,
    student_id: int,
    session_id: int,
    duration_minutes: int = 30
):
    # Allow exam duration plus a 10-minute safety buffer
    token_expiry_minutes = duration_minutes + 10

    expire = datetime.now(timezone.utc) + timedelta(
        minutes=token_expiry_minutes
    )

    payload = {
        "sub": str(student_id),
        "role": "student",
        "exam_id": exam_id,
        "student_id": student_id,
        "session_id": session_id,
        "token_type": "exam_access",
        "exp": expire
    }

    return jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )
