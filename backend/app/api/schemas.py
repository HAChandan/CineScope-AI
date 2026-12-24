"""Pydantic request/response models of the API (BACKEND_PLAN Section 9)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

THREAD_ID_PATTERN = r"^[A-Za-z0-9_.:-]{1,100}$"
MAX_MESSAGE_CHARS = 2000


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    db: bool
    llm_provider: str


class ThreadCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ThreadOut(BaseModel):
    thread_id: str
    title: str
    created_at: datetime
    updated_at: datetime


class Turn(BaseModel):
    question: str
    plan: list[str] = []
    sql_results: list[dict[str, Any]] = []
    research_findings: list[dict[str, Any]] = []
    charts: list[dict[str, Any]] = []
    insights: list[str] = []
    final_report: str = ""
    sources: list[dict[str, Any]] = []


class ThreadDetail(BaseModel):
    thread_id: str
    title: str
    turns: list[Turn]
    pending_interrupt: dict[str, Any] | None = None


class DeletedOut(BaseModel):
    deleted: bool


class ChatRequest(BaseModel):
    thread_id: str = Field(pattern=THREAD_ID_PATTERN)
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    require_approval: bool | None = None  # None: REQUIRE_PLAN_APPROVAL_DEFAULT

    @field_validator("message")
    @classmethod
    def _not_blank(cls, message: str) -> str:
        message = message.strip()
        if not message:
            raise ValueError("message must not be empty")
        return message


class ResumeRequest(BaseModel):
    thread_id: str = Field(pattern=THREAD_ID_PATTERN)
    decision: Literal["approve", "edit", "reject"]
    plan: list[str] | None = Field(default=None, max_length=10)

    @model_validator(mode="after")
    def _edit_needs_plan(self) -> "ResumeRequest":
        if self.decision == "edit":
            steps = [step.strip() for step in self.plan or [] if step.strip()]
            if not steps:
                raise ValueError("decision 'edit' needs a non-empty plan")
            self.plan = steps
        return self

    def resume_value(self) -> dict[str, Any]:
        value: dict[str, Any] = {"decision": self.decision}
        if self.decision == "edit":
            value["plan"] = self.plan
        return value


class ColumnOut(BaseModel):
    name: str
    type: str


class TableOut(BaseModel):
    table: str
    columns: list[ColumnOut]
