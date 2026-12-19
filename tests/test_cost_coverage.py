"""Covered cost: margin and cost are compared over the same volume (spec §2.6 amendment).

A method scores only some of an event's promoted store-weeks. Before 2026-12-18 the
event's margin came from those rows while its whole accrued cost was charged against
it, so partly covered events looked worse than they were. These tests pin the rule on
a hand-worked frame, then hold it as an identity over both real methods.
"""

import numpy as np
import pandas as pd
import pytest

from incrementality import method0, method1
from incrementality.common import assemble


def _assemble(events, scored, promoted_units):
    ev = pd.DataFrame(events, columns=["promo_id", "accrued_cost"]).assign(
        sku="S", retailer_id="R", promo_type="TPR", plan_status="executed", story_tag=None
    )
    rows = pd.DataFrame(
        scored, columns=["promo_id", "store_id", "observed_units", "incremental_margin_cents"]
    ).assign(baseline_units=1.0, complied=True)
    result = assemble(ev, rows, pd.Series(promoted_units, dtype="float64"), "m", "why")
    return result.events.set_index("promo_id"), result.portfolio


def test_partly_covered_event_is_charged_only_its_covered_share():
    # $100 of cost over 40 units; the method scored 30 of them and found $80 margin.
    # Covered cost is $75, so the event made money. Against the full $100 it "lost".
    ev, pf = _assemble([("P", 100.0)], [("P", "A", 30, 8000)], {"P": 40})
    assert ev.loc["P", "accrued_cost_cents"] == 10000  # observed spend is untouched
    assert ev.loc["P", "covered_unit_share"] == 0.75
    assert ev.loc["P", "covered_cost_cents"] == 7500
    assert ev.loc["P", "roi"] == pytest.approx(8000 / 7500)
    assert not ev.loc["P", "lost_money"]
    assert pf["n_lost_money"] == 0
    assert pf["portfolio_roi"] == pytest.approx(8000 / 7500)


def test_share_weights_by_units_not_by_store_count():
    # One of two stores scored, but it sold 90 of the 100 units: 90% of the cost.
    ev, _ = _assemble([("P", 100.0)], [("P", "A", 90, 0)], {"P": 100})
    assert ev.loc["P", "covered_cost_cents"] == 9000


def test_fully_covered_event_keeps_its_full_cost():
    ev, _ = _assemble([("P", 100.01)], [("P", "A", 10, 1), ("P", "B", 30, 1)], {"P": 40})
    assert ev.loc["P", "covered_cost_cents"] == ev.loc["P", "accrued_cost_cents"] == 10001


def test_unscored_event_has_no_covered_cost_and_stays_out_of_the_portfolio():
    ev, pf = _assemble([("P", 100.0), ("Q", 50.0)], [("P", "A", 20, 500)], {"P": 40, "Q": 10})
    assert pd.isna(ev.loc["Q", "covered_cost_cents"])
    assert pd.isna(ev.loc["Q", "covered_unit_share"])
    assert pf["covered_spend_cents"] == 5000
    assert pf["total_accrued_spend_cents"] == 10000


def test_event_with_no_units_sold_keeps_its_full_cost():
    ev, _ = _assemble([("P", 100.0)], [("P", "A", 0, -200)], {"P": 0})
    assert ev.loc["P", "covered_cost_cents"] == 10000
    assert ev.loc["P", "lost_money"]


@pytest.fixture(scope="module", params=[method0, method1], ids=["method0", "method1"])
def result(request):
    return request.param.estimate()


def test_both_methods_compare_margin_and_cost_over_the_same_units(result):
    import cinderhaven_promo_response as pr

    _, delta = pr.load()
    promoted = delta[delta["promo_id"].notna()]
    total = promoted.groupby("promo_id")["observed_units"].sum()
    covered = result.rows.groupby("promo_id")["observed_units"].sum()
    est = result.events[result.events["estimable"]].set_index("promo_id")

    expected = np.rint(est["accrued_cost_cents"] * (covered / total).reindex(est.index))
    assert (est["covered_cost_cents"].astype("float64") == expected).all()
    assert (est["covered_cost_cents"] <= est["accrued_cost_cents"]).all()
    # The fix must bite: both methods leave some promoted volume unscored.
    assert (est["covered_unit_share"] < 1).any()

    lost = est["net_margin_cents"] < est["covered_cost_cents"]
    assert (est["lost_money"] == lost).all()
    pf = result.portfolio
    assert pf["n_lost_money"] == int(lost.sum())
    assert pf["covered_spend_cents"] == int(est["covered_cost_cents"].sum())
    assert pf["portfolio_roi"] == pf["net_incremental_margin_cents"] / pf["covered_spend_cents"]


def test_method1_finds_fewer_losses_because_its_baseline_is_lower():
    # The Scorecard says this in words. Same store-weeks for both methods, so the gap is
    # the baseline and not which promotions each one could score.
    r0, r1 = method0.estimate(), method1.estimate()
    key = ["promo_id", "store_id", "week_ending"]
    shared = r0.rows.merge(r1.rows, on=key, suffixes=("_0", "_1"))
    assert shared["baseline_units_1"].sum() < shared["baseline_units_0"].sum()

    e0, e1 = (r.events[r.events["estimable"]].set_index("promo_id") for r in (r0, r1))
    both = e0.index.intersection(e1.index)
    assert e1.loc[both, "lost_money"].sum() < e0.loc[both, "lost_money"].sum()
