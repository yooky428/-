from pydantic import BaseModel, Field, field_validator


class TicketCreate(BaseModel):
    subject: str = Field(min_length=1, max_length=255)
    question: str = Field(min_length=1, max_length=5000)
    knowledge_base_id: int | None = None
    qa_run_id: int | None = None
    reason: str = Field(default="manual", max_length=80)
    scope_text: str = Field(default="", max_length=255)

    @field_validator("subject", "question")
    @classmethod
    def not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("内容不能为空")
        return stripped

    @field_validator("reason", "scope_text")
    @classmethod
    def clean(cls, value: str) -> str:
        return value.strip()


class TicketMessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    internal: bool = False

    @field_validator("body")
    @classmethod
    def body_not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("消息不能为空")
        return stripped


class AttachmentCreate(BaseModel):
    file_name: str = Field(min_length=1, max_length=255)
    file_size_bytes: int | None = Field(default=None, ge=0)
    content_type: str | None = Field(default=None, max_length=120)
    ticket_message_id: int | None = None

    @field_validator("file_name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("文件名不能为空")
        return stripped
