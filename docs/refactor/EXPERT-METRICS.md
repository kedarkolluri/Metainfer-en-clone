# Boundaries of expert performance metrics (C13)

`computeExpertMetrics` exposes `proposals` / `accepted` / `completed` / `pruned` /
`costUsd` / `avgCycleLatency`, where `accepted` only means "the number of nodes this expert created that moved into a non-
proposed state"; it is an **observation field**, not a basis for ranking, rewards or automatic promotion.

The Goodhart use C13 objects to is "scoring experts by acceptance rate and assigning tasks accordingly". This branch has no
such path:

- `accepted` is not written back to the roster and does not affect `expert_hire` / `expert_drain` / `expert_fire`.
- The curator looks only at deterministic recall and `falseCloseRate`, not `accepted`.
- Review/proposal trade-offs go through `submitIntent`'s claim predicates and C7 citation records, which do not accept
  "high acceptance rate" as evidence.

So the `accepted` field in QA §Q4-4-6 does not contradict C13's "don't look at acceptance rate": the field is for diagnosing
throughput and workload, not for judging quality. Quality signals are `citationErrorRate`, metric improvements attributed to the expert,
prediction calibration and `dupRateByExpert` (the last two are still 5.3 capabilities and are not passed off as done in this row).
