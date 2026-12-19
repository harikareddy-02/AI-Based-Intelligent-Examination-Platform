
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator


class ManualGrade(BaseModel):
    marks_awarded: float = Field(ge=0)
    feedback: Optional[str] = None


class AnnotationCreate(BaseModel):
    annotation_type: Literal["highlight", "note"]
    x_position: float = Field(ge=0, le=100)
    y_position: float = Field(ge=0, le=100)
    annotation_text: Optional[str] = None

    @model_validator(mode="after")
    def validate_annotation(self):
        if self.annotation_type == "note":
            if not self.annotation_text or not self.annotation_text.strip():
                raise ValueError("Text notes require annotation text")

        if self.annotation_type == "highlight":
            self.annotation_text = None

        return self


class AnnotationUpdate(BaseModel):
    annotation_type: Literal["highlight", "note"]
    x_position: float = Field(ge=0, le=100)
    y_position: float = Field(ge=0, le=100)
    annotation_text: Optional[str] = None

    @model_validator(mode="after")
    def validate_annotation(self):
        if self.annotation_type == "note":
            if not self.annotation_text or not self.annotation_text.strip():
                raise ValueError("Text notes require annotation text")

        if self.annotation_type == "highlight":
            self.annotation_text = None

        return self
