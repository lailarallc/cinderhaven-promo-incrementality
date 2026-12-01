"""The accuracy page's whole-book truth figures match the pinned data package.

The page quotes two figures from the data package's FIGURES.md (seed 42): the share
of events that truly lost money and the median true ROI, against ``accrued_cost``.
Lift Math does not publish its own computation of them (DECISIONS.md 2026-12-01).
This test recomputes them the way the package's calibration harness does, so a pin
bump that moves them fails here instead of leaving stale copy on the page.

It reads truth and the per-row cause tag. It lives in ``tests/``, which the truth gate
does not scan; ``src/incrementality/accuracy.py`` still never reads the cause tag.
"""

import re
from pathlib import Path

import cinderhaven_promo_response as pr
import pytest
from cinderhaven_promo_response import truth

LOCKED_JS = Path(__file__).resolve().parents[1] / "web" / "src" / "lib" / "lockedFigures.js"


def _locked():
    text = LOCKED_JS.read_text(encoding="utf-8")
    fields = dict(re.findall(r"^\s*(\w+):\s*'?([^',\n]+)'?,?$", text, flags=re.M))
    return fields


def test_locked_figures_match_the_pinned_package():
    locked = _locked()
    assert locked["package_version"] == pr.__version__

    events, delta = pr.load()
    truth.assert_aligned_with_observed(delta)
    rows = truth.load_truth()
    rows = rows[rows["caused_by_promo_id"].notna()].copy()
    rows["retailer_id"] = rows["store_id"].str.rsplit("-S", n=1).str[0]
    rows = rows.merge(
        pr.economics()[["sku", "retailer_id", "unit_margin"]], on=["sku", "retailer_id"], how="left"
    )
    assert rows["unit_margin"].notna().all()
    rows["net_margin"] = (rows["lift_units"] - rows["dip_units"] + rows["transfer_units"]) * rows["unit_margin"]

    per_event = rows.groupby("caused_by_promo_id")["net_margin"].sum()
    book = events.set_index("promo_id").join(per_event.rename("net_margin"))
    book["net_margin"] = book["net_margin"].fillna(0.0)
    scored = book[book["accrued_cost"] > 0]
    roi = scored["net_margin"] / scored["accrued_cost"]

    assert len(scored) == int(locked["n_events"])
    assert float((roi < 1.0).mean()) == pytest.approx(float(locked["share_lost_money"]), abs=5e-5)
    assert float(roi.median()) == pytest.approx(float(locked["median_roi"]), abs=5e-5)
