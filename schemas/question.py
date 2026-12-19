
from pydantic import BaseModel, Field, model_validator, ConfigDict
from typing import List, Optional, Literal


QuestionType = Literal[
    "MCQ",
    "multi_select",
    "short_answer",
    "long_answer",
    "image_upload"
]


class QuestionOptionCreate(BaseModel):
    option_text: str
    is_correct: bool = False


class QuestionCreate(BaseModel):
    question_text: str
    question_type: QuestionType

    subject: Optional[str] = None
    subject_tags: List[str] = Field(default_factory=list)
    difficulty: Optional[str] = None

    marks: int = Field(gt=0)
    max_marks: Optional[int] = Field(default=None, gt=0)
    negative_marks: float = Field(default=0, ge=0)

    expected_answer: Optional[str] = None
    model_answer: Optional[str] = None

    options: List[QuestionOptionCreate] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_question(self):

        correct_options = [
            option for option in self.options
            if option.is_correct
        ]

        if self.question_type == "MCQ":
            if len(correct_options) != 1:
                raise ValueError(
                    "MCQ must have exactly one correct option"
                )

            if len(self.options) < 2:
                raise ValueError(
                    "MCQ must have at least two options"
                )

        if self.question_type == "multi_select":
            if len(correct_options) < 2:
                raise ValueError(
                    "Multi-select must have at least two correct options"
                )

        if self.question_type == "image_upload":
            if self.max_marks is None:
                raise ValueError(
                    "Image upload questions must have max_marks defined"
                )

        if (
            self.max_marks is not None
            and self.marks > self.max_marks
        ):
            raise ValueError(
                "Marks cannot exceed maximum marks"
            )

        return self


class QuestionResponse(BaseModel):
    id: int
    question_text: str
    question_type: str
    subject: Optional[str] = None
    subject_tags: List[str] = Field(default_factory=list)
    difficulty: Optional[str] = None
    marks: int
    max_marks: Optional[int] = None
    negative_marks: float = 0
    expected_answer: Optional[str] = None
    model_answer: Optional[str] = None
    is_active: bool

    model_config = ConfigDict(from_attributes=True)
