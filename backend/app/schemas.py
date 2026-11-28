from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, StrictFloat

Answer = StrictInt | StrictFloat | Annotated[StrictStr, Field(min_length=1, max_length=500)] | Annotated[list[StrictInt], Field(max_length=100)]

class SessionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exercise_id: Annotated[StrictStr, Field(min_length=1, max_length=100)]

class AttemptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attempt_id: Annotated[StrictStr, Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")]
    exercise_id: Annotated[StrictStr, Field(min_length=1, max_length=100)]
    answer: Answer
    session_id: Annotated[StrictStr, Field(min_length=1, max_length=100)] | None = None
    hints_used: Annotated[StrictInt, Field(ge=0, le=20)]
    duration_ms: Annotated[StrictInt, Field(ge=0, le=86400000)]

class HintIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: Annotated[StrictStr, Field(min_length=1, max_length=100)] | None = None
    hint_index: Annotated[StrictInt, Field(ge=0, le=19)]



class DiagnosticStart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: Annotated[StrictStr, Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")]


class DiagnosticAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_id: Annotated[StrictStr, Field(min_length=1, max_length=100)]
    answer: Annotated[StrictInt, Field(ge=0)]
