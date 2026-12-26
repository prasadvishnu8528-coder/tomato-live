from typing import Literal

from pydantic import BaseModel, Field


class PaymentInitiateRequest(BaseModel):
    order_id: int = Field(gt=0)


class PaymentSimulationRequest(BaseModel):
    outcome: Literal["succeeded", "failed"]


class PaymentResponse(BaseModel):
    id: int
    order_id: int
    amount_paise: int
    status: str
