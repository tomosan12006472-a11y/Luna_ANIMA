from __future__ import annotations

from pydantic import BaseModel, Field


class SituationPromptRequest(BaseModel):
    theme: str = Field("", max_length=200)
    count: int = Field(8, ge=1, le=100)
    rating: str = "safe"
    notes: str = Field("", max_length=1000)


class SituationSetRequest(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    lines: list[str] | None = None
    text: str | None = Field(default=None, max_length=40200)

    def requested_lines(self) -> list[str] | None:
        if self.lines is not None:
            return self.lines
        if self.text is not None:
            return self.text.splitlines()
        return None
