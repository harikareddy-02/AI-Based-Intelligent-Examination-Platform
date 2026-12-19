
from pydantic import BaseModel, Field
from typing import Optional, List


class AnswerSubmit(BaseModel):
    answer_text: Optional[str] = None
    selected_options: List[int] = Field(default_factory=list)
