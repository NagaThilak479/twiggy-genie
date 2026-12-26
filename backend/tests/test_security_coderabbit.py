"""Regression tests for CodeRabbit security audit findings (#1–#11)."""

from __future__ import annotations

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_tracking_popups_avoid_html_strings_xss():
    """Findings #1 & #2: Delivery, restaurant, and courier popups must use DOM textContent."""
    src = (PROJECT_ROOT / "frontend" / "src" / "components" / "OrderTrackingView.tsx").read_text(encoding="utf-8")
    assert "function makePopupNode(" in src
    assert ".textContent = title" in src
    assert ".textContent = subtitle" in src
    # Never interpolate HTML strings into bindPopup(...) or setPopupContent(...)
    assert not re.search(r"bindPopup\(\s*[`'\"].*<", src), "Found HTML string passed to bindPopup"
    assert not re.search(r"setPopupContent\(\s*[`'\"].*<", src), "Found HTML string passed to setPopupContent"
    assert src.count("makePopupNode(") >= 4  # restaurant, destination, courier bindPopup, courier setPopupContent
