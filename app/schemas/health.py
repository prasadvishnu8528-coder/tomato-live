from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    success: bool = True
    status: Literal["ok"] = "ok"
    database: Literal["up"] = "up"
    redis: Literal["up"] = "up"
