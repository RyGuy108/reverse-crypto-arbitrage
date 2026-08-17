"""Parser contracts and auditable outcomes."""

from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, Field

from reverse_crypto.domain import AssetEvent, SourceDocument


class IssueSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class ParseIssue(BaseModel):
    code: str = Field(min_length=1, max_length=80)
    message: str = Field(min_length=1, max_length=500)
    severity: IssueSeverity


class ParseResult(BaseModel):
    document_id: str
    parser: str
    event: AssetEvent | None = None
    issues: list[ParseIssue] = Field(default_factory=list)

    @property
    def succeeded(self) -> bool:
        return self.event is not None and not any(
            issue.severity == IssueSeverity.ERROR for issue in self.issues
        )


class EventParser(Protocol):
    name: str

    async def parse(self, document: SourceDocument) -> ParseResult: ...

