
from pydantic import (
    BaseModel,
    Field,
    model_validator,
    field_validator,
    ConfigDict
)
from typing import List, Optional, Dict, Literal
from datetime import datetime


class ExamCreate(BaseModel):

    # Basic details
    title: str
    description: Optional[str] = None
    subject: Optional[str] = None

    duration_minutes: int = Field(gt=0)

    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None

    question_ids: List[int] = Field(default_factory=list)

    # Question selection
    difficulty_distribution: Dict[str, int] = Field(
        default_factory=dict
    )

    question_type_distribution: Dict[str, int] = Field(
        default_factory=dict
    )

    # Randomization
    randomization_mode: Literal["per_student", "none"] = "per_student"

    # Negative marking
    negative_marking_enabled: bool = True

    # Proctoring
    webcam_monitoring_enabled: bool = False
    gaze_tracking_enabled: bool = False

    gaze_sensitivity_threshold: float = Field(
        default=0.7,
        ge=0,
        le=1
    )

    max_tab_switch_warnings: int = Field(
        default=3,
        ge=0
    )

    @field_validator("difficulty_distribution")
    @classmethod
    def validate_difficulty_distribution(cls, value):
        allowed = {"easy", "medium", "hard"}

        for difficulty, count in value.items():
            if difficulty not in allowed:
                raise ValueError(
                    f"Invalid difficulty: {difficulty}"
                )

            if count <= 0:
                raise ValueError(
                    "Question counts must be greater than zero"
                )

        return value

    @field_validator("question_type_distribution")
    @classmethod
    def validate_question_type_distribution(cls, value):
        allowed = {
            "MCQ",
            "multi_select",
            "short_answer",
            "long_answer",
            "image_upload"
        }

        for question_type, count in value.items():
            if question_type not in allowed:
                raise ValueError(
                    f"Invalid question type: {question_type}"
                )

            if count <= 0:
                raise ValueError(
                    "Question counts must be greater than zero"
                )

        return value

    @model_validator(mode="after")
    def validate_exam_time(self):

        if (
            self.start_time is not None
            and self.end_time is not None
            and self.start_time >= self.end_time
        ):
            raise ValueError(
                "End time must be later than start time"
            )

        if (
            self.gaze_tracking_enabled
            and not self.webcam_monitoring_enabled
        ):
            raise ValueError(
                "Gaze tracking requires webcam monitoring"
            )

        return self


class ExamResponse(BaseModel):

    id: int
    title: str
    description: Optional[str]
    duration_minutes: int
    created_by: int

    model_config = ConfigDict(from_attributes=True)

