# Rulings and open questions during the refactor

> Rule: on ambiguity → choose the **simplest reversible** option → record it here; anything that code/tests can answer doesn't stay in the doc.
> Each entry has the form "question → ruling → impact → reversibility".

## Ruled (landed this round)

### A1. Narrowing the schema per preset is not possible

- **Question**: B1 requires "the advisor can only call read-only tools", but DSH's `ctx.tools.register` schema is **global and static**:
  the same action enum is visible to every session, with no per-session schema.
- **Ruling**: keep the schema global; in `execute(args, exec)` of `host/agent-tool.js`, use
  `actorFromToolExecution(exec)` to take `session.header.meta.agentPreset` and pass it to
  `authorizeAction`; out-of-scope calls return `forbidden_action` + `allowed` + `nextStep`.
- **Impact**: the model can still see every action name (no longer listed in the persona), but calls are rejected; issue 0001's
  "if it can call it, it calls it" becomes "it calls, gets rejected, and knows who to ask".
- **Reversibility**: if DSH supports per-session schemas in future, just delete the handler branch.

### A2. The 100 ms budget of `dispatchOnce` excludes experiment bootstrap

- **Question**: `runtime.start` creates a git worktree / child agent session and takes seconds; fitting it into 100 ms is impossible.
- **Ruling**: the budget is defined as "deterministic selection + broker lease + kernel `node.claim` + launcher call";
  `runtime.start` runs asynchronously inside the launcher and is not counted. Tests in `dispatch-once-selftest.mjs`
  and `scale-selftest.mjs` measure with a fake launcher.
- **Impact**: the metric honestly reflects the "fast scheduling path" and is not polluted by experiment start time.
- **Reversibility**: none (a definition question, not an implementation choice).

### A3. The ledger is an event projection, not a new table

- **Question**: B21/ledger needs reads and writes, but a new table would introduce a second source of truth (the SSOT rule in CLAUDE.md).
- **Ruling**: `ledger/*` events are the only truth; the reader in `host/context/ledger.js` projects incrementally by `seq`;
  `ledger_update` only appends events and bumps revision.
- **Impact**: restart-safe and replayable; the cost is that the first read scans events (O(1) incremental once indexed).
- **Reversibility**: high (the reader can be dropped).

### A4. Budgets/water marks/limits use audited values, not old plan values

- **Question**: the old plan said exploration 40 queries / 60k tokens / 10 min, low water mark 60 s, `maxNodes` 1000.
- **Ruling**: use the audit ruling: exploration **4 / 20,000 / 240 s**; low water mark **300 s remaining / debounce 60 s /
  minGap 30 s**; `maxNodes` wizard and service limit **20,000** (default still 60).
- **Impact**: leaner advisor context; planning triggers earlier; large projects can be imported.
- **Reversibility**: change the constants.

### A5. `kernel.strictWrites` defaults to `throw` in production

- **Question**: early on, 64 legacy direct writes (runtime/gc/reconcile) hadn't moved to the executor; `throw` would break the live Host.
- **Ruling**: all production writes have moved to `kernel.executor` (`commit`/`recover`/`deleteProject` hold the ALS permit);
  the store's `save*/appendEvent/deleteProject/deleteEventRecord` all go through `guardWrite`; the default becomes `throw`.
  **No** automatic bridge from store writes → executor (it would hide the migration debt).
- **Impact**: any write that bypasses the executor gets `unpermitted_write` and is counted; tests cover both the service success path and
  direct deletion being rejected.
- **Reversibility**: a config option.

### A6. `state` is an index; single-node details are fetched separately

- **Question**: full `state` at 5k nodes is about 80 MB (incl. report/prompt); UI polling cannot carry that.
- **Ruling**: `getState` uses `slimStateNode` (prompt 400 chars, report keeps only `headline ≤300`,
  drops `reportText`, adds `promptChars/promptComplete/reportChars/reportAvailable`);
  the selected node is fetched in full via `GET /node` and cached, refreshed after save. **Stored reports are never truncated** (D16).
- **Impact**: 4.13 MB / 47 ms @5k; "report truncated" only happens at the index layer, with explicit fields.
- **Reversibility**: high (just return everything).

### A7. Client deltas: merge when possible, otherwise fetch everything

- **Question**: the changed rows of `changes_since` only have index fields, so merging directly may lose fields.
- **Ruling**: `applyChangeDelta` merges index fields only when "every id is known"; unknown/new/overflow
  (`full:true`) always falls back to the full `state`. Merged nodes are marked `_delta`, and selection still uses `/node` for the full node.
- **Impact**: 1.5 s polling drops from MB to KB; correctness is backstopped by "fall back to a full fetch".
- **Reversibility**: high.

### A8. Unlisted preset = deny by default, with an operator exception

- **Question**: `PRESET_POLICIES` lacked `lab-chat`/`lab-merge`/`lab-dashboard`, and `allowedActions`
  fell back to everything for unknown presets, so a `lab-chat` session could `delete_project` (re-check B1).
- **Ruling**: unlisted **presets** use `DEFAULT_PRESET_ACTIONS` (15 read-only actions), with actor kind
  recorded as `LEGACY`, and even dispatch authorization is refused; only operator/UI sessions **without a preset** keep everything.
  The three real presets get explicit policies (chat can change planned, merge/dashboard read-only).
- **Impact**: issue 0001's default branch goes from "everything" to "read-only"; new presets must write a policy first.
- **Reversibility**: high (change a constant).

### A9. Unimplemented actions are removed from the enum; implemented actions agree across three tables

- **Question**: `intent_*`/`experts_*`/`curator_*` were in the schema enum early on but had no service branch, so calls always got
  `unknown_command` (re-check B15/S11).
- **Ruling**: don't advertise what isn't implemented; `intent_submit/list/withdraw`, `expert_list/recall`,
  `curator_nominate/outcome/reset` exist in all three of `ACTION_ENUM`, `ACTION_CATALOG` and the handler,
  and likewise `dag_*`/paging/the three claim actions/`health`. The old names `experts_list`/`expert_upsert`/`curator_scan`
  are removed permanently. `ACTION_ENUM == ACTION_CATALOG == set with a handler` is guarded by tests.
- **Impact**: a new action must be added in three places at once; tests will remind you.
- **Reversibility**: high.

### A10. Source limit on report summary vs D16 "never truncate stored reports"

- **Question**: D16 says stored reports are never truncated; re-check B26 says reports have no limit at the source (summary has no `maxLength`).
- **Ruling**: put the limit at the **write boundary**, not the read/index layer: the `structured_output` schema rejects
  summaries over 500 characters outright, and the prompt says so; when an external driver bypasses the schema,
  `normalizeNodeReport` clamps before persisting and derives a Host-owned `headline ≤300`.
  So a persisted report is still complete and is never truncated a second time by the UI; A6's index slimming takes only the headline.
- **Impact**: longer narrative must go into `changes/metrics/reproduce`; index fields no longer carry long text.
- **Reversibility**: medium (loosening the schema returns to the old behaviour).

### A11. Tests must be able to go red on the defect

- **Question**: the re-check found 4 tests that stayed green while the feature was broken (grep `causeId`, `thrown === null`,
  parsing only quoted keys, hard-coded actor). A passing test does not mean the path works.
- **Ruling**: every assertion must drive the real path (store+kernel+service+tool wrapper/runtime);
  assertions that cannot naturally go red get a "mutation check" (false results from silent acceptance/wrong codes must fail).
  All four tests were run first with the RED output recorded, then turned green after the fix.
- **Reversibility**: high.

### A12. Hard byte budgets for `dag_*`

- **Question**: `dag_map` is 372,846 B with 5,000 owners; `dag_walk` only has a row limit.
- **Ruling**: `dag_map` defaults to 6 KB, `dag_walk` to 24 KB/200 rows; prefix bisection guarantees that the whole response, including truncation metadata,
  stays within budget; all `dag_*` carry `revision`; `dag_diff` honours `sinceRevision` with an in-process history of 16 snapshots,
  and unknown/ahead revisions return `diff_unavailable` instead of fabricating a diff.
- **Reversibility**: high (constants/parameters).

### A13. HTTP lists are paged by default

- **Question**: `/state` with 5,000 nodes is 4.13 MB; transcript/replay/MCP lists are unbounded.
- **Ruling**: `/state` defaults to 1,000 nodes/page + `nextCursor`, and the client's `fetchStateAll` pages automatically;
  transcript defaults to 200 rows, replay 2,000/2,000, MCP list_nodes 100 rows; the internal `getState`
  can still fetch everything explicitly (scale tests), but HTTP exits must be bounded and carry `_truncated`.
- **Reversibility**: high.

## Scope ruling on capability rows (2026-11-11, after the round 25 independent re-check)

> Purpose: split the still-open capability rows into three tiers, **committed**, **deferrable**, **explicitly not doing**,
> and give each row of the 174-row ledger exactly one status. The row-by-row ledger is in
> [`ACCEPTANCE-LEDGER.md`](ACCEPTANCE-LEDGER.md); this section keeps the scope ruling on the **10 explicitly-not-doing** rows.
> This section is round 25's historical scope ruling; round 27 superseded it with §54.6:
> **156 PASS / 8 FAIL / 10 N/A**, residual 0 must / 0 should / 0 explicitly not doing + 8 owner-override not closed.
> The old §53 154/10/10 is kept only as historical fact.

### Ruling criteria

- **Must**: already in the v2 acceptance commitment, or not doing it would directly break correctness, security, operability or the scale budget;
  a complete release cannot be claimed until it is closed.
- **Should**: clearly valuable, but can be scheduled by priority after v2; does not block current acceptance, and is not pretended done.
- **Explicitly not doing**: conflicts with the already-ruled D6/D7 or the v2 architecture direction, or has been replaced by a simpler mechanism; kept in
  the checklist as "known not doing" and no longer chased as a FAIL. **Explicitly-not-doing must not cite a replacement mechanism that doesn't exist.**

### Remaining concrete rows (10 rows, classified one by one)

| Row | Class | One-line reason |
|---|---|---|
| B11 | Explicitly not doing | D7 chose "scope partitioning + escalation routing"; no branch/lead/chief three levels and no `BranchReport`. |
| B12 | Explicitly not doing | The single-chief "exception arbiter" model conflicts with D7's no-fixed-hierarchy; no chief. |
| B14 | Explicitly not doing | The 10-minute veto window presupposes a chief approval gate; v2 handles exceptions with dispute/arbiter and builds no such window. |
| B16 | Explicitly not doing | D6 explicitly rejected resident sessions + a `submit` tool; v2 keeps one-shot activations. |
| Q8 | Explicitly not doing | Fixed three-level review was cancelled by D7; the value of context slicing moves into the maps and budgets of Q9/Q14. |
| 5.4 | Explicitly not doing | "Layered review (if needed)" was replaced by D7's scope partitioning and is no longer a capability to build. |
| C2 | Explicitly not doing | The question presupposes "a single chief exists"; v2 has no chief, so the premise fails. |
| C8 | Explicitly not doing | Weighted governance where "creating a child node is a vote" is not part of v2's intent/claim model; no vote quotas. |
| C14 | Explicitly not doing | A one-time downtime cutover is accepted; migration is not an automatic capability and the release note must say so. |
| 5.3.10 | Explicitly not doing | The same three-level review as Q8/5.4, cancelled by D7; not implemented again. |

> Count: **must 0 / should 0 / explicitly not doing 10 = 10**. §51 closes C1; §53 independently closes O3/B13/5.3.9.
> `A11`, `S5`, `5.3.7`, `5.4.2`, `5.4.6` stay PASS, see §48.1; the independent verdicts of `5.2`/`5.3`/`5.3.3` still follow the ledger.

### Index of independent conclusions (incl. the closed B22)

| Row | Status | Handling |
|---|---|---|
| B22 | **PASS (§46.7 independent replay)** | All 48 method+path pairs have policy; on 14 token routes absent/forged both give `actor_required`, valid enters the handler; body `actor`/`actorKey`/`actorId` stripped recursively; destructive `/commands` operations still `human_confirmation_required`; `authorizeIrreversibleTool(...,null)` no longer synthesizes a human. Attribution observation (non-blocking) in §46.7.5. |
| U2 | **PASS (§43 independent replay)** | Mixed p0/p1/p2: 100/100 rows have a why, #100 present, #101 absent, showing 100 of 150; the 100 ids of queueRows and queueOrder match exactly. |
| A11 | **PASS (§48.1 sampled this time)** | Real `/metrics.byRole.advisor` has `duration.p50/p90` and `failRate=0.25`; failure rate/latency can be read directly. |
| S5 | **PASS (§48.1 sampled this time)** | 10,500 events/nodes, replay 100/100, 29,735 B, 11.0 ms, under 1 MB/2 s. |
| 5.3.7 | **PASS (§48.1 sampled this time)** | Real orchestrator + fake git automatically creates merge `n-0002`, and repeated calls don't recreate it; conflicts are still handled with `finish_merge`. |
| 5.4.2 | **PASS (§48.1 sampled this time)** | `retentionPlan` is read-only, `destructive:false`; the session id list is unchanged before and after the call, no silent deletion. |
| 5.4.6 | **PASS (§48.1 sampled this time)** | 18 K numbers, 6 fixed / 1 accepted / 11 tracked; K3/K4/K8/K17/K18 still tracked. |
| U12 / 5.3.13 / 5.2 / 5.3 / 5.3.3 | §40/§38 PASS | Earlier independent conclusions unchanged; 5.3.3 not double-counted. |
| Q3 | §36 PASS | In-project preemption already PASS; not double-counted. |
| 1.3 / U1 / U3 / B23 / 5.3.14 | concluded in §38 | Independent PASS, not flipped back by the scope table. |
| A20 / S12 | earlier PASS | Dashboard partial alert and restart first-read budget closed. |

### Impact

- §53's historical books are **154 PASS / 10 FAIL / 10 N/A**; the §54.6 independent replay is **156/8/10**, closing only B12/C2.
- **must 0 / should 0 / explicitly not doing 0 / owner-override not closed 8**; the release gate is **not** cleared, and the release is **NO-SHIP**.
- The release notes must state that **browser, real provider, session-id rehydration** are unverified; they cannot claim all 174 rows implemented, nor 166/0/8.
- C14's downtime cutover boundary is in [`RELEASE-NOTES.md`](RELEASE-NOTES.md).

## Open (to confirm before the next round starts)

1. ~~Write entry point for the intent log~~: decided that `createProposed` / `setNodePriority` / the dispatch envelope
   generate the intent within the same executor commit, so basis and action share a revision; tools can also
   append expert judgments with `intent_submit`.
2. **Reasons for rejecting proposals**: `rejectProposal` still deletes silently; feeding the reason into the next round's advisor context requires changing
   the snapshot schema (`rejectedProposals`). Not done this round.
3. ~~`experts_list` / `curator_*`~~: Stage 4 implemented `expert_list` / `expert_recall` /
   `curator_nominate` / `curator_outcome`; the old names `experts_list`/`expert_upsert`/`curator_scan`
   stay removed.
4. ~~Full i18n migration~~: `locale/{en,zh}.json` contain 1,347 keys and are the **single source**; the client dictionary is
   generated one-way by `npm run locale:sync`, and `locale-selftest` goes red when the client drifts (it does not write back to JSON).
5. The **5 MB `getState` budget** comes from this round's audit, not an original design item; if 20,000-node projects become normal,
   the budget needs to become "≤ 0.9 KB per node" and scale linearly.

## Environment facts (to avoid repeating mistakes)

- Node v24.22.2; tests use the in-memory domain from `scripts/lib/memory-domain.mjs` and never touch real storage.
- DSH storage table keys must match `^[a-zA-Z0-9_-]+$` (node keys use `${projectId}__${nodeId}`).
- The plugin is installed into the live profile as a symlink; changes take effect on the **next Host restart**; this round did not restart the Host
  and did **not** write `~/.dsh/storages/*` (read-only).
- Browser drawing not measured: this repo's test environment has no Playwright/browser; `ui-selftest.mjs` only tests the view-model,
  and IMPLEMENTATION.md explicitly marks it `not measured` without faking a frame rate.

## Owner override (round 27, 2026-11-11): the checklist takes precedence over the D6/D7/chief premises

> This section is the owner's new ruling on the ten "explicitly not doing" rows **B11, B12, B14, B16, Q8, 5.4, C2, C8, C14, 5.3.10**.
> It **explicitly overturns** the following old rulings; the old rulings stay above as history
> and are no longer this round's acceptance criteria.
>
> **Independent re-check (`VERIFICATION.md` §54.6, HEAD `59f5283`): 156 PASS / 8 FAIL / 10 N/A.**
> That historical conclusion is kept. Round 28 wiring evidence is in **§55: 166 PASS / 0 FAIL / 8 N/A**;
> B11/B14/B16/Q8/5.4/C8/C14/5.3.10 are closed through production entry points, and `5.1.1/5.1.3` close with them.

### Ruling

1. **D6 (stateless activation) is overturned**: B16 requires resident sessions + a `submit` tool. The implementation uses a Host-side
   resident session (`host/experts/resident.js`, `openResidentSession` /
   `callResidentTool` / `closeResidentSession`): one session can make multiple tool calls,
   `submit` is part of the tool surface, the budget is `maxQueries=4`, `20k tokens`, `240s`, and it keeps
   compaction records. "One-shot structured output" is **no longer** treated as B16's only exit.
2. **D7 (scope partitioning + escalation routing, no fixed hierarchy) is overturned**: B11/Q8/5.4/5.3.10 require
   three levels branch → lead → chief. The implementation uses `host/experts/hierarchy.js`:
   L0 is a `BranchReport` per branch (≤15 nodes/20 KB, cannot create nodes), L1 is 1–2 leads
   (can materialize, `createdBy=lab-lead`), L2 is exactly one chief (exception arbitration + veto).
3. **The "no chief" premise is overturned**: B12/C2/B14 require a single chief, exception routing and a 10-minute
   veto window. The implementation uses `chiefPolicy`, `resolveHighReview`, `sweepHighReviews`;
   the chief is invisible to peer experts but visible to the operator/itself.
4. **C14's "accept a one-time downtime cutover" is overturned**: replaced by phased switches + the S14 parity gate.
   `dispatch.strategy`, `expertsMode`, `contest.mode` advance phase by phase; in phases 2/3 without
   `parity.ok=true`, `advanceMigration` returns `parity_required` and does not write the config.

### Don't disguise "implementation differences" as "reinterpretation"

- In this project `config.experts` is the **expert roster array** and cannot also carry `experts.mode`.
  So the new switch lives in `config.expertsMode` (and is shown explicitly in `migrationStatus` as
  `switches.experts`). This is where the field lands, not a narrowing of B11/Q8's hierarchy requirement.
- `C14`'s `dispatch.strategy` values include `legacy-llm` / `shadow-deterministic` /
  `deterministic`; this round only verified it at the config/S14 gate layer, did not restart the Host, and did not wire the old LLM
  dispatcher back into the runtime.
- `B16`'s Host-side resident session has been tested with multiple calls; a DSH child activation itself still returns only one
  structured result. **This round does not claim** DSH-level multi-turn continuation is done; if
  acceptance requires "multiple turns within the same DSH child activation", that must be verified separately after a Host restart, and this section's
  Host session evidence cannot pass for it.
- `B14`'s 10-minute window follows the Host clock; the timeout sweep is in `sweepHighReviews`, and nodes are kept as
  `unreviewed`, never auto-deleted or auto-approved.

### Answers to the old reasons

| Row | Old reason | Why it no longer applies / why the checklist doesn't change |
|---|---|---|
| B11 | D7 chose scope partitioning | The owner explicitly requires the three levels from the checklist; scope partitioning is kept as L0's branch slicing, and the hierarchy is not cancelled. |
| B12 | D7 has no fixed hierarchy, no chief | The single chief is the checklist's exception arbiter, not an approval gate; `chiefActivationMetrics` keeps the ratio within the exception budget. |
| B14 | The chief approval gate doesn't hold | Changed to optimistic forward commits: L1 materializes p2 first, and the chief can only veto within the 10-minute window; there is no "approve first, then create". |
| B16 | D6 rejects resident sessions | The owner requires acknowledging Q9-3's mechanism change; the Host resident session has landed, and the DSH multi-turn boundary is above. |
| Q8 | D7 cancelled fixed three-level review | The checklist's L0/L1/L2, six escalation codes, evidence pointers and 3x compression are all implemented and tested. |
| 5.4 | D7 cancelled layered review | There are now real coverage/compression/chief-ratio metrics, not redundant votes on the same snapshot. |
| C2 | Presupposes a single chief, premise fails | The owner restored the premise; per-lead/epoch quotas and escalation-rate alert/tighten codes are added on top. |
| C8 | Creating a child as a vote is not part of v2 | Production `createChild` now writes `childVotes`, and duplicates/quota/same expert same node are all refused weight. |
| C14 | Accept a one-time downtime cutover | Changed to phased switches + parity gate; the Host is still not restarted, runnable zero-downtime evidence in §54. |
| 5.3.10 | Same three-level review as Q8/5.4 | No longer "a duplicate row of the same gap", but a reuse of the hierarchy implementation that has landed. |

> **§54.6's independent conclusion once rejected these 8 rows; §55 is the round-28 wiring re-check.** Production `orchestrator.step` now really activates branch/lead/chief, `runCycle` calls the timeout sweep, the agent tool exposes resident sessions, branch compression switched to the raw subtree + all-level validation, C8 reads the `lab-lead` budget, and C14 adds the `project.migration` gate. §55.2 records the red→green re-plant for each row.

### Boundaries still unverified

- The Host was not restarted; new trajectory assets were verified with Playwright route fulfillment, and the production asset cache still needs one Host restart to refresh. **The client.js menu/replay/empty-dashboard fixes are served by the current Host straight from disk and were verified in a real browser.**
- No real provider calls; a DSH child activation still returns only one structured result.
- The independent verifier's §53 (154/10/10) and §54.6 (156/8/10) are both kept as historical facts; the §55 author books are **166/0/8**.
- Still not measured: C3/C4/C9/C10/C11/5.1.5/S8/S9.
- **B12/C2 passed independently**: B12 peers cannot see the chief; C2 per-lead/epoch quota with 2/4 tighten, 1/4 alert.
