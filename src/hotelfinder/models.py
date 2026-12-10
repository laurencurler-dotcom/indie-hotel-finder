"""Shared data models used across stages."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

AvailabilityStatus = Literal["available", "sold_out", "min_stay_blocked", "unknown", "error"]
CheckMethod = Literal["adapter", "browser_agent", "manual"]
Confidence = Literal["verified_live", "unverified"]


class Place(BaseModel):
    """A lodging property as returned by discovery (Google Places or demo data)."""

    place_id: str
    name: str
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    phone: str | None = None
    website: str | None = None
    rating: float | None = None
    review_count: int | None = None
    types: list[str] = Field(default_factory=list)
    business_status: str | None = None
    source: Literal["google_places", "demo"] = "google_places"


class EngineDetection(BaseModel):
    place_id: str
    engine: str  # e.g. "cloudbeds", "resnexus", "unknown", "no_website"
    confidence: float = Field(ge=0.0, le=1.0)
    booking_url: str | None = None
    evidence: list[str] = Field(default_factory=list)
    detected_at: datetime


class Room(BaseModel):
    name: str
    price_per_night: float | None = None
    total_price: float | None = None
    currency: str = "USD"
    taxes_included: bool | None = None
    bed_config: str | None = None
    refundable: bool | None = None
    source_url: str | None = None


class AvailabilityResult(BaseModel):
    property_id: str
    status: AvailabilityStatus
    rooms: list[Room] = Field(default_factory=list)
    method: CheckMethod
    checked_at: datetime
    notes: str = ""

    @property
    def confidence(self) -> Confidence:
        live = self.method in ("adapter", "browser_agent") and self.status != "unknown"
        return "verified_live" if live else "unverified"
