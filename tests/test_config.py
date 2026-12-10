from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from hotelfinder.config import load_config

ROOT = Path(__file__).resolve().parents[1]


def test_example_config_loads():
    cfg = load_config(ROOT / "config.example.yaml")
    assert cfg.destination == "Provincetown, MA"
    assert cfg.nights == 2


def test_overrides_win_and_none_is_ignored():
    cfg = load_config(ROOT / "config.example.yaml",
                      {"destination": "Bar Harbor, ME", "max_price_per_night": None})
    assert cfg.destination == "Bar Harbor, ME"
    assert cfg.max_price_per_night == 300


def test_checkout_must_follow_checkin():
    with pytest.raises(ValidationError):
        load_config(None, {"destination": "X", "check_in": "2027-06-20", "check_out": "2027-06-20"})


def test_chain_and_exclude_matching():
    cfg = load_config(None, {"destination": "X", "check_in": date(2027, 1, 1),
                             "check_out": date(2027, 1, 2), "exclude": ["saltbox"]})
    assert cfg.is_chain("Hampton Inn & Suites Hyannis")
    assert not cfg.is_chain("The Gull & Lantern Inn")
    assert cfg.is_excluded("Saltbox Guest House")
    assert not cfg.is_excluded("Tidewater B&B")
