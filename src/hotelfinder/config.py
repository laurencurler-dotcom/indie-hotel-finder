"""Search configuration (config.yaml + CLI overrides) and secrets (.env)."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, model_validator

BedType = Literal["two_beds", "king", "queen", "full", "twin", "any"]

# Brands to drop: the point of the tool is independents. Matched case-insensitively
# as substrings of the property name. Extend via `chain_denylist_extra`.
DEFAULT_CHAIN_DENYLIST = [
    "marriott", "courtyard", "residence inn", "fairfield inn", "springhill suites",
    "hilton", "hampton inn", "doubletree", "embassy suites", "homewood suites",
    "hyatt", "holiday inn", "crowne plaza", "intercontinental", "best western",
    "comfort inn", "comfort suites", "quality inn", "days inn", "super 8",
    "motel 6", "red roof", "la quinta", "wyndham", "ramada", "sheraton", "westin",
    "radisson", "four points", "aloft", "candlewood", "staybridge", "econo lodge",
    "travelodge", "baymont", "microtel", "sonesta", "omni ",
]


class Guests(BaseModel):
    adults: int = Field(2, ge=1)
    children: int = Field(0, ge=0)


class Pets(BaseModel):
    type: str
    weight_lb: float | None = None


class SearchConfig(BaseModel):
    destination: str
    check_in: date
    check_out: date
    guests: Guests = Field(default_factory=Guests)
    max_price_per_night: float | None = Field(None, gt=0)
    bed_preference: list[BedType] = Field(default_factory=list)
    pets: Pets | None = None
    exclude: list[str] = Field(default_factory=list)
    max_properties: int = Field(50, ge=1, le=500)
    concurrency: int = Field(4, ge=1, le=16)
    max_cost_usd: float = Field(10.0, ge=0)
    chain_denylist_extra: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _dates_in_order(self) -> "SearchConfig":
        if self.check_out <= self.check_in:
            raise ValueError("check_out must be after check_in")
        return self

    @property
    def nights(self) -> int:
        return (self.check_out - self.check_in).days

    @property
    def chain_denylist(self) -> list[str]:
        return DEFAULT_CHAIN_DENYLIST + [c.lower() for c in self.chain_denylist_extra]

    def is_excluded(self, name: str, website: str | None = None) -> bool:
        hay = f"{name} {website or ''}".lower()
        return any(e.lower() in hay for e in self.exclude if e.strip())

    def is_chain(self, name: str) -> bool:
        n = name.lower()
        return any(c in n for c in self.chain_denylist)


def load_config(path: Path | None, overrides: dict | None = None) -> SearchConfig:
    data: dict = {}
    if path is not None:
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}")
        data = yaml.safe_load(path.read_text()) or {}
    for k, v in (overrides or {}).items():
        if v is not None:
            data[k] = v
    return SearchConfig.model_validate(data)


class Secrets(BaseModel):
    google_places_api_key: str | None = None
    anthropic_api_key: str | None = None


def load_secrets(env_file: Path | None = None) -> Secrets:
    load_dotenv(env_file or Path(".env"), override=False)
    return Secrets(
        google_places_api_key=os.getenv("GOOGLE_PLACES_API_KEY") or None,
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
    )
