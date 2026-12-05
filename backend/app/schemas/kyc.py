from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from backend.app.schemas.session import SessionResponse


class KycCaseCreate(BaseModel):
    customer_id: str = Field(..., min_length=1, max_length=80)
    customer_name: str = Field(..., min_length=1, max_length=160)
    date_of_birth: date
    mobile_number: str = Field(..., min_length=6, max_length=32)
    kyc_reference: str = Field(..., min_length=1, max_length=100)
    consent: Literal[True]
    assisted: bool = False
    assisted_by: str = Field(default="", max_length=120)

    @field_validator("customer_id", "customer_name", "mobile_number", "kyc_reference")
    @classmethod
    def reject_blank_values(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field must not be blank")
        return value

    @field_validator("date_of_birth")
    @classmethod
    def reject_future_birth_date(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("Date of birth cannot be in the future")
        return value

    @model_validator(mode="after")
    def require_assistant_name(self) -> KycCaseCreate:
        if self.assisted and not self.assisted_by.strip():
            raise ValueError("Assistant name is required for assisted verification")
        return self


class KycReviewRequest(BaseModel):
    status: Literal["manual_review", "approved", "rejected"]
    reason: str = Field(..., min_length=1, max_length=120)
    notes: str = Field(default="", max_length=2000)
    operator: str = Field(default="", max_length=120)

    @field_validator("reason")
    @classmethod
    def reject_blank_review_fields(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field must not be blank")
        return value


class KycCaseResponse(BaseModel):
    case_id: str
    customer_id: str
    customer_name: str
    is_demo: bool
    date_of_birth: date
    mobile_number: str
    kyc_reference: str
    assistance_mode: str
    assisted_by: str
    status: str
    review_reason: str
    review_notes: str
    reviewed_by: str
    liveness_session_id: str
    liveness_status: str
    created_at: datetime
    updated_at: datetime


class KycCaseCreatedResponse(BaseModel):
    case: KycCaseResponse
    session: SessionResponse

