
from pydantic import BaseModel, Field
from typing import List, Literal, Optional


QuestionType = Literal[
    "MCQ",
    "multi_select",
    "short_answer",
    "long_answer"
]


class AIQuestionGenerationRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=100)
    topic: str = Field(min_length=1, max_length=150)
    difficulty: str = Field(min_length=1, max_length=20)

    question_type: QuestionType

    number_of_questions: int = Field(ge=1, le=10)

    marks: int = Field(default=1, gt=0)
    negative_marks: float = Field(default=0, ge=0)


class GeneratedOption(BaseModel):
    option_text: str
    is_correct: bool


class GeneratedQuestion(BaseModel):
    question_text: str
    question_type: QuestionType
    subject_tags: List[str]
    expected_answer: Optional[str]
    model_answer: Optional[str]
    options: List[GeneratedOption]


class GeneratedQuestionBatch(BaseModel):
    questions: List[GeneratedQuestion]
