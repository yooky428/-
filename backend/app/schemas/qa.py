from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


def _strip(value: str) -> str:
    return value.strip()


class ThreadCreate(BaseModel):
    title: str = Field(default="新会话", min_length=1, max_length=40)

    _title = field_validator("title")(_strip)


class ThreadUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=40)
    pinned: bool | None = None

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("标题不能为空")
        return stripped

    @model_validator(mode="after")
    def at_least_one(self) -> "ThreadUpdate":
        if self.title is None and self.pinned is None:
            raise ValueError("至少提供一个要修改的字段")
        return self


class ClarificationInput(BaseModel):
    request_id: str = Field(min_length=1, max_length=64)
    text: str | None = Field(default=None, max_length=2000)
    skipped: bool = False

    @model_validator(mode="after")
    def text_rule(self) -> "ClarificationInput":
        if not self.skipped and not (self.text or "").strip():
            raise ValueError("补充说明不能为空")
        return self


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    thread_id: int | None = None
    use_context: bool = True
    clarification: ClarificationInput | None = None

    @field_validator("question")
    @classmethod
    def question_not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("问题不能为空")
        return stripped


class RegenerateRequest(BaseModel):
    use_context: bool = True


class FeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    reason: str = Field(default="", max_length=120)

    @field_validator("reason")
    @classmethod
    def reason_clean(cls, value: str) -> str:
        return value.strip()
