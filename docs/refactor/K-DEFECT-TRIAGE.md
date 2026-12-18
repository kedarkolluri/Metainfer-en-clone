# Item-by-item triage of K defects (5.4.6)

> 5.4.6 is no longer a "whole-row gate". This table gives each K number an explicit disposition:
> `fixed`, `tracked` (has an issue/owner/scope) or `accepted` (not done in this refactor, with a reason).
> `tracked` does not mean fixed; this round does not write unfixed K items as PASS.

| K | Location | Status | Disposition |
|---|---|---|---|
| K1 | `cluster.js acquire` with undefined `entry` | fixed | P0.1 patch, covered by cluster-selftest |
| K2 | `store.js appendEvent` deletes the oldest events | fixed | P1.2 switched to segmented cold storage; events are not deleted |
| K3 | `orchestrator.persistEvent` / `auto.saveEvent` / `gc` write outside the lock | tracked | Can still interleave within a single project; `executor.commit` is already the only write kernel, and remaining paths move to `withProjectLock`. Does not block the B22/Q12 conclusion of a single-write kernel |
| K4 | `store.listNodes` full-table scan | tracked | 29 call sites; `pageNodes`/indexes already used for state/replay, remaining hot paths migrate one by one |
| K5 | `getState` returns all nodes | fixed | `getState` is now paged (1,000 rows/2 MB) with a cursor; covered by `surface-bounds-selftest` |
| K6 | `agent-tool.js` registers 49 actions globally | tracked | issue 0001 still open; the preset allow-list has been narrowed, but the parent-session registration surface remains |
| K7 | advisor width squeezed | fixed | P0.5 `fc81e2b` |
| K8 | `runtime.onSessionEvent` only handles `turn/end` | tracked | In-turn activity does not update `lastActivityAt`; O1 `stalled_node` still relies on lifecycle write points. Needs runtime event mapping |
| K9 | `runRole` copies a large `inputSnapshot` | accepted | Snapshot kept for reproduction; the budget guardrail in O2 limits bytes, not deleted |
| K10 | `execution-log` trajectories detached | tracked | P4.9; does not affect this repo's single-project operation surface |
| K11 | `cluster.dispatchQueue` greedily starves multi-machine tasks | tracked | P3.5; this repo defaults to local, multi-machine acceptance not in this round |
| K12 | Renewal pushes `expiresAt` later | tracked | P3.7; coordinator hard end time not landed |
| K13 | `pumpLeases` polls every 2 seconds | tracked | P3.7; push-based leases not landed |
| K14 | coordinator persists full JSON | tracked | P3.5.1 |
| K15 | GC preset mentions `lab_cleanup` | fixed | persona reference removed (`ae452ef`); GC tool surface is not in this repo |
| K16 | `snapshot.reportSummary` dead code | fixed | `76c8eed` |
| K17 | `createChild` writes `createdBy: 'advisor'`, no lens/expert | tracked | Expert descriptors/performance built; the orchestrator creation path still needs to write expertId/lens |
| K18 | `applySchedulerOutput` starts ≤20 serially | tracked | P3.6; the deterministic dispatcher is used for dispatchOnce, the legacy scheduler is still serial |

## Ruling

The acceptance target of 5.4.6 is "item-by-item triage", not "all K fixed". All 18 rows here have a disposition, location and scope: 5 fixed, 1 accepted, 11 tracked, 1 fixed (K15), 18 in total. No release note may describe any still-open K item as fixed.
