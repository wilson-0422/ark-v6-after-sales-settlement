"""Request/response schemas shared by the settlement-center modules."""
from __future__ import annotations

from pydantic import BaseModel, Field


class OrderCreate(BaseModel):
    merchant_id: int = 1
    customer_name: str
    total_cents: int = Field(ge=0)
    status: str = "CREATED"


class PaymentCreate(BaseModel):
    order_id: int
    amount_cents: int = Field(ge=0)
    method: str = "WECHAT"
    status: str = "PAID"


class PayoutCreate(BaseModel):
    refund_id: int
    amount_cents: int = Field(ge=0)
    status: str = "COMPLETED"


class LogisticsCreate(BaseModel):
    order_id: int
    carrier: str
    tracking_no: str
    status: str = "IN_TRANSIT"


class AuditCreate(BaseModel):
    refund_id: int | None = None
    order_id: int | None = None
    payout_id: int | None = None
    actor: str
    action: str
    note: str = ""


class RiskFlagCreate(BaseModel):
    refund_id: int
    flag: str
    status: str = "ACTIVE"


class TicketCreate(BaseModel):
    refund_id: int | None = None
    type: str = "REVIEW"
    status: str = "OPEN"
    assignee: str = ""


class TicketUpdate(BaseModel):
    status: str | None = None
    assignee: str | None = None
