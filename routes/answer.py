
import io
import os
import uuid

import pytesseract

from PIL import (
    Image,
    ImageOps,
    UnidentifiedImageError
)

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    UploadFile,
    File
)

from sqlalchemy.orm import Session

from database.connection import get_db
from models.answer import Answer
from models.question import Question
from models.question_option import QuestionOption
from models.exam_question import ExamQuestion
from schemas.answer import AnswerSubmit

from services.dependencies import (
    get_exam_access,
    get_active_exam_access
)

from models.result import Result
from services.exam_submission import submit_exam_session


router = APIRouter(
    prefix="/answers",
    tags=["Answer Submission"]
)


# --------------------------------------------------
# OCR CONFIGURATION
# --------------------------------------------------

TESSERACT_PATH = os.getenv("TESSERACT_CMD")

if TESSERACT_PATH:
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH
elif os.name == "nt":
    WINDOWS_TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

    if os.path.exists(WINDOWS_TESSERACT_PATH):
        pytesseract.pytesseract.tesseract_cmd = WINDOWS_TESSERACT_PATH


# --------------------------------------------------
# OCR TEXT EXTRACTION FUNCTION
# --------------------------------------------------

def extract_ocr_text(image_data):

    try:

        with Image.open(io.BytesIO(image_data)) as image:

            # Correct image orientation
            image = ImageOps.exif_transpose(image)

            # Convert image to grayscale
            image = image.convert("L")

            # Improve image contrast
            image = ImageOps.autocontrast(image)

            # Extract text using Tesseract
            extracted_text = pytesseract.image_to_string(
                image,
                lang="eng",
                config="--oem 3 --psm 6"
            )

            return extracted_text.strip()

    except Exception as error:

        print("OCR extraction failed:", error)

        return None


# --------------------------------------------------
# 1. FINAL EXAM SUBMISSION
# --------------------------------------------------

@router.post("/submit")
def submit_exam(
    db: Session = Depends(get_db),
    exam_session=Depends(get_exam_access)
):

    try:

        # Check whether the exam was already submitted
        if exam_session.status != "in_progress":

            result = db.query(Result).filter(
                Result.session_id == exam_session.id
            ).first()

            if not result:

                raise HTTPException(
                    status_code=404,
                    detail="Exam was submitted, but its result was not found"
                )

        else:

            # Submit the exam if it is still in progress
            result = submit_exam_session(db, exam_session)

            if result is None:

                result = db.query(Result).filter(
                    Result.session_id == exam_session.id
                ).first()

                if not result:

                    raise HTTPException(
                        status_code=400,
                        detail="Unable to submit examination"
                    )

        return {
            "message": "Exam submitted successfully",
            "session_id": exam_session.id,
            "total_marks": result.total_marks,
            "obtained_marks": result.obtained_marks,
            "evaluation_status": result.status
        }

    except HTTPException:
        raise

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


# --------------------------------------------------
# 2. SAVE STUDENT ANSWER
# --------------------------------------------------

@router.post("/{question_id}")
def submit_answer(
    question_id: int,
    answer_data: AnswerSubmit,
    db: Session = Depends(get_db),
    exam_session=Depends(get_active_exam_access)
):

    # Check whether question belongs to this exam
    exam_question = db.query(ExamQuestion).filter(
        ExamQuestion.exam_id == exam_session.exam_id,
        ExamQuestion.question_id == question_id
    ).first()

    if not exam_question:

        raise HTTPException(
            status_code=404,
            detail="Question does not belong to this exam"
        )

    question = db.query(Question).filter(
        Question.id == question_id,
        Question.is_active == True
    ).first()

    if not question:

        raise HTTPException(
            status_code=404,
            detail="Question not found"
        )

    question_type = getattr(
        question.question_type,
        "value",
        question.question_type
    )

    selected_ids = answer_data.selected_options

    # Validate duplicate options
    if len(selected_ids) != len(set(selected_ids)):

        raise HTTPException(
            status_code=400,
            detail="Duplicate option IDs are not allowed"
        )

    # MCQ AND MULTI-SELECT VALIDATION
    if question_type in ["MCQ", "multi_select"]:

        if not selected_ids:

            raise HTTPException(
                status_code=400,
                detail="Select at least one option"
            )

        if answer_data.answer_text:

            raise HTTPException(
                status_code=400,
                detail="Do not provide answer_text for objective questions"
            )

        valid_options = db.query(QuestionOption).filter(
            QuestionOption.question_id == question_id,
            QuestionOption.id.in_(selected_ids)
        ).all()

        if len(valid_options) != len(selected_ids):

            raise HTTPException(
                status_code=400,
                detail="One or more selected options are invalid"
            )

        if question_type == "MCQ" and len(selected_ids) != 1:

            raise HTTPException(
                status_code=400,
                detail="MCQ requires exactly one selected option"
            )

    # SHORT AND LONG ANSWER VALIDATION
    elif question_type in ["short_answer", "long_answer"]:

        if not answer_data.answer_text or not answer_data.answer_text.strip():

            raise HTTPException(
                status_code=400,
                detail="Answer text is required"
            )

        if selected_ids:

            raise HTTPException(
                status_code=400,
                detail="Text questions cannot have selected options"
            )

        # Server-side word count validation
        word_count = len(answer_data.answer_text.split())

        if question_type == "short_answer" and word_count > 150:

            raise HTTPException(
                status_code=400,
                detail="Short answers cannot exceed 150 words"
            )

        if question_type == "long_answer" and word_count > 1000:

            raise HTTPException(
                status_code=400,
                detail="Long answers cannot exceed 1000 words"
            )

    # IMAGE UPLOAD VALIDATION
    elif question_type == "image_upload":

        raise HTTPException(
            status_code=400,
            detail="Image upload submission will use a separate endpoint"
        )

    # Save or update answer
    existing_answer = db.query(Answer).filter(
        Answer.session_id == exam_session.id,
        Answer.question_id == question_id
    ).first()

    if existing_answer:

        existing_answer.answer_text = answer_data.answer_text
        existing_answer.selected_options = selected_ids

    else:

        new_answer = Answer(
            session_id=exam_session.id,
            question_id=question_id,
            answer_text=answer_data.answer_text,
            selected_options=selected_ids
        )

        db.add(new_answer)

    db.commit()

    return {
        "message": "Answer saved successfully",
        "question_id": question_id,
        "word_count": (
            len(answer_data.answer_text.split())
            if answer_data.answer_text else 0
        )
    }


# --------------------------------------------------
# 3. IMAGE UPLOAD ANSWER WITH THUMBNAIL AND OCR
# --------------------------------------------------

@router.post("/{question_id}/upload-image")
def upload_image_answer(
    question_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    exam_session=Depends(get_active_exam_access)
):

    # Check question belongs to this exam
    exam_question = db.query(ExamQuestion).filter(
        ExamQuestion.exam_id == exam_session.exam_id,
        ExamQuestion.question_id == question_id
    ).first()

    if not exam_question:

        raise HTTPException(
            status_code=404,
            detail="Question does not belong to this exam"
        )

    # Check active question
    question = db.query(Question).filter(
        Question.id == question_id,
        Question.is_active == True
    ).first()

    if not question:

        raise HTTPException(
            status_code=404,
            detail="Question not found"
        )

    question_type = getattr(
        question.question_type,
        "value",
        question.question_type
    )

    if question_type != "image_upload":

        raise HTTPException(
            status_code=400,
            detail="This question does not accept image uploads"
        )

    # Read image
    max_size = 5 * 1024 * 1024

    image_data = file.file.read(max_size + 1)

    if not image_data:

        raise HTTPException(
            status_code=400,
            detail="Uploaded image is empty"
        )

    if len(image_data) > max_size:

        raise HTTPException(
            status_code=400,
            detail="Image size must not exceed 5 MB"
        )

    # Validate image signature
    if image_data.startswith(b"\xff\xd8\xff"):

        extension = ".jpg"

    elif image_data.startswith(b"\x89PNG\r\n\x1a\n"):

        extension = ".png"

    elif (
        image_data.startswith(b"RIFF")
        and image_data[8:12] == b"WEBP"
    ):

        extension = ".webp"

    else:

        raise HTTPException(
            status_code=400,
            detail="Only valid JPG, PNG, and WEBP images are allowed"
        )

    # Verify genuine image
    try:

        with Image.open(io.BytesIO(image_data)) as uploaded_image:

            actual_format = uploaded_image.format

            if uploaded_image.width * uploaded_image.height > 20_000_000:

                raise HTTPException(
                    status_code=400,
                    detail="Image dimensions are too large"
                )

            uploaded_image.verify()

    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError
    ):

        raise HTTPException(
            status_code=400,
            detail="Uploaded file is not a valid image"
        )

    expected_formats = {
        ".jpg": "JPEG",
        ".png": "PNG",
        ".webp": "WEBP"
    }

    if actual_format != expected_formats[extension]:

        raise HTTPException(
            status_code=400,
            detail="Image format does not match its file content"
        )

    # Generate unique filenames
    unique_id = uuid.uuid4().hex

    filename = f"{unique_id}{extension}"
    thumbnail_filename = f"{unique_id}_thumbnail.jpg"
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    upload_root = os.getenv(
        "UPLOAD_DIR",
        os.path.join(project_root, "uploads")
    )

    upload_directory = os.path.join(upload_root, "answers")
    os.makedirs(upload_directory, exist_ok=True)

    file_path = os.path.join(upload_directory, filename)
    thumbnail_path = os.path.join(upload_directory, thumbnail_filename)

    database_image_path = os.path.join("uploads", "answers", filename)
    database_thumbnail_path = os.path.join("uploads", "answers", thumbnail_filename)

    # Generate and save original image and thumbnail
    try:

        with open(file_path, "wb") as image_file:

            image_file.write(image_data)

        with Image.open(io.BytesIO(image_data)) as source_image:

            # Correct image orientation
            thumbnail_image = ImageOps.exif_transpose(source_image)

            # Resize without changing aspect ratio
            thumbnail_image.thumbnail((400, 400))

            # Convert to JPEG-compatible RGB format
            thumbnail_image = thumbnail_image.convert("RGB")

            thumbnail_image.save(
                thumbnail_path,
                format="JPEG",
                quality=85,
                optimize=True
            )

    except Exception:

        if os.path.exists(file_path):
            os.remove(file_path)

        if os.path.exists(thumbnail_path):
            os.remove(thumbnail_path)

        raise HTTPException(
            status_code=400,
            detail="Unable to process uploaded image"
        )

    # Extract handwritten text using OCR
    ocr_text = extract_ocr_text(image_data)

    # Find existing answer
    existing_answer = db.query(Answer).filter(
        Answer.session_id == exam_session.id,
        Answer.question_id == question_id
    ).first()

    old_path = None
    old_thumbnail_path = None

    try:

        if existing_answer:

            old_path = existing_answer.image_path
            old_thumbnail_path = existing_answer.thumbnail_path
            image_path=database_image_path,
            thumbnail_path=database_thumbnail_path,
            
            existing_answer.ocr_text = ocr_text

        else:

            new_answer = Answer(
                session_id=exam_session.id,
                question_id=question_id,
                image_path=file_path,
                thumbnail_path=thumbnail_path,
                ocr_text=ocr_text
            )

            db.add(new_answer)

        db.commit()

    except Exception:

        db.rollback()

        if os.path.exists(file_path):
            os.remove(file_path)

        if os.path.exists(thumbnail_path):
            os.remove(thumbnail_path)

        raise HTTPException(
            status_code=500,
            detail="Unable to save image answer"
        )

    # Remove previous image after successful replacement
    if old_path and os.path.exists(old_path):
        os.remove(old_path)

    if old_thumbnail_path and os.path.exists(old_thumbnail_path):
        os.remove(old_thumbnail_path)

    # Return image and OCR details
    return {
        "message": "Image answer uploaded successfully",
        "question_id": question_id,
        "image_path": file_path,
        "thumbnail_path": thumbnail_path,
        "ocr_text": ocr_text,
        "ocr_status": (
            "success" if ocr_text else "no_text_detected"
        )
    }
