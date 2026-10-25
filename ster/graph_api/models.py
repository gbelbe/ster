"""The shapes the read side answers with: a class, an individual, a schema."""

from __future__ import annotations

from pydantic import BaseModel


class LabelIn(BaseModel):
    lang: str
    value: str


class PropertyAssertionOut(BaseModel):
    property_uri: str
    target_uri: str


class PropertySummary(BaseModel):
    uri: str
    label: str
    range_uri: str | None = None
    range_label: str | None = None


class ClassOut(BaseModel):
    uri: str
    labels: dict[str, str]
    comment: dict[str, str]
    sub_class_of: list[str]
    child_classes: list[str]  # noqa: V107  # serialised by pydantic, read by API clients
    applicable_properties: list[PropertySummary]  # noqa: V107  # serialised by pydantic, read by API clients


class SchemaOut(BaseModel):
    classes: list[ClassOut]


class IndividualOut(BaseModel):
    uri: str
    class_uri: str | None = None
    labels: list[LabelIn]
    property_values: list[PropertyAssertionOut] = []
