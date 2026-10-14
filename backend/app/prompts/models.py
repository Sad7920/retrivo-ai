"""Pydantic models for one prompt file. Jinja checks live in the loader."""

from __future__ import annotations

from datetime import date
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PROMPT_ID_PATTERN = r"^[a-z][a-z0-9_]*$"
PROMPT_VERSION_PATTERN = r"^v[1-9][0-9]*$"


class ChangelogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str = Field(pattern=PROMPT_VERSION_PATTERN)
    date: date
    note: str = Field(min_length=1)


class ModelParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    temperature: float = Field(ge=0)
    max_output_tokens: int = Field(gt=0)


class PromptTemplates(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    system: str = Field(min_length=1)
    user: str = Field(min_length=1)


class PromptFile(BaseModel):
    """One YAML file. `id` and `version` must also match the filename."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=PROMPT_ID_PATTERN)
    version: str = Field(pattern=PROMPT_VERSION_PATTERN)
    description: str = Field(min_length=1)
    changelog: list[ChangelogEntry] = Field(min_length=1)
    model_params: ModelParams
    variables: list[str]
    templates: PromptTemplates

    @field_validator("variables")
    @classmethod
    def _variable_names(cls, value: list[str]) -> list[str]:
        seen: set[str] = set()
        for name in value:
            if not name.isidentifier():
                raise ValueError(f"variable {name!r} is not an identifier")
            if name in seen:
                raise ValueError(f"variable {name!r} is repeated")
            seen.add(name)
        return value

    @model_validator(mode="after")
    def _changelog_covers_version(self) -> Self:
        versions = [entry.version for entry in self.changelog]
        if versions.count(self.version) != 1:
            raise ValueError(f"changelog must contain exactly one entry for {self.version}")
        return self
