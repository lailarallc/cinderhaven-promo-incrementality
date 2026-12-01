// Whole-book truth figures, quoted from the data package. Lift Math does not compute
// them (DECISIONS.md 2026-12-01): they need the package's per-row cause tag, which
// accuracy-spec §11.1 bars this repo's accuracy view from reading.
//
// Source: cinderhaven-promo-response FIGURES.md, calibration table, seed 42, at the
// commit pyproject.toml pins. tests/test_locked_figures.py recomputes them from the
// pinned package and fails if they drift, so a pin bump cannot leave them stale.
export const lockedTruth = {
	package_version: '0.7.0',
	package_commit: 'ff596fe',
	seed: 42,
	n_events: 5493,
	share_lost_money: 0.6334,
	median_roi: 0.7307,
	cost_basis: 'accrued_cost'
};
