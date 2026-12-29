"""Arguments and scope shared by deterministic investigation tools."""

from dataclasses import dataclass
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

SearchTerm = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
LIMIT = 8


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class Scope:
    invoice_id: str
    session_id: str
    supplier_id: str | None
    po_number: str | None
    purchase_order_id: str | None
