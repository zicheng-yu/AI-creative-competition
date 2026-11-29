"""Opaque-box Playwright E2E test suite for the AI Creative Competition frontend MPA.

Covers all 4 pages in `shared-workbench/frontend/` (`index.html`, `electrical.html`,
`sucompute.html`, `fluvax.html`) across Tiers 1-4:
- Tier 1 (`tier1_features`): Feature coverage across Hub & Tracks 1-3.
- Tier 2 (`tier2_boundaries`): Boundary/negative guards & `gemini-frontend-design/SKILL.md` invariants.
- Tier 3 (`tier3_combinations`): Cross-page theme/canvas/nav & track multi-step pairwise flows.
- Tier 4 (`tier4_scenarios`): Real-world judge/user journeys, 28 Pillow-checked screenshots, keyboard/a11y.
"""

from __future__ import annotations

__version__ = "1.0.0"

TIER_MODULES: dict[str, str] = {
    "1": "e2e.tier1_features",
    "2": "e2e.tier2_boundaries",
    "3": "e2e.tier3_combinations",
    "4": "e2e.tier4_scenarios",
}

TIER_LABELS: dict[str, str] = {
    "1": "Tier 1: Feature Coverage",
    "2": "Tier 2: Boundaries & SKILL.md Quality Invariants",
    "3": "Tier 3: Cross-Feature Pairwise Combinations",
    "4": "Tier 4: Real-World Judge & User Scenarios",
}

TIER_MIN_COUNTS: dict[str, int] = {
    "1": 45,
    "2": 55,
    "3": 16,
    "4": 6,
}

__all__ = [
    "__version__",
    "TIER_MODULES",
    "TIER_LABELS",
    "TIER_MIN_COUNTS",
]
