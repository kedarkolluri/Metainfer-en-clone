# 07 · Async expert architecture refactor: implementation plan

> **Readers**: the coding agent carrying out this refactor, and the engineers reviewing it.
> **Baseline**: MetaInfer repo `867d277`, subdirectory `dsh-metainfer-research-lab/` (plugin version 0.11.0).
> **Companion patch**: `metainfer-lab-async-foundation.patch` (`git apply` at the repo root), containing the foundation code and tests for phases 0–3.5 of this plan; see §2.
> **Date**: 2026-11-09.

This is a directly executable plan. Each work package (WP) states its goal, which files to change, concrete steps, invariants to keep, tests and acceptance criteria. Work in order; stop and ask a human when you hit an item marked "to confirm" in §5 or when a spike conclusion overturns the default approach, and otherwise follow this doc's defaults.

---

## Contents

- [0. Execution rules](#0-execution-rules)
- [1. Background: why refactor, and into what](#1-background-why-refactor-and-into-what)
- [2. What the companion patch already contains](#2-what-the-companion-patch-already-contains)
- [3. Baseline code facts and known defects](#3-baseline-code-facts-and-known-defects)
- [4. Global constraints (inviolable)](#4-global-constraints-inviolable)
- [5. Decision list](#5-decision-list)
- [6. Target architecture and code layout](#6-target-architecture-and-code-layout)
- [7. Core contracts](#7-core-contracts)
- [8. Storage and migration](#8-storage-and-migration)
- [9. Switches (feature flags)](#9-switches-feature-flags)
- [10. Phases and work packages](#10-phases-and-work-packages)
- [11. Tests, simulator and invariants](#11-tests-simulator-and-invariants)
- [12. Cutover and rollback](#12-cutover-and-rollback)
- [13. Observability: event catalog and metrics](#13-observability-event-catalog-and-metrics)
- [14. Risks and branching on spike conclusions](#14-risks-and-branching-on-spike-conclusions)
- [15. Definition of done](#15-definition-of-done)
- [Appendix A. Mapping design record items to work packages](#appendix-a-mapping-design-record-items-to-work-packages)
- [Appendix B. File change index](#appendix-b-file-change-index)

---

## 0. Execution rules

1. **Branches**: start from `refactor/async-foundation` (the branch with the patch); one branch per phase, `refactor/p<phase>-<topic>`, merged after the phase passes acceptance.
2. **Commits**: at least one commit per WP; commit messages start with the WP number, e.g. `P1.7c: migrate gc.js writes to executor`. Don't mix two WPs in one commit.
3. **Must pass before every commit**: `npm test` (run in the plugin directory). Add new test scripts to the `test` script in `package.json`.
4. **Progress record**: maintain `docs/refactor/PROGRESS.md`, a table: WP number, status (todo / doing / done / blocked), commit hash, deviation notes. Anywhere you don't follow this doc, explain why in "deviation notes".
5. **Follow the repo rules** in `AGENTS.md`: no one-off patches, no hard-coded ids, no leftover temp scripts or debug routes; new features need a data layer, a generic API, UI, tests for success and failure paths, and lifecycle docs.
6. **Plugin constraints** (see the header comment of `index.js`): no importing `@deepseek-ai/*`, only Node built-in modules, the MCP SDK and `zod`; stay Windows-compatible (use `node:path` for paths, don't assume `/`).
7. **UI copy**: any new UI copy updates both `locale/en.json` and `locale/zh.json`.
8. **When to stop and ask a human**:
   - decisions in §5 with status "to confirm" must be confirmed before the corresponding WP starts;
   - a spike's (P0.4–P0.8) conclusion doesn't match the assumptions in §14;
   - a phase fails acceptance and the cause still can't be located after two attempts;
   - existing user data would need to be deleted or rewritten.
   Otherwise don't stop; follow this doc's defaults and record in PROGRESS.md.
9. **Things not to do**: don't implement later phases' features early; don't loosen invariants to make tests pass; don't put an LLM into any deterministic component (Executor, Projection, the Dispatcher safety envelope, the coordinator planner, the Trigger Engine).

---

## 1. Background: why refactor, and into what

### 1.1 The current architecture

Auto mode (`host/auto.js`) polls every 2 seconds, and when conditions are met runs a cycle (`host/orchestrator.js` `runCycle`):

```
advisor review panel (multiple lenses, Promise.all) ──► scheduler LLM ──► runtime.start one by one
```

- The advisor outputs proposals, and the Host creates child nodes after validation; the scheduler picks which planned nodes to start; starts are serial.
- GPUs come from local resource pools (`config.resourcePools` + `maxRunningNodes`) or from the cluster coordinator (`host/cluster.js`, lease-based). Queued nodes are polled by `runtime.pumpLeases` every 2 seconds.
- State writes are scattered across six files, `runtime`, `orchestrator`, `auto`, `gc`, `lab-service`, `reconcile`, some inside `withProjectLock` and some outside.

### 1.2 The target the design discussion converged on

"Multiple experts + deterministic dispatch + shared DAG":

- **Experts** (a generalization of the old advisor) are statelessly activated LLM actors. They read the shared DAG and can only **submit intents**, never change state directly.
- The **deterministic kernel** is the only writer: it validates intents, resolves conflicts, commits changes, and publishes events.
- The **Dispatcher** is a pluggable interface. The default implementation is a deterministic strategy; later it could be an LLM agent, or even an agent that argues over GPUs with other agents across machines. But GPUs can only be issued by the coordinator, and every strategy's decisions must pass the kernel's safety envelope.
- The **coordinator** evolves into a central resource manager: it handles multi-machine tasks (start only when all machines are free at once), uses reservation plus backfill to prevent big tasks from starving; agents may argue over priority before issuance.
- **Full traceability**: every event in the system is kept; the input and output of every expert activation are recorded in the DeepSeek harness (DSH) session system, with no separate storage.

### 1.3 Scale targets

Design for the target form, not trade-offs based on the current project (about 80 nodes):

| Dimension | Target |
|---|---|
| Nodes per project | 5,000 (hot nodes) + unlimited archive |
| Concurrent experts | 30–50 |
| Number of projects | Multiple projects sharing one cluster |
| GPU | Multi-machine, multi-tenant; a single task spans up to 8 machines |
| Single commit latency | p99 < 20 ms (5,000 nodes) |
| Capacity freed to next node started | < 1 s (event-driven, local); < 3 s (cluster, push) |
| Event retention | Forever |

---

## 2. What the companion patch already contains

The patch `metainfer-lab-async-foundation.patch` is based on `867d277` and applied at the repo root:

```bash
git checkout -b refactor/async-foundation 867d277
git apply --index metainfer-lab-async-foundation.patch
cd dsh-metainfer-research-lab && npm ci && npm test
```

### 2.1 Contents

| File | WP | Contents | Status |
|---|---|---|---|
| `host/cluster.js` | P0.1 | Fixes the local-queue branch of `acquire` referencing the undefined variable `entry` (causing HTTP 500 → Lab `failStart(cluster_unavailable)`) | Done, with a regression test |
| `host/store.js` | P1.2 (partial) | Removes the `EVENT_RETENTION` deletion logic so events are kept forever; adds `deleteEventRecord` used only for crash recovery (refuses to delete confirmed events) | Done |
| `host/kernel/priority.js` | P3.4 / P5.3 | Priority classes `p0..p3, deferred`, tuple comparison, per-source fair ordering (CFS) | Done |
| `host/kernel/mutations.js` | P1.1 | Mutation reducers, state transition table, protected fields, redo effects | Done |
| `host/kernel/executor.js` | P1.3 | Single writer `commit/commitLocked`, basis staleness check, idempotency, write the event before the record, `recover()` | Done |
| `host/kernel/projection.js` | P1.4 | In-memory indexes (byId / byStatus / children), the single definition of `runnable`, consistency checks | Done |
| `host/kernel/bus.js` | P1.5 | In-process event bus (an independent ordered queue per subscriber), `waitForEvents` long polling | Done |
| `host/kernel/trace.js` | P1.6 (partial) | Session label conventions, `inputDigest`, `TraceRef`, ambient cause (AsyncLocalStorage), cause-chain walk-back | Done; the activation table is in the second half of P1.6 |
| `host/dispatch/types.js` | P3.1 | `ResourceBroker` / `DispatchStrategy` / `DispatchDecision` contracts and validation | Done |
| `host/dispatch/envelope.js` | P3.1 | Safety envelope `submit()`: validation, double-spend prevention, Policy, commit point, start, failure rollback and backoff | Done |
| `host/dispatch/brokers.js` | P3.2 / P3.3 | `LocalPoolBroker`; `ClusterBroker` (wraps the existing coordinator facade) | Done; `/v1/verify` and push in P3.7 |
| `host/dispatch/deterministic-strategy.js` | P3.4 | Default deterministic strategy: event wake-up, single flight, fair ordering, lease requests one at a time | Done |
| `host/dispatch/dispatcher.js` | P3.5 | One active strategy per project + shadow strategy + timeout fallback | Done |
| `host/coordinator/gang-planner.js` | P3.5.2–P3.5.4 | Multi-machine timeline planning: multiple shapes, constraints, best-fit, EASY / conservative backfill, plan validation | Done (pure functions, not wired into the coordinator) |
| `scripts/kernel-selftest.mjs` etc. | — | Kernel 15, planner 14, dispatch 7 tests; `scripts/sim/gang-starvation.mjs` simulation | All passing |
| `package.json` | — | `files` adds the new directories (otherwise packaging would miss them); `npm test`, `npm run sim:gang` | Done |

### 2.2 Not yet done (the rest of this plan)

None of the new modules in the patch **are wired into the run path yet**, so existing behaviour is unchanged (only P0.1 and events no longer being deleted change behaviour). Wiring is the job of the WPs from P1.7 on.

### 2.3 Patch test results (on Node 22)

```
15/15 kernel checks passed
14/14 gang planner checks passed
7/7 dispatch checks passed
cluster-fleet-selftest: 7 PASS (incl. the new regression item: it returned 500 before the fix)
placement-selftest: all PASS
```

`scripts/selftest.mjs` needs `../metainfer-demo-repo`, and has 14 failures in environments without that demo repo; the failures are identical before and after the patch and unrelated to it.

Simulation results (`npm run sim:gang`, 2 machines with 8 GPUs each, single-GPU tasks arriving continuously, one 2×8 task arriving at minute 30):

```
greedy       gang never started; utilization 75.5%
easy         gang started at +66.6 min (bound +68.1); utilization 79.3%
conservative gang started at +66.6 min (bound +68.1); utilization 79.3%
```

This confirms that the current coordinator's greedy allocation means multi-machine tasks **never** get scheduled, even with cluster utilization at only 75%.

---

## 3. Baseline code facts and known defects

### 3.1 File map (`host/`, about 12,000 lines in total)

| File | Lines | Responsibility | Where it goes after the refactor |
|---|---|---|---|
| `lab-service.js` | 3,967 | Service facade: project CRUD, getState, agentTool, Copilot, dashboard | Thinner: Command → Policy → Executor |
| `runtime.js` | 2,138 | Node lifecycle: start/finish/fail/cancel/retry/merge, lease renewal, lease pump, watchdog | Keeps execution duties; writes go through the Executor; dispatch moves out |
| `cluster.js` | 1,854 | Coordinator server + client facade + placement | Planning logic moves to `host/coordinator/`, the facade stays |
| `orchestrator.js` | 1,434 | Cycle, advisor, scheduler, proposal validation, creating children | advisor → expert runtime compatibility layer; scheduler → `LegacyLlmStrategy` |
| `git-engine.js` | 387 | worktree, commits, tags | Unchanged |
| `models.js` | 353 | Model routing | Unchanged |
| `http.js` / `mcp.js` | 343 / 338 | HTTP routes / MCP | Changed to build Commands |
| `remote-run.js` | 336 | Multi-machine remote execution (SSH / containers) | Adds pre-preparation (P3.5.5) |
| `auto.js` | 326 | Auto-mode polling and circuit breakers | Degrades to trigger rules + circuit breakers |
| `snapshot.js` | 203 | Advisor snapshot | Replaced by the navigation API, kept for the compatibility layer |
| `placement.js` | 318 | Natural-language placement policy | Unchanged |
| `store.js` | 246 | storageDomain facade | New tables, write protection |
| `gc.js` | 172 | Post-termination GC role | Becomes the postmortem expert |
| `agent-tool.js` | 134 | Global `metainfer_lab` tool, 49 actions | Authorized per actor |
| `reconcile.js` | 84 | Fixes running nodes at startup | Goes through the Executor, adds claim cleanup |
| `transcript.js` / `execution-log.js` | 80 / 66 | Session reads / Codex execution log | Unified by `TraceRef` |
| `client.js` | 15,362 | Front end (unminified source) | Incremental subscriptions, new views |

### 3.2 Known defects (K numbers are referenced later)

| # | Location | Problem | Handling |
|---|---|---|---|
| K1 | Last line of `cluster.js` `acquire` | The local-queue branch references the undefined `entry`, throwing ReferenceError → 500 | **Fixed by the patch** (P0.1) |
| K2 | `store.js` `appendEvent` | Deletes the oldest events beyond 5,000, violating "keep all events" | **Fixed by the patch** (P1.2) |
| K3 | `orchestrator.js:313` `persistEvent`, `auto.js:82` `saveEvent`, `gc.js` | Writes outside the lock, which may interleave with writes inside the lock | P1.7 |
| K4 | `store.js` `listNodes` | Scans every project's node table each time; 29 call sites, hot paths call it every 1–2 seconds | P1.8 |
| K5 | `lab-service.js:572` `getState` | Returns all nodes; already has `sinceRevision` but only uses it for the "unchanged" short-circuit | P1.9 |
| K6 | `agent-tool.js:62` | Registered globally on the root ctx, so every preset (incl. roles) can use all 49 actions | P2.2 |
| K7 | Rule 2 of the `orchestrator.js` advisor prompt "prefer 1"; `mergeAdvisorOutputs` truncates the whole review panel to `maxProposalsPerPass`; `auto` doesn't plan when there are no new leaves | The DAG width is squeezed, and nothing is planned even when GPUs are idle | P4.6 |
| K8 | `runtime.js:1826` `onSessionEvent` | Only handles `turn/end`, doesn't update `lastActivityAt`, so stalls can't be detected | P4.5 |
| K9 | `orchestrator.js:358` `runRole` | The run record copies `inputSnapshot` (up to about 205 KB) but lacks the rendered prompt; canary splitting means the same snapshot doesn't necessarily map to the same prompt | P4.2 |
| K10 | `execution-log.js` | Codex execution trajectories live outside DSH sessions | P4.9 |
| K11 | `cluster.js` `dispatchQueue` | Greedy: when the head-of-queue multi-machine task doesn't fit it's skipped, later small tasks take the free GPUs, and multi-machine tasks starve; no time dimension | P3.5 |
| K12 | `runtime.js` renewal `ttlMs = timebox + 120s` | Each heartbeat pushes `expiresAt` later, so the coordinator doesn't know the task's hard end time | P3.7 |
| K13 | `runtime.js:1887` `pumpLeases` | Grants are discovered by 2-second polling, so multi-machine leases sit idle longer | P3.7 |
| K14 | `cluster.js:510` `persist` | Writes the whole coordinator state as one JSON every time | P3.5.1 |
| K15 | GC preset in `presets.patch.yml` | Mentions the nonexistent tool `lab_cleanup` | P4.7 |
| K16 | `snapshot.js` `reportSummary` | Dead code | Deleted in P4.6 |
| K17 | `orchestrator.js:613` `createChild` | When sealing the parent writes `createdBy: 'advisor'`, recording no lens / expert | P4.6 |
| K18 | `orchestrator.js:794` `applySchedulerOutput` | Serial `runtime.start` of at most 20 | P3.6 |

---

## 4. Global constraints (inviolable)

| # | Constraint | How to check |
|---|---|---|
| G1 | **Single writer**: all Lab state (projects, nodes, intents, experts, notebooks…) can only be changed through `executor.commit` | After P1.7, turn on `kernel.strictWrites`, so store write methods throw when called outside the Executor; always on in the simulator and tests |
| G2 | **Events are never deleted**: the event log is the audit record and the redo log; cold data can only be archived, never deleted | Invariant I3; only `recover()` may delete events that were **never confirmed** |
| G3 | **Full input/output is stored only in DSH sessions**: the plugin stores only ids, digests (`inputDigest`) and structured results, never copying prompts or conversations | Code review; the activation table has no large text fields (each row < 4 KB) |
| G4 | **Experts only propose**: the only write tools experts can call are `submit_intent`, `update_notebook`, `claim` | Policy capability table; P2 tests |
| G5 | **The Dispatcher is an interface, the safety envelope is not pluggable**: any strategy can only change state via `submit()`; GPUs only count leases issued by a broker that pass `verify` | P3 tests; invariants I4, I11 |
| G6 | **GPUs are issued only by the coordinator**; before issuance agents may argue about order and timing but cannot specify concrete devices | P7 rule validator |
| G7 | **Multi-machine tasks are all-or-nothing**: never issued partially; "take some first and wait for the rest" is not allowed by default | Invariant I7; planner `validatePlan` |
| G8 | **Deterministic components contain no LLM**: Executor, Projection, Bus, Trigger Engine, safety envelope, coordinator planner | Code review |
| G9 | **Every decision is explainable**: each decision of a deterministic component writes an event with a reason; each LLM decision can be traced back to a DSH session | `trace_explain` coverage tests (P4.10) |
| G10 | **Event names stay backward compatible**: existing event types (`node/started` etc., see §13.1) keep their names and `data` fields unchanged, since the UI and replay depend on them | Legacy parity scenario S14 |
| G11 | **Derived data is not persisted**: Projection, queues and orderings are all derived views, never written back to storage (B3) | Code review |
| G12 | **Timeouts have deterministic fallbacks**: every step that waits on an LLM (experts, agent strategies, argument rounds) has a deadline and deterministic default behaviour | Simulation scenarios S7, S12 |
| G13 | **Reversible**: each phase is switched by a flag, and turning the flag off returns to the old path, until the removal point set in §12 | §12 |

---

## 5. Decision list

"Decided" was confirmed by the owner in discussion; "default" is this plan's recommendation, which the executor follows and the owner may overturn; "to confirm" must be asked before the corresponding WP starts.

| # | Decision | Status | Affected WPs |
|---|---|---|---|
| D1 | Keep all events | Decided | P1.2 |
| D2 | Expert input/output trajectories reuse the DSH session system | Decided | P1.6, P4 |
| D3 | The Dispatcher is a pluggable interface, possibly a cross-machine arguing LLM agent in future | Decided | P3, P7 |
| D4 | GPUs are issued only by the coordinator, and agents may argue before issuance | Decided | P3.7, P7 |
| D5 | Support tasks across multiple machines, runnable only when all machines are free at once, managed centrally | Decided | P3.5 |
| D6 | Expert form: **stateless activation + external notebook + event cursor**, no resident sessions (answers B16 / C3) | Default | P4 |
| D7 | Organization: **scope partitioning + escalation routing**, no fixed three-level hierarchy (answers B11 / B12 / C4) | Default | P5 |
| D8 | Allow storageDomain to upgrade to `DOMAIN_VERSION = 2` (new tables) | Default; the concrete migration depends on spike S4 | P1.10 |
| D9 | The simulator is a mandatory acceptance gate for every phase | Default | All |
| D10 | Argument rounds default to `consensus` mode; `mediated` added later | Default | P7 |
| D11 | Introduce priority credits (project-level credits replenished at a rate) | Default | P7.4 |
| D12 | walltime (= node timebox) is written into the lease as a hard cap `hardEndAt`, which renewal cannot push later | Default | P3.7 |
| D13 | Multi-machine tasks default to "drain to assemble"; "explicitly holding GPUs" must be declared by the task or agreed by protocol | Default | P3.5.7 |
| D14 | Preemption is the last step of P3.5; the first version does reservation + backfill | Default | P3.5.9 |
| D15 | DSH session retention policy: if DSH cleans up old sessions, we need to be able to mark them as kept forever or archive them before cleanup | **To confirm** (spike S3) | P0.6, P4 |
| D16 | `report.summary` is not truncated at the source; add a `headline` (≤ 300 chars) for indexing (against B26) | Default | P6.6 |
| D17 | The peer broker protocol across trust domains takes A2A as a reference; inside the Lab, settlement always uses leases | Default | P7.6 |
| D18 | First version `contest.mode = off`; ship P3.5's deterministic reservation first, then turn on arguing | Default | P7 |

---

## 6. Target architecture and code layout

### 6.1 Architecture diagram

```
┌──────────────────────── Access surface (thinner) ──────────────────────┐
│ HTTP routes · MCP(read / control) · metainfer_lab tool · UI incremental subscriptions │
│   → Command{actor, action, target, payload, idempotencyKey, basis}       │
└────────────────────────────────┬────────────────────────────────────────┘
                                 ▼
┌──────────────────────── Deterministic kernel (no LLM) ──────────────────┐
│ Policy      authorize(actor, action, target); capability table + irreversibility levels │
│ Executor    single writer commit(); basis staleness check; idempotency; event before record; recover │
│ Projection  in-memory indexes byStatus/children/runnable/tags/LSH/claims; rebuildable │
│ EventBus    publish after commit; independent queue per subscriber; long polling │
│ IntentLog   intent pipeline: Policy → staleness → Verifier → conflict matrix → commit │
│ Verifier    claim predicate checks; evidence required by irreversibility level │
│ Trace       activation records; causeId cause chain; trace_explain             │
└──────┬───────────────────┬──────────────────────────┬───────────────────┘
       ▼                   ▼                          ▼
  Dispatcher          Trigger Engine              Expert Runtime
  (interface + safety envelope)   sentinel rules → wake tickets   registry/lifecycle/budget
  strategy: deterministic /   low water, stall, coverage,   stateless activation + notebook + cursor
  LegacyLLM / agent    duplicate candidates, prediction error,   scoped tools (dag_* / submit_intent)
  broker: local pool /   escalation codes                    │
  cluster / peer                          ┌──────────────────┼──────────────────┐
       │                               ▼                  ▼                  ▼
       ▼                         Explorer (per partition)    Curator (singleton)   Arbiter (exceptions)
  Coordinator (central resource manager)   Lead (optional, per partition group) Postmortem (formerly GC)
  admission → ordering (arguable) → planning (timeline: reservation + backfill) → atomic issuance → push
       │
       ▼
  Runtime (worker / anchor / git / remote-run): execution unchanged, writes go through the Executor
```

### 6.2 What disappears from the picture

- **The scheduler LLM**: ordering and slot-taking belong to the Dispatcher; trade-offs belong to expert intents (`set_priority`, `defer`); cross-partition resource allocation belongs to Policy quotas plus an optional lead expert. The old behaviour is kept as `LegacyLlmStrategy` (compatibility switch).
- **The cycle as the main driver**: kept as one `interval` trigger rule, for compatibility with old projects.
- **Polling**: auto's 2 seconds and the lease pump's 2 seconds become event-driven; a slow safety timer (15 seconds) is kept as a fallback.

### 6.3 Code layout

```
host/
  kernel/            # deterministic kernel (built by the patch: priority, mutations, executor, projection, bus, trace)
    policy.js        # P2.2
    commands.js      # P2.1
    intents.js       # P5.1
    conflicts.js     # P5.2 conflict matrix
    verifier.js      # P6.1
    triggers.js      # P4.5
    eventlog.js      # P1.2 cold-segment archiving and reading
    write-guard.js   # P1.7 strictWrites
  dispatch/          # built by the patch: types, envelope, brokers, deterministic-strategy, dispatcher
    legacy-llm-strategy.js   # P3.6
    agent-strategy-base.js   # P7.3
    peer-broker.js           # P7.6
  coordinator/       # built by the patch: gang-planner
    state.js         # P3.5.1 state + log-style persistence
    server.js        # P3.5.1 HTTP server split out of cluster.js
    reservations.js  # P3.5.4
    rounds.js        # P7.1
    credits.js       # P7.4
  experts/
    registry.js      # P4.1
    runner.js        # P4.2
    nav-tools.js     # P4.3
    notebook.js      # P4.4
    partitioner.js   # P5.5
    curator.js       # P5.6 (descriptor + candidate generation)
    similarity.js    # P5.4 MinHash/LSH
    builtin.js       # built-in expert descriptors
scripts/
  lib/memory-domain.mjs      # built by the patch
  lib/fake-dsh.mjs           # P0.2 fake agents/subagents/sessionQuery/sessions
  sim/                       # P0.3 simulator; the patch built gang-starvation.mjs
docs/
  07-async-refactor-plan.md  # this doc
  refactor/PROGRESS.md       # progress
  refactor/spikes.md         # spike conclusions
  refactor/baseline.json     # baseline metrics
```

---

## 7. Core contracts

Contracts come before implementation. Contracts already implemented in the patch follow the code; the full picture is listed here.

### 7.1 Actor and Command

```ts
type ActorKind = 'human' | 'expert' | 'dispatcher' | 'mcp' | 'system' | 'legacy';
type Actor = { kind: ActorKind; id: string };     // e.g. {kind:'expert', id:'exp-explorer-3'}

type Command = {
  actor: Actor;
  action: string;            // 'node.create' | 'node.approve' | 'node.cancel' | 'project.edit' | ...
  target: { projectId: string; nodeId?: string };
  payload: object;
  idempotencyKey?: string;   // required on MCP / HTTP write requests
  basis?: number;            // the revision the caller saw
};
```

`legacy` is the actor of old code paths during migration (`{kind:'legacy', id:'runtime'}` etc.), cleared to zero by the end of P4.

### 7.2 Mutation catalog

Implemented (`host/kernel/mutations.js`):

| op | Description | Default event |
|---|---|---|
| `node.create` | New node; the parent must exist; priority normalized | `node/created` |
| `node.update` | Change unprotected fields (`id/status/rev/priority/claim` are protected) | `node/edited` |
| `node.transition` | State transition, validated against the transition table; optional `from` precondition; consumes the claim when leaving planned | `node/started` / `node/completed` / `node/failed` / `node/cancelled` / `node/planned` |
| `node.setPriority` | Change priority; records by/at | `node/priority_changed` |
| `node.claim` | Dispatch commit point: planned, not claimed, not deferred | `dispatch/claimed` |
| `node.releaseClaim` | Release a claim (start failure, reclaim) | `dispatch/claim_released` |
| `node.delete` | Only proposed can be deleted; `system` actor excepted | `node/deleted` |
| `project.update` | Change unprotected project fields | `project/edited` |
| `event.record` | Only records a decision without changing state (`dispatch/decided`, `trigger/fired`, etc.) | Specified by the caller |

Each mutation can override the default event with `eventType` and `eventData`, which migration of old code uses to keep old event names (G10).

To be added (with the WPs):

| op | WP |
|---|---|
| `run.create` / `run.update` (role run records, during migration) | P1.7 |
| `activation.open` / `activation.close` | P1.6 |
| `intent.submit` / `intent.resolve` | P5.1 |
| `claim.acquire` / `claim.release` (review leases) | P5.1 |
| `expert.upsert` / `expert.setState` | P4.1 |
| `notebook.patch` | P4.4 |
| `ledger.upsert` | P6.2 |
| `dispute.open` / `dispute.resolve` | P6.4 |
| `node.archive` / `node.restore` | P5.3 |
| `wake.enqueue` / `wake.consume` | P4.5 |

State transition table (`DEFAULT_TRANSITIONS`, summarized from the baseline code; checked and tightened item by item during the P1.7 migration):

```
proposed  → planned, cancelled
planned   → running, failed, cancelled
running   → completed, failed, cancelled
completed → running (follow-up on a leaf), planned (prepareNewAttempt)
failed    → planned, running
cancelled → planned
```

### 7.3 Event envelope

```jsonc
{
  "seq": 4412, "projectId": "prj-a", "at": 1762690000000, "type": "node/started",
  "nodeId": "n-0412",
  "actor": { "kind": "dispatcher", "id": "deterministic" },
  "causeId": "evt:prj-a:4409",        // or act:<activationId> / intent:<id> / round:<id>
  "activationId": null,
  "basis": 4405,                      // the caller's basis (nullable)
  "revision": 1290,                   // the revision of this commit
  "commit": { "id": "cmt-…", "index": 0, "size": 2 },
  "data": { … },                      // business fields compatible with old events
  "effects": [ … ],                   // for redo; node.put / node.merge / node.delete / project.merge
  "evidence": [ … ]                   // only on the first event of the commit
}
```

`revision` is a project-level counter (incremented by 1 per commit, reusing the existing `project.revision` the UI already depends on); `seq` is the event sequence number. One commit can produce several events.

### 7.4 Executor

```ts
executor.commit(projectId, {
  actor, mutations, basis?, allowStale?, idempotencyKey?, causeId?, activationId?, evidence?
}) → Promise<
  | { ok: true; commitId; revision; events; nodeIds; replayed? }
  | { ok: false; code; message; stale?; conflicts?; revision? }
>
executor.commitLocked(...)   // the caller already holds withProjectLock (during migration)
executor.recover(projectId)  // at startup, called before any write
```

Rejection codes: `invalid_commit`, `invalid_mutation`, `not_found`, `conflict`, `stale`, `illegal_transition`, `protected_field`, `precondition_failed`, `not_runnable`, `already_claimed`, `forbidden`, `unknown_op`.

Persistence order: events → records → project (persisting `counters.eventSeq` confirms the commit). `recover()` redoes commits whose events were fully written and discards events of incomplete commits.

Staleness granularity is the **target node**: it's stale only when the node's `rev` > `basis`; changes to other nodes don't matter.

### 7.5 Projection

```ts
projection.load(projectId)                 // scan each project once at startup
projection.applyCommit(projectId, events)  // called by the Executor
projection.getNode / listNodes / listByStatus / countByStatus / children / isLeaf
projection.runnable(projectId, now)        // the single definition: planned && !claim && class≠deferred && !dispatchHold
projection.revision(projectId)
projection.checkConsistency(projectId)     // simulator / debug switch
```

P5 adds: `byTag(hypothesis)`, `similarCandidates(nodeId)` (LSH), `claimsOn(nodeId)`, `pendingIntentsOn(nodeId)`, `scopeOf(nodeId)`, hot/archive tiers.

### 7.6 Trace

- **Session label**: `mirl/<projectId>/<actorKind>/<actorId>/<activationId>`; identity sessions omit the last segment.
- **Session tree**:

  ```
  project controller (lab-controller, empty shell)
   ├─ expert:<expertId>            identity session (empty shell), with subagent/catalog under it
   │    ├─ act-0001                one activation = one child session
   │    └─ act-0002
   ├─ dispatcher:<strategyId>      identity session of an agent-type dispatch strategy
   │    └─ act-…                   each decision or argument = one child session
   └─ node anchor → worker attempts (unchanged)
  ```

- **Activation records** (table `activations`, P1.6):

  ```jsonc
  { "id": "act-…", "projectId", "actor": {"kind":"expert","id":"exp-explorer-3"},
    "wakeTicketId", "causeId", "basisRevision", "cursorFrom", "cursorTo",
    "sessionId", "parentSessionId", "label", "inputDigest", "model", "preset",
    "budget": {"tokens", "queries", "wallClockMs"}, "usage": {"inputTokens", "outputTokens", "costUsd"},
    "toolCalls": 7, "intentIds": ["int-…"], "status": "running|finished|failed|aborted",
    "error": null, "startedAt", "finishedAt" }
  ```

- **TraceRef**: `{kind:'dsh-session', sessionId, toolCallId?} | {kind:'execution-log', path}`.
- **Cause chain**: `trigger event → wake ticket → activation(sessionId) → intent(toolCallId) → commit event → dispatch decision → node/started → worker session`. `trace_explain(nodeId | intentId | eventSeq)` walks back along `causeId`, looking up the corresponding table at `act:` / `intent:` / `round:`.

### 7.7 Intents (P5)

```jsonc
Intent {
  "id": "int-…", "projectId",
  "kind": "create|defer|restore|resurrect|set_priority|cancel|mark_redundant|ledger|escalate|dispute|claim",
  "actor": {"kind":"expert","id":"exp-curator"}, "activationId", "sessionId", "toolCallId",
  "target": {"nodeId": "n-0079"}, "payload": {…}, "basis": 4412,
  "evidence": [ {"nodeId", "field", "quote?"} ],
  "claims": [ {"predicate": "metric(n-0031,'tflops') >= 410", "verified": true|false|"infer"} ],
  "ttlMs": 300000,
  "status": "pending|applied|rejected|withdrawn|expired|vetoed",
  "appliedRevision": null, "rejectCode": null, "rejectMessage": null,
  "createdAt", "resolvedAt"
}
```

### 7.8 Expert descriptors, notebooks, wake tickets (P4)

```jsonc
ExpertDescriptor {
  "id": "exp-explorer-3", "type": "explorer|lead|curator|arbiter|postmortem|legacy-lens",
  "persona": "…", "preset": "lab-expert", "model": {"provider", "model", "effort"},
  "scope": {"kind": "partition|global|branches", "assign": "auto|fixed", "branchRoots": []},
  "triggers": ["branch.nodeTerminal", "lowWater", "coverage", "interval:600000"],
  "capabilities": {"propose": ["create", "defer:own", "set_priority:scope", "ledger", "claim", "escalate"]},
  "budget": {"tokensPerHour": 200000, "queriesPerActivation": 6, "wallClockMs": 240000, "maxConcurrent": 1},
  "output": "EXPERT_INTENTS_V1",
  "state": "active|draining|retired", "hiredAt", "retiredAt"
}

Notebook {
  "expertId", "rev", "lastSeenSeq",
  "entries": [ {"id", "kind": "hypothesis|todo|conclusion|watch", "text": "≤500 chars",
                "evidence": [{"nodeId", "field"}], "updatedAt"} ]      // at most 50 entries, 16 KB
}

WakeTicket {
  "id", "expertId", "reasons": [{"rule", "eventSeq"}], "coalescedFrom": 3,
  "createdAt", "dueAt", "status": "queued|running|done|dropped", "activationId"
}
```

### 7.9 Navigation tools (expert-scoped tools, P4.3)

All return values carry `revision`; over budget they carry `_truncated: {shown, total, next}` (B25).

| Tool | Input | Output |
|---|---|---|
| `dag_map` | `{scope?, depth?, statuses?, limit?}` | Branch tree summary: one row per node `{id, status, headline, outcome, priority.class, children, pending[], claims[]}` |
| `dag_walk` | `{nodeId, direction: up|down|siblings, depth}` | Fetches a whole chain at once (Q9) |
| `dag_get` | `{nodeId, fields?}` | Node details: prompt, report, metrics, attempts, git info, resource wait/reservation |
| `dag_diff` | `{sinceSeq}` | Summary of events relevant to this scope after the cursor; when the cursor falls before the snapshot, returns `gap:true` and a snapshot pointer |
| `dag_query` | `{tag?, hypothesis?, status?, metric?, text?, limit}` | Index queries (tag, LSH neighbours, status, metric thresholds) |
| `trace_explain` | `{nodeId|intentId|eventSeq}` | Cause chain |
| `resource_status` | `{nodeId?}` | Resource-side facts: queue position, reservation start time, blocking reason |
| `submit_intent` | Submission fields of `Intent` | `{intentId, status:'pending'}` (processed asynchronously) |
| `update_notebook` | `{ops:[add|update|remove]}` | `{rev}` |
| `claim` | `{nodeId, intent:'review'|'propose', ttlMs}` | `{claimId}` or conflict info |

### 7.10 Dispatcher (implemented by the patch, `host/dispatch/types.js`)

```ts
interface ResourceBroker {
  id: string;                                  // 'local-pool' | 'cluster' | 'peer:<machine>'
  acquire(req: LeaseRequest): Promise<AcquireResult>;
  renew(leaseId): Promise<{status:'renewed', lease} | {status:'lost'}>;
  release(leaseId): Promise<void>;
  verify(lease, {projectId, nodeId}): Promise<boolean>;   // must be called before kernel settlement
  preview?(req): Promise<AcquireResult>;       // trial computation for shadow strategies
  watch?(onChange): Unsubscribe;               // capacity change / grant push
}
type AcquireResult =
  | {status:'granted', lease: LeaseGrant}
  | {status:'reserved', reservationId, startAt}
  | {status:'queued', position?, reason?}
  | {status:'contested', roundId, deadlineAt}
  | {status:'denied', reason};

interface DispatchStrategy {
  id: string; kind: 'deterministic' | 'agent' | string;
  start(ctx: DispatchContext): Promise<void>;
  stop(opts: {drain: boolean}): Promise<void>;
  poke?(): Promise<void>;
}

type DispatchDecision =
  | {kind:'start',   nodeId, lease, basis, reason, idempotencyKey?}
  | {kind:'release', leaseId, broker, reason}
  | {kind:'defer',   nodeId, untilMs, basis, reason}
  | {kind:'preempt', victimNodeId, forNodeId, basis, reason};
```

The safety envelope `submit()` checks `start` in order: format → node runnable and not stale → lease not already used in this process (double-spend prevention) → `broker.verify` (lease real, unexpired, issued to this node) → Policy → commit `node.claim` (commit point) → `launcher.start` → on failure release the lease and claim, with exponential backoff (starting at 30 s, up to 30 min). Any rejection releases the lease and records `dispatch/rejected`.

Dispatcher host: one active strategy per project; optional shadow strategy (only records `dispatch/shadow_decided`, with the broker swapped for read-only `preview`); if the active strategy makes no successful decision for longer than `fallbackAfterMs` while "there are runnable nodes", switch to the fallback strategy and record `dispatch/fallback`.

### 7.11 Multi-machine requests and leases (P3.5 / P3.7)

```jsonc
GangRequest {
  "requestId": "prj-a:n-0412:2", "holderId", "projectId", "nodeId",
  "shapes": [ {"machines": 2, "gpusPerMachine": 4}, {"machines": 1, "gpusPerMachine": 8} ],
  "constraints": { "machineIds": [], "excludeMachineIds": [], "machineLabels": {"rack": ["a","b"]},
                   "gpuModels": ["h100"], "colocate": "rack" },
  "walltimeMs": 3600000,          // = node timebox, hard cap
  "class": "p1", "deadlineAt": null,
  "preemptible": false, "checkpointable": false,
  "holdIdle": { "allowed": false, "maxReservedIdleMs": 0 }
}

Lease {
  "leaseId", "requestId", "holderId", "projectId", "nodeId",
  "machines": [ {"machineId", "deviceIds": [...]} ], "shapeIndex": 0,
  "grantedAt", "hardEndAt",        // new: = grantedAt + walltimeMs, unchanged by renewal
  "expiresAt",                     // liveness TTL, pushed later by renewal
  "priority", "reservationId": null
}

Reservation {
  "reservationId", "requestId", "startAt", "machines": [...], "shapeIndex",
  "createdAt", "slips": 0,          // number of times pushed later (only a machine going offline or an explicit extend pushes it)
  "state": "planned|draining|imminent|issued|cancelled"
}
```

### 7.12 Argument rounds (P7)

```jsonc
Round {
  "roundId", "openedAt", "deadlineAt", "mode": "consensus|mediated",
  "resources": { "machines": [...], "window": {"from", "to"} },
  "requests": [ "requestId", … ],          // affected requests
  "defaultPlan": { … },                    // default result of the deterministic planner (adopted at the deadline)
  "messages": [ … ],                       // append-only
  "agreement": null | { "order": [...], "notBefore": {...}, "maxDurationMs": {...},
                        "holdIdle": {...}, "shapes": {...}, "credits": {...}, "signatures": [...] },
  "outcome": "agreement|default|invalid", "violations": []
}
Message = claim | offer | counter | concede | agree   // fields in P7.3
```

---

## 8. Storage and migration

### 8.1 Tables (`DOMAIN_VERSION = 2`)

| Table | key | Notes |
|---|---|---|
| `projects` | `projectId` | Unchanged; adds switches such as `config.dispatch`, `config.experts`, `config.contest` |
| `nodes` | `${projectId}__${nodeId}` | New fields in 8.2 |
| `runs` | `${projectId}__run-…` | Legacy role runs; read-only after P4 |
| `cycles` | `${projectId}__cyc-…` | Legacy; the compatibility cycle rule still writes |
| `events` | `${projectId}__e${seq:08}` | Kept forever; P1.2 cold-segment archiving |
| `activations` | `${projectId}__${activationId}` | P1.6 |
| `intents` | `${projectId}__${intentId}` | P5.1 |
| `claims` | `${projectId}__${claimId}` | P5.1, with TTL |
| `experts` | `${projectId}__${expertId}` | P4.1 |
| `notebooks` | `${projectId}__${expertId}` | P4.4 |
| `wake_tickets` | `${projectId}__${ticketId}` | P4.5 |
| `ledger` | `${projectId}__${hypothesisId}` | P6.2 |
| `disputes` | `${projectId}__${disputeId}` | P6.4 |
| `snapshots` | `${projectId}__s${revision:010}` | P1.2 projection snapshots (every 1,000 revisions) |
| `idempotency` | `${projectId}__${key}` | P1.3 persisted idempotency (kept 7 days, cleaned by a GC rule; **these are not events**) |

### 8.2 New node fields

| Field | Description | WP |
|---|---|---|
| `rev` | The revision that last modified it (implemented by the patch) | P1.1 |
| `priority` | `{class, score, by, reason, at}` | P3.8 |
| `claim` | Dispatch commit point | P3.1 |
| `dispatchHold`, `dispatchFailures` | Dispatch backoff | P3.1 |
| `tags` | `{hypothesis, lever, variant}` (B18) | P5.4 |
| `expected` | `{metric, direction, magnitude}` | P6.3 |
| `branchId`, `ownerExpertId` | Partitioning | P5.5 |
| `redundantOf`, `archivedAt` | Cleanup | P5.3 |
| `headline` | ≤ 300 chars | P6.6 |
| `needs.shapes`, `placementConstraints` | Multi-machine shapes | P3.5.10 |
| `resourceWait.reservation` | `{reservationId, startAt, reason}` | P3.5.10 |

### 8.3 Migration steps

1. **Backup**: before migrating, export the whole domain to `~/.dsh/metainfer-research-lab/backup/<timestamp>/domain-v1.jsonl.zst` (each line `{table, key, value}`). The export tool is written as `scripts/export-domain.mjs`, also used for rollback.
2. **The upgrade method depends on spike S4**:
   - If storageDomain supports in-place upgrades (allowing new tables when the version changes): change `DOMAIN_SPEC.version` to 2 and add the tables.
   - Otherwise: open a new domain `metainfer_research_lab_v2`; at startup detect that v1 exists and v2 is empty, copy table by table and record by record (nodes get default fields: `priority = {class: 'p2'}`, human-created nodes `p0`; `rev = project.revision`), and after copying write `migratedTo: 'v2'` on the v1 project record, with v1 read-only from then on.
3. **Events are not rewritten**: old events have no `actor`/`commit` fields, and readers must tolerate that; `walkCauses` stops at events without a `causeId`.

### 8.4 Event cold-segment archiving (second half of P1.2)

- When a project's events exceed `kernel.hotEvents` (default 50,000), write the earliest whole segment (10,000 events) to `~/.dsh/metainfer-research-lab/eventlog/<projectId>/seg-<from>-<to>.jsonl.zst` along with a sha256 checksum file, and move it out of the table after the checksum succeeds.
- `listEvents(projectId, after, limit)` reads transparently from cold segments and the table.
- Archiving is the only path allowed to move confirmed events out of the table, and the content must first land completely in the cold segment file.

---

## 9. Switches (feature flags)

| Switch | Location | Values | Default (after the phase completes) | Introduced |
|---|---|---|---|---|
| `kernel.strictWrites` | Host config | `off|warn|throw` | `warn` (production), `throw` (tests/simulation) | P1.7 |
| `kernel.consistencyCheckEvery` | Host config | integer (0 off) | 0 (production), 1 (simulation) | P1.4 |
| `ui.incremental` | Host config | bool | true | P1.9 |
| `dispatch.strategy` | `project.config` | `deterministic` | `deterministic` (the only strategy; legacy-llm/shadow deleted) | P3.5 |
| `dispatch.shadow` | `project.config` | strategy id or null | null | P3.5 |
| `dispatch.fallback` / `fallbackAfterMs` | `project.config` | strategy id / milliseconds | `deterministic` / 120000 | P3.5 |
| `cluster.planner.mode` | `cluster.json` | `greedy|easy|conservative` | `easy` | P3.5.4 |
| `cluster.planner.reserveDepth` | `cluster.json` | integer | 1 | P3.5.4 |
| `cluster.holdIdle.enabled` | `cluster.json` | bool | false | P3.5.7 |
| `cluster.preemption.enabled` | `cluster.json` | bool | false | P3.5.9 |
| `experts.mode` | `project.config` | `hierarchy|resident` | `hierarchy` (the only mode; `legacy-cycle` deleted, old projects are moved forward automatically on read) | P4.6 |
| `experts.curator.enabled` | `project.config` | bool | true | P5.6 |
| `experts.arbiter.enabled` | `project.config` | bool | true | P5.7 |
| `contest.mode` | `cluster.json` | `off|shadow|consensus|mediated` | `off` → `shadow` → `consensus` | P7 |

---

## 10. Phases and work packages

Dependencies:

```
P0 ──► P1 ──┬──► P2 ──┐
            ├──► P3 ──┼──► P4 ──► P5 ──► P6
            │    │    │
            │    └──► P3.5 ──► P7
```

- P1 is a hard prerequisite for all later phases.
- P2 and P3 can run in parallel. P3.5 only depends on P3's broker interface and can run in parallel with P2, P4.
- P4 depends on P2 (scoped tools and capabilities) and P3 (experts no longer responsible for starting nodes).
- P7 depends on P3.5 (argument builds on the deterministic planner's projections).

Format of each WP: **Goal / Files / Steps / Invariants / Tests / Acceptance**. Items marked ✅ are done in the patch, and the executor only needs to re-check them.

---

### P0 · Foundation: test tooling, simulator, spikes, hotfixes

#### P0.1 ✅ Fix the coordinator local-queue crash (K1)

- Files: `host/cluster.js`, `scripts/cluster-fleet-selftest.mjs`.
- Done: `queuePosition(entry.requestId)` → `queuePosition(request.requestId)`; new regression test "a local request queues on a full machine and returns its position" (returned 500 before the fix).
- Re-check: `node scripts/cluster-fleet-selftest.mjs` all PASS.

#### P0.2 Fake DSH runtime environment

- Goal: let runtime / orchestrator / the expert runtime run without DSH.
- Files: new `scripts/lib/fake-dsh.mjs`; move `fakeSubprocess` from `scripts/selftest.mjs` in for reuse.
- Steps:
  1. Implement `fakeCtx({clock})`, providing `storageDomain` (using `memory-domain.mjs`), `subprocess`, `agents.create/resume/get`, `subagents.startActivation`, `sessionQuery.readSurface/readSession`, `sessions.get().append`, `tools.register`, `logger`, `on('session/event')`.
  2. Fake session storage: each session stores `{sessionId, parentId, label, preset, messages[], toolCalls[], usage}`, and `readSurface` returns rows shaped like real DSH (see the mapping in `host/transcript.js`).
  3. `startActivation` accepts a "scripted model": find a script by label prefix or preset, and the script returns `structured_output` or a series of tool calls based on the input.
- Tests: run the existing `orchestrator.runCycle` once end to end with the fake ctx (scripted advisor and scheduler outputs).
- Acceptance: `scripts/fake-dsh-selftest.mjs` passes; the event type sequence produced by runCycle matches the real environment (compared against one real cycle recorded in `docs/refactor/baseline.json`).

#### P0.3 Simulator

- Goal: scale and correctness acceptance for every phase.
- Files: `scripts/sim/harness.mjs`, `scripts/sim/fake-worker.mjs`, `scripts/sim/fake-expert.mjs`, `scripts/sim/invariants.mjs`, `scripts/sim/scenarios/*.mjs`, `scripts/sim/run.mjs`.
- Steps:
  1. **Clock injection**: change every `Date.now()` and timer in `runtime.js`, `auto.js`, `cluster.js`, `orchestrator.js` to go through injected `clock` and `timers` (real implementations by default). This is a zero-behaviour-change refactor, in its own commit.
  2. **Virtual clock**: a discrete event scheduler (see how `scripts/sim/gang-starvation.mjs` is written), supporting `advance(ms)` and "run to the next event".
  3. **Fake worker**: after a node starts, it completes in virtual time according to distributions (duration, success rate, metrics), writing the report through the runtime's normal completion path.
  4. **Fake expert**: a scripted strategy (random proposals + configurable duplicate rate + configurable latency), or a low-cost model (optional, off by default).
  5. **Invariant checker**: runs the invariants of §11.3 after every commit; on failure outputs a minimal reproduction (seed + event prefix).
  6. **Report**: JSON, with invariant results and metrics (§13.2).
  7. Scenarios in §11.2; the P0 phase implements S1, S2, S5, S6, S9 (S9 exists already).
- Acceptance: `node scripts/sim/run.mjs --scenario all --seed 1..5` runs through on the baseline code, recording baseline metrics in `docs/refactor/baseline.json`. Invariant failures are allowed on the baseline (that's exactly what's to be fixed), but must be recorded truthfully.

#### P0.4 Spike S1: storageDomain semantics

- Questions: does `table.get` return a reference or a copy? Does `put` persist synchronously, and does it hit disk in call order? How does `put` behave during an `entries()` iteration? Single-record size limit? Are there multi-record transactions?
- Method: load a read-only diagnostic plugin (kept outside the repo) into a dev DSH Host and test item by item; write the conclusions into `docs/refactor/spikes.md`.
- Impact: the Executor already deep-copies the working set and doesn't rely on `get` returning a copy; but if `get` returns a reference, old code that "mutates the object first, fails later" pollutes in-memory state, which needs special care during the P1.7 migration. If `put` doesn't guarantee ordered persistence, the premise of `recover()` fails; see §14.

#### P0.5 Spike S2: can activations mount scoped tools

- Questions: can `ctx.subagents.startActivation` inject tools for a single activation (like the `setup` of `agents.create`)? Can the tool handler get the caller's session id (for Policy to identify the caller)?
- Known precedents: Copilot uses `ctx.agents.create({setup})` + `agentCtx.tools.register(copilotToolDefinition(projectId))` (`lab-service.js:1386`, `:1546`); the controller session uses `agents.create/resume` (`orchestrator.js:329–333`).
- Conclusion branches: can inject → expert activations use `startActivation` directly; cannot → each activation creates a child session with `agents.create({parent?, setup})` and appends `subagent/catalog` on the parent session to keep the session tree (Copilot already does this).

#### P0.6 Spike S3: DSH session retention and writability

- Questions: does DSH clean up `~/.dsh/sessions` by time or capacity? Can some sessions be marked to be kept forever? Can a plugin create sessions and write events (to mirror Codex execution logs into DSH)? Do tool calls returned by `readSurface` carry stable ids?
- Conclusion branches in §14; D15 is confirmed here.

#### P0.7 Spike S4: domain version upgrade

- Question: the behaviour of `storageDomain.open` when opening old data with a new version number (error / migration hook / allows new tables).
- The conclusion decides which path step 2 of §8.3 takes.

#### P0.8 Baseline metrics collection

- Collect on a real project (read-only): advisor / scheduler latency per cycle, start latency, time-weighted average concurrency, GPU idle gap durations, advisor input size, store volume. Write into `docs/refactor/baseline.json`. For comparison only, not for deciding whether to do something (see the scale targets in `docs`).

**P0 acceptance**: P0.2, P0.3 tests pass; the four spike conclusions are written into `spikes.md`; D15 is confirmed; baseline metrics are recorded.

---

### P1 · Deterministic kernel

#### P1.1 ✅ Mutation reducers and state transition table

- Files: `host/kernel/mutations.js`.
- Re-check: check the transition table item by item against every state write in `runtime.js` / `orchestrator.js` / `lab-service.js` / `reconcile.js` (list in §7.2 of this doc); when migrating each writer in P1.7, if a transition missing from the table turns up, **first confirm it's a legitimate business path** before adding it, and record it in PROGRESS.md.

#### P1.2 Event retention and cold-segment archiving

- ✅ Removed the `EVENT_RETENTION` deletion logic; added `deleteEventRecord` for recovery use only.
- To do:
  1. `host/kernel/eventlog.js`: cold-segment archiving (§8.4), `listEvents(projectId, after, limit)` reading across cold segments, `getEvent(projectId, seq)`.
  2. `snapshots` table: write a projection snapshot every 1,000 revisions (a compact form of node id → `{status, rev, priority, claim, parentIds}`), used for `dag_diff` gap handling and fast rebuilds.
  3. Add a `limit` parameter to `store.listEvents` (it currently returns everything at once).
- Tests: `listEvents` results are identical before and after archiving; moving out is refused when the cold segment checksum fails; the projection rebuilt from snapshot + replay matches a full rebuild.

#### P1.3 ✅ Executor

- Files: `host/kernel/executor.js`.
- To add:
  1. A persisted idempotency table (`idempotency`, kept 7 days) replacing the current in-process Map (so MCP retries are recognized even after a process restart).
  2. Performance: single commit p99 < 20 ms at 5,000 nodes (measured by simulator S2).

#### P1.4 ✅ Projection

- Files: `host/kernel/projection.js`.
- To add: `load()` for each project at startup; the `kernel.consistencyCheckEvery` switch.

#### P1.5 ✅ EventBus

- Files: `host/kernel/bus.js`.

#### P1.6 Trace layer

- ✅ `host/kernel/trace.js`: label, digest, TraceRef, ambient cause, cause-chain walk-back.
- To do:
  1. The `activations` table and the `activation.open/close` mutations; events `activation/started`, `activation/finished`, `activation/failed`.
  2. Wire in the existing three kinds of LLM calls first (no behaviour change): `orchestrator.runRole` (advisor / scheduler), `gc.run`, Copilot. Each call opens an activation record, `sessionId` points at the DSH session, `inputDigest` is a digest of the rendered prompt; labels switch to the `sessionLabel(...)` convention (the old label `mirl-<role>…` is kept as `legacyLabel` in the activation record).
  3. The `trace_explain` service method and read-only HTTP / MCP interfaces.
- Tests: after one cycle, `trace_explain(new node)` can walk back to the advisor's activation and DSH session id.

#### P1.7 Migrate all writers (zero behaviour change)

- Goal: G1. This is the largest part of P1.
- Order (simple to complex, one commit per file):
  - **P1.7a** `reconcile.js` (6 writes): startup repair; actor `{kind:'system', id:'reconcile'}`; along the way add "clean up leftover claims" (planned nodes with a claim → `node.releaseClaim` + release the lease).
  - **P1.7b** `auto.js` (2 writes, including the out-of-lock `saveEvent`, K3): auto-mode state writes become `project.update` + `event.record`.
  - **P1.7c** `gc.js` (5 writes, including the out-of-lock `appendEvent`, K3).
  - **P1.7d** `orchestrator.js` (20 writes, including the out-of-lock `persistEvent`, K3): proposals, child creation, sealing, approve / reject, run records, cycle records. `createChild` becomes a single commit with both `node.create` of the child and `node.update` of the parent (atomic).
  - **P1.7e** `runtime.js` (`persistNode` and 3 direct writes): `persistNode` becomes a thin wrapper calling `executor.commitLocked`, then each call site is changed to an explicit mutation one by one.
  - **P1.7f** `lab-service.js` (28 writes): project CRUD, node editing, dashboard, Copilot.
- Rules:
  1. Old event names and `data` fields stay unchanged (overridden with `eventType` / `eventData`).
  2. Delete all manual `project.revision += 1` increments in old code; the Executor advances it uniformly.
  3. When the caller already holds `withProjectLock`, use `commitLocked`; don't nest `commit` (it deadlocks).
  4. After migrating each file, run simulator S14 (legacy parity) to confirm the event type sequence is unchanged.
- Final step **P1.7g**: `host/kernel/write-guard.js`, using AsyncLocalStorage to mark "inside the Executor" and wrapping the store's `saveNode/saveProject/appendEvent/deleteNode/saveRun/saveCycle/deleteProject`; with `kernel.strictWrites=throw`, calls outside the mark throw.
- Acceptance: all tests and simulation scenarios pass under `strictWrites=throw`; `grep -n "store\.\(save\|appendEvent\|delete\)" host/*.js` finds only calls inside `kernel/`.

#### P1.8 Read paths go through the Projection (K4)

- Change the 29 `listNodes` calls one by one into Projection queries (`runnable`, `listByStatus`, `children`, etc.). `store.listNodes` is kept, but only used for `projection.load`.
- Hot paths first: `auto.tickOne`, `runtime.pumpLeases`, `runtime.runningNodes` (`ensureCapacity`), `snapshot.*`, `getState`.
- Acceptance: in simulator S2 (5,000 nodes × 10 projects) tick CPU time drops by more than an order of magnitude; `checkConsistency` is always empty.

#### P1.9 Incremental state interface (K5)

- `getState(projectId, sinceRevision)` becomes: `sinceRevision` equal to the current revision → `{unchanged:true}` (as now); less than the current revision and within the snapshot window → `{revision, changed:[nodes], removed:[id], events:[…]}`; otherwise full.
- Add `GET /projects/:id/events/watch?after=&timeoutMs=` (long polling, based on `bus.waitForEvents`), and an SSE variant.
- `client.js`: polling becomes long polling; maintain a local node Map, merged incrementally.
- Acceptance: for a 2,000-node project, steady-state UI bandwidth < 10 KB/s; node changes visible in the UI within 1 second.

#### P1.10 Domain v2 migration

- Implement per §8.3; `scripts/export-domain.mjs`, `scripts/import-domain.mjs`.
- Acceptance: migrate an exported copy of real v1 data; after migration it starts, `checkConsistency` is empty, and the UI works; after rollback (importing the backup) the v1 code starts normally.

**P1 acceptance**: §11.3 invariants I1–I3, I8, I16 pass in all scenarios; S2 performance meets targets; invariants hold after recovery in S5 (random crash points); S14 legacy parity passes.

---

### P2 · Policy and unified access surface

#### P2.1 Command model

- Files: `host/kernel/commands.js`; changes to `host/http.js`, `host/mcp.js`, `host/agent-tool.js`, `lab-service.agentTool`.
- Steps: define the action catalog (the deduplicated union of the existing 49 agent-tool actions + HTTP routes + MCP tools), each action declaring `{irreversibility: L0..L3, target, payloadSchema(zod), handler}`; all three access surfaces become "build a Command → `policy.authorize` → handler (which calls the Executor internally)".
- Tests: at least one success path and one failure path per action.

#### P2.2 Policy and capability table (K6, B1)

- Files: `host/kernel/policy.js`.
- Irreversibility levels:

  | Level | Examples | Requirement |
  |---|---|---|
  | L0 | Reads | Any authenticated actor |
  | L1 | Create planned nodes, change priority, defer planned, write notebooks | Allowed by the capability table |
  | L2 | Cancel planned, revive, change priority across partitions, approve proposals | Allowed by the capability table + at least 1 verified piece of evidence (experts) |
  | L3 | Cancel running, delete, GC worktrees, merge, preempt | Human, or arbiter + at least 2 verified pieces of evidence + veto window |

- Capability table (deny by default):

  | actor | Allowed |
  |---|---|
  | `human` (UI) | Everything |
  | `human` (L1 main session / Copilot) | All of L0–L2; L3 needs UI confirmation |
  | `mcp:read` | L0 |
  | `mcp:control` | Action allow-list bound to the token |
  | `expert:explorer` | L0; intents: `create`, `defer:own`, `set_priority:scope`, `ledger`, `claim`, `escalate`, `dispute` |
  | `expert:curator` | L0; intents: `defer`, `mark_redundant`, `ledger` |
  | `expert:arbiter` | L0; intents: all; for L3 only "confirm / veto" |
  | `expert:postmortem` | L0; intents: `ledger`, `create` (retry suggestions), GC suggestions |
  | `dispatcher:*` | Only via the safety envelope: `dispatch.start`, `dispatch.defer`, `dispatch.release`; `dispatch.preempt` requires `cluster.preemption.enabled` |
  | `system` | Everything (kernel-internal only) |

- The global `metainfer_lab` tool: kept for human sessions; agents the Lab creates itself (workers, experts, strategies) instead register scoped tools in `setup` (depends on spike S2), and Policy rejects out-of-scope calls by the calling session's preset, returning `forbidden_action`.
- Tests: calling `cancel_node` with the lab-worker preset → `forbidden_action`; an expert calling `node.cancel` → `forbidden_action`.

#### P2.3 MCP split and write capability

- Two endpoints, read and control; control must carry a token, and write requests must carry an `idempotencyKey`; add `watch_events` (long polling), `get_overview` (project summary: status counts, running, queued and reserved, recent events), `trace_explain`.
- Tests: a repeated `idempotencyKey` returns the first result without writing again.

#### P2.4 Full actor coverage

- Every event has an `actor`; legacy paths use the `legacy` actor, and by the end of P4 the `legacy` count is 0 (counted by the simulator).

**P2 acceptance**: all out-of-scope tests return `forbidden_action`; MCP writes are idempotent; all events carry an actor.

---

### P3 · Dispatcher

#### P3.1 ✅ Contracts and safety envelope

- Files: `host/dispatch/types.js`, `host/dispatch/envelope.js`.

#### P3.2 ✅ LocalPoolBroker

- Files: `host/dispatch/brokers.js`.
- To add: at startup, call `adopt()` with the `lease` of running nodes in the Projection (broker `local-pool`) to rebuild the in-memory ledger.

#### P3.3 ✅ ClusterBroker (adapter)

- To add (with P3.7): switch to server-side verification once the coordinator provides `/v1/verify`; implement `watch` once push is provided.

#### P3.4 ✅ DeterministicStrategy

- To add: wire `usageBySource` to real statistics (summing GPU-seconds of completed and running nodes by `priority.by`, from events or the coordinator's `accountUsage`).

#### P3.5 ✅ Dispatcher host (active / shadow / fallback)

#### P3.6 Wiring into the run path (cutover)

- Goal: the Dispatcher becomes the only start path.
- Steps:
  1. `runtime.start(projectId, nodeId, {dispatchLease, decisionId})`: with `dispatchLease`, skip the project GPU quota check, `ensureCapacity` and `cluster.acquire`, and write the lease straight into `node.lease` (fields keep the existing shape: `leaseId/machineId/deviceIds/pool/expiresAt/renewedAt`, adding `broker/hardEndAt/machines`). Without it keep the old behaviour (used when the compatibility switch is off).
  2. In `index.js`, create a Dispatcher per project (added/removed on project create/delete), with `launcher = { start: (p, n, {lease, decisionId}) => runtime.start(p, n, {dispatchLease: lease, decisionId}) }`.
  3. `LegacyLlmStrategy` (`host/dispatch/legacy-llm-strategy.js`): woken by `dispatch/*`, `node/*` events (5 s debounce), calls the existing scheduler role (via P1.6's activation record), and turns the output starts into "acquire → submit" one by one. This is the equivalent of the old `dispatch.mode: llm`, and the first agent-type strategy.
  4. `orchestrator.applySchedulerOutput` no longer calls `runtime.start` directly; `auto.tickOne` no longer runs the scheduler pass when `dispatch.strategy ≠ legacy-llm` (K18).
  5. Delete the "request" branch of `runtime.pumpLeases`, keeping only the "granted but not started" recovery branch, and move it into the Dispatcher's start reconciliation (together with P1.7a's claim cleanup).
  6. Human-created nodes default to `priority.class = 'p0'` (B5): set when `lab-service` creates nodes; p0 nodes go through no LLM.
- Invariants: I4, I5, I11, I12, I15.
- Tests: simulator S1, S6, S7, S8; p0 nodes from submission to start < 1 s (local pool, with free capacity).

#### P3.7 coordinator: hard end time, push, verification (K12, K13)

- Files: `host/cluster.js` (server part), `host/dispatch/brokers.js`.
- Steps:
  1. `/v1/acquire` accepts `walltimeMs` and `shapes`; on issuance write `hardEndAt = grantedAt + walltimeMs`; `/v1/renew` only pushes `expiresAt` later, never beyond `hardEndAt + grace` (grace defaults to 120 s).
  2. `/v1/extend {leaseId, extraMs, reason}`: explicit extension, re-planned (after P3.5, check for conflicts with reservations), returning `extended | denied`.
  3. `/v1/verify {leaseId, holderId, projectId, nodeId}` → `{valid}`.
  4. `/v1/watch?holderId=&after=`: long-polling push of `granted`, `reserved`, `reservation_moved`, `imminent`, `revoked`, `preempt_requested`; events are stored in the coordinator's append log (P3.5.1).
  5. `ClusterBroker.watch` consumes the push; on `granted` it wakes the strategy immediately (no more waiting for the 2-second poll).
  6. Compatibility: when an old Lab version doesn't pass `walltimeMs`, `hardEndAt = null`, and the planner treats it as "end time unknown" (can't reserve based on it; see planner tests).
- Tests: renewal cannot go beyond `hardEndAt + grace`; `verify` rejects other holders' leases; grant to start < 3 s (simulated).

#### P3.8 Landing the node priority field

- Fill defaults during migration (§8.3); the UI shows the class; humans can change the class in the UI (L1).

**P3 acceptance**: S1, S6, S7, S8 pass; I4, I5, I11, I12, I15 hold; with `dispatch.strategy=legacy-llm` behaviour matches the old version (S14).

---

### P3.5 · Central resource manager (multi-machine tasks)

Background: the existing `planFleetAllocation` already does all-or-nothing atomic allocation, but it only looks at GPUs "free right now", and `dispatchQueue`'s greedy allocation starves multi-machine tasks (K11, confirmed by simulation). This phase turns the coordinator into a four-stage pipeline:

```
request ─► ① admission ─► ② ordering (arguable from P7) ─► ③ planning (timeline: reservation + backfill) ─► ④ atomic issuance ─► push
triggers: request arrival / release / expiry / machines going online or offline / round end / timer fallback (30 s)
```

#### P3.5.1 coordinator internal refactor and log-style persistence (K14)

- Files: new `host/coordinator/state.js`, `host/coordinator/server.js`; `host/cluster.js` keeps the facade and `createClusterAdmin`, and server logic moves into `coordinator/`.
- Steps:
  1. State changes become an append-only log `<stateFile>.journal.jsonl` (each line `{seq, at, op, data}`), with a snapshot `<stateFile>` written every 1,000 entries or every 10 minutes; at startup, snapshot + log replay.
  2. Placement logic in `cluster.js` (`machineCandidateList`, `allocateFromCandidates`, `planFleetAllocation`) becomes calls into `coordinator/gang-planner.js`, **keeping only one placement path** (CLAUDE.md's single-path principle). The preference ordering of `planFleetAllocation` (`prefer`, `preferColocate`) moves into the planner (the planner currently only implements hard constraints and best-fit; add preferences in this step, with tests).
- Tests: existing `cluster-fleet-selftest` and `placement-selftest` all keep passing; state is consistent after crash replay.

#### P3.5.2 ✅ Multi-shape and constrained placement

- Files: `host/coordinator/gang-planner.js` (`requestShapes`, `placeShape`).
- Implemented: multiple shapes tried in preference order; constraints `machineIds / excludeMachineIds / machineLabels / gpuModels / colocate`; best-fit (prefer the machine with the fewest free GPUs that still fit, leaving whole machines for multi-machine tasks).
- To add: `excludeMachineLabels`, `excludeGpuModels`, `prefer`, `preferColocate` (aligned with the fields of the existing `sanitizeConstraints` in `cluster.js`).

#### P3.5.3 ✅ Timeline

- Implemented: running leases occupy devices until `hardEndAt`; leases without `hardEndAt` count as occupying forever (no guessing); offline machines are excluded entirely.

#### P3.5.4 ✅ (planner) / to wire in: EASY reservation and backfill

- Implemented (pure function `planSchedule`): `mode = greedy | easy | conservative`; `reserveDepth`; backfill only allows requests that "are guaranteed to finish before the reservation starts" or "never touch reserved devices"; `validatePlan` checks no overlaps, no partial issuance, no offline machines.
- To do (wiring into the coordinator):
  1. `dispatchQueue()` calls `planSchedule` instead (mode from `cluster.planner.mode`); `grants` are issued immediately, and `reservations` are written to `state.reservations`.
  2. `/v1/acquire` returns `{status:'reserved', reservationId, startAt}` for requests with a reservation; `/v1/reservations` is a read-only list.
  3. Re-planning triggers: acquire, release, reapExpired, register / machines going online or offline, extend, every 30 s.
  4. Reservation stability: a request's new reservation start time **must not be later** than the previous one, unless caused by a machine going offline or a lease `extend`; violations record `reservation_slipped` and increment `slips` (invariant I13).
  5. Before each issuance run `validatePlan` in debug mode; on failure refuse issuance and alert (invariants I6, I7).
- Tests: simulator S9 (exists), S10, S11; `npm run sim:gang` meets the starvation bound in both EASY and conservative modes over 5 seeds.

#### P3.5.5 Draining and pre-staging

- Reserved machines only accept tasks that can finish in time before `startAt` (guaranteed by the planner).
- At `startAt - prestageLeadMs` (default 5 minutes), the coordinator pushes `imminent` to the holder; on receipt the Lab calls `runtime.prepareLaunch` (new: splits out worktree, anchor session and `prepareRemoteRun` packaging, without using GPUs), shortening idle time after issuance.
- Tests: time from issuance to the worker actually starting < 60 s for multi-machine tasks (simulated, fake remote-run).

#### P3.5.6 Conservative backfill and reservation aging

- `reserveDepth > 1` or `conservative`; raise the ordering of requests waiting longer than `agingAfterMs` (preventing low priority from never getting a reservation).
- Metric: distribution of "actual start − first reservation time" per request.

#### P3.5.7 Explicit GPU holding (optional, off by default)

- When a request declares `holdIdle.allowed=true`, the coordinator may lock GPUs that have already freed up while waiting for the rest; while held, "reserved idle GPU-seconds" are counted against the request's project; beyond `maxReservedIdleMs` everything is released and the request goes back to the queue.
- Deadlock prevention: only one request may be in the holding state at a time (per machine group), and the holding request must be first in order.
- Tests: two holding requests waiting on each other don't deadlock (the second never enters the holding state).

#### P3.5.8 Multi-machine failure handling

- If any machine goes offline during a run: the coordinator revokes the whole lease (pushes `revoked`), the Lab ends the node with `terminate(kind:'resource_lost')`, releases the other machines, and re-plans immediately.
- Tests: simulator S10.

#### P3.5.9 Preemption (`cluster.preemption.enabled`, off by default)

- Only for `preemptible` leases; needs Policy authorization (p0 or via the argument protocol); the preempted side gets a grace period (default 120 s); the Lab implements `launcher.preempt` → `runtime.terminate(kind:'preempted')`; `checkpointable` nodes save a checkpoint and requeue (the node goes back to planned without incrementing `attempt`), otherwise handled as a failure with retry allowed.
- Counted toward credit compensation for the preempted project.

#### P3.5.10 Lab side

- `node.needs` gains `shapes`; a `placementConstraints` field; `walltimeMs = timeboxMs`.
- `resourceWait` shows reservation info (expected start, blocking reason); visible in the UI node inspector and overview.
- The Dispatcher doesn't stop dispatching other nodes just because one node is waiting on a reservation (DeterministicStrategy already works this way).
- Experts see resource-side facts through the `resource_status` tool, and can submit intents like "switch to a single-machine version / split" based on them.

**P3.5 acceptance**: S9, S10, S11 pass; I6, I7, I13, I14 hold; with `cluster.planner.mode=greedy` behaviour matches the old version.

---

### P4 · Expert runtime and navigation API

#### P4.1 Expert registry

- Files: `host/experts/registry.js`, `host/experts/builtin.js`.
- Lifecycle: `hire` (create descriptor + identity session + empty notebook), `drain` (accept no new tickets, finish current activations), `retire`, `handover` (transfer the scope and unfinished tickets to another expert, with a read-only reference copy of the notebook).
- Compatibility: `config.advisor.reviewers[]` is converted automatically into descriptors of type `legacy-lens`.
- Budget ledger: one token bucket per expert (`tokensPerHour`), debited by `usage` at the end of each activation; tickets are deferred when over budget.

#### P4.2 Activation executor

- Files: `host/experts/runner.js`.
- One activation:
  1. Take a ticket from the wake queue (respecting `maxConcurrent` and budget).
  2. `activation.open`: record `basisRevision`, `cursorFrom = notebook.lastSeenSeq`, `cursorTo = current maxEventSeq`.
  3. Assemble input: persona + duties + notebook + `dag_diff(cursorFrom..cursorTo)` (capped, with only a count beyond the cap) + scope map (the first N rows of `dag_map`) + budget notes. Compute `inputDigest`.
  4. Create the session (per spike S2's conclusion): the parent is the expert's identity session, the label is `sessionLabel({projectId, actorKind:'expert', actorId, activationId})`, with scoped tools mounted (§7.9).
  5. Budget enforcement: after `queriesPerActivation` tool calls, navigation tools return `budget_exhausted`; when `wallClockMs` expires the activation is aborted (`activation/failed`, reason `timeout`).
  6. End: `activation.close` (usage from `sessionUsage`, `intentIds`, `toolCalls`); on success advance `notebook.lastSeenSeq` to `cursorTo`, on failure don't advance (look again next time).
- Remove `inputSnapshot` from run records (K9): old run records are kept, new ones only have an `activationId`.
- Tests: one activation produces a complete three-layer trajectory; the cursor doesn't advance on abort; budget exhaustion returns a clear error.

#### P4.3 Navigation tools

- Files: `host/experts/nav-tools.js`; all based on the Projection; implemented per §7.9.
- Output size cap: each tool result ≤ 8 KB, paged with `_truncated` beyond that.
- Tests: on S2's 5,000-node project, each tool p99 < 50 ms.

#### P4.4 Notebooks

- Files: `host/experts/notebook.js`; `notebook.patch` mutation; event `notebook/updated` (with a diff, to trace "when the expert formed which judgment").
- Limits: 50 entries, 16 KB; over the limit it's rejected with a hint for the expert to merge entries.

#### P4.5 Trigger engine (K8)

- Files: `host/kernel/triggers.js`.
- Fix K8 first: `runtime.onSessionEvent` updates `lastActivityAt` on any event of a worker session (throttled: at most once per 30 s per node, via `node.update`, event type `node/activity`, **not** shown in the UI activity log).
- Rules (each rule produces a `trigger/fired` event and a wake ticket):

  | Rule | Condition | Wakes |
  |---|---|---|
  | `lowWater` | Sum of runnable nodes' timeboxes < planning latency p90 × safety factor (default 1.5), and no planning activation in progress | Explorers responsible for the relevant partitions |
  | `nodeTerminal` | A node in scope completes / fails | That partition's explorer (debounced 60 s, merged) |
  | `stall` | A running node's `lastActivityAt` exceeds the threshold | postmortem (or explorer) |
  | `coverage` | A completed, unreviewed leaf has had no review claim for more than N minutes | That partition's explorer |
  | `duplicateCandidates` | New LSH candidate pairs ≥ K, or more than the max interval since the last curator activation | curator |
  | `predictionError` | After a node completes, the deviation between `expected` and actual exceeds a threshold | The proposing expert (retrospective ticket) |
  | `escalation` | An `escalate` intent with a valid reasonCode | arbiter |
  | `interval` | Compatibility with the old cycle | legacy-lens experts |
  | `humanAsk` | A human @-mentions an expert in the UI | That expert |

- Merging and debouncing: queued tickets for the same expert merge their reasons; a storm (8 nodes completing at once) produces only 1 ticket.
- Exploration depth is inversely proportional to slack (Q7): with `backlogDepth > 4`, `queriesPerActivation = 6`, otherwise 1; `wallClockMs` likewise.
- Tests: S4 (completion storm) produces only 1 activation; low water triggers before the queue runs dry.

#### P4.6 Compatibility layer and the K7 fix

- `experts.mode = legacy-cycle`: each lens of the old advisor review panel becomes a `legacy-lens` expert (scope the whole graph, trigger `interval`), and its output is converted into `create` intents; behaviour is equivalent to the old cycle (S14).
- K7: remove "prefer 1" from the prompt; the cap becomes `maxProposalsPerActivation` **per expert** instead of shared by the whole review panel; when GPUs are idle and there are no new leaves, `lowWater` triggers planning.
- K16: delete `snapshot.reportSummary`. K17: `createChild` records `createdBy = {actor, activationId}`.
- Tests: S14 legacy parity; concurrency in S1 (time-weighted average) improves over the baseline.

#### P4.7 GC → postmortem expert (K15)

- The old `gc.js` becomes a `postmortem`-type expert, triggered by `nodeTerminal` (failure / timeout) and `stall`; it outputs intents (`ledger`, retry suggestions, cleanup suggestions).
- Fix `presets.patch.yml`: remove the reference to the nonexistent `lab_cleanup`, replacing it with the postmortem's scoped tools.

#### P4.8 Agent-type dispatch strategies reuse the runtime

- `LegacyLlmStrategy` and future agent strategies use the same runner: identity session `dispatcher:<strategyId>`, one activation child session per decision; tools: `dispatch_view`, `resource_status`, `submit_decision` (via the safety envelope).

#### P4.9 Converging Codex trajectories (K10)

- Per spike S3's conclusion: if DSH sessions can be created → mirror `ExecutionLog` into DSH sessions, leaving only `dsh-session` in `TraceRef`; if not → keep the `execution-log` type of `TraceRef`, registered in the activation record, with `trace_explain` able to show both.

#### P4.10 Full trace_explain coverage

- Tests: for 100 randomly sampled `node/started` events in the simulator, `trace_explain` can walk back to the trigger event, and every LLM step on the chain has a `sessionId` (invariants I9, I10).

**P4 acceptance**: S1, S3, S4, S14 pass; I9, I10 hold; single-activation input tokens drop relative to the old advisor snapshot (comparison recorded); the `legacy` actor count is 0.

---

### P5 · Intent pipeline, partitioning and organization

#### P5.1 IntentLog and review leases

- Files: `host/kernel/intents.js`.
- Pipeline (serial, one queue per project): Policy → staleness check (basis behind and the target has changed → `rejected:stale`, plus a wake ticket to the submitter to "reread and rejudge") → Verifier (an empty implementation before P6) → conflict matrix (P5.2) → commit → `intent/applied`.
- Intent TTL expiry → `intent/expired`; experts can withdraw → `intent/withdrawn`.
- Review leases (claims): `claim.acquire {nodeId, intent:'review'|'propose', ttlMs ≤ 10 min}`; only one review claim per node at a time; released automatically on TTL expiry (by code, not an agent).

#### P5.2 Conflict matrix (Q12, written as code)

Files: `host/kernel/conflicts.js`.

| # | Conflict | Rule |
|---|---|---|
| 1 | create vs defer (same parent) | Successfully creating a child on X = a vote that "X is still alive", and pending defer nominations on X are withdrawn automatically (`nomination/withdrawn {reason:'child_created'}`). Vote weighting: a child counts only if it passes dedup and the expert's budget isn't exceeded; one expert counts only one vote per node (C8) |
| 2 | Creating a child after a defer took effect | Rejected, returning "the parent is deferred and needs `resurrect` (with a reason)" |
| 3 | defer vs start | Single writer, serial, first come first served; started nodes can't be deferred, which becomes a cancel suggestion (L3) |
| 4 | create vs create (same parent) | The first arrival's claim is visible; same parent with the same `promptHash` is rejected; semantic duplicates are left to the curator |
| 5 | defer vs defer (same node) | Idempotent merge, keeping the earliest reason |
| 6 | Claim expiry | Released automatically on TTL |
| 7 | Repeated defer / restore | More than 2 times on the same node → forced escalation to the arbiter |
| 8 | Protection period after a new child | A node can't be deferred within 10 minutes of getting a new child |

- Tests: one scenario test per rule; no deadlock or repeated flapping in S3.

#### P5.3 Priority classes, deferred and archiving

- `deferred` is a priority class (B6), and only planned nodes can be deferred (B7, no cascading).
- deferred beyond `deferredTtl` (default 7 days) → `node.archive` (`archivedAt`), moved out of the Projection's hot index, with only aggregate counts shown on the map; `maxNodes` only counts hot nodes, with a separate `maxDeferred` and archive quota (C1).
- Restored by `restore` / `resurrect` intents.

#### P5.4 Tags and similarity recall

- Files: `host/experts/similarity.js`.
- Node `tags {hypothesis, lever, variant}` (B18) are filled in by the proposing expert; the Projection builds an exact tag index.
- Prompt shingle (5 tokens) MinHash (64 hashes, 16 bands × 4 rows) LSH, maintained incrementally in the Projection; `similarCandidates(nodeId)` returns candidates with an estimated Jaccard ≥ 0.6.
- Acceptance: record precision / recall on 30 manually labelled sample groups (method in Appendix A.6); recall for new nodes < 5 ms at 5,000 nodes.

#### P5.5 Partitioner

- Files: `host/experts/partitioner.js`.
- Branch = the subtree of a root node (or of a node marked as a branch root); branches are assigned to explorers by number of active leaves; rebalanced when the load ratio exceeds 1.5 (`expert/handover` event); new branches assigned automatically; an expert's branches are handed over when it retires.
- Optional lead expert: responsible for budget allocation across a group of partitions (outputs `set_priority:scope-group` intents).

#### P5.6 Curator

- Singleton, read-only + nominate-only (B19). Candidates come from the tag index and LSH.
- Constraints: young nodes (< 10 minutes) aren't nominated; at most 5 nominations per activation; nodes with a pending claim or under review aren't nominated; `falseCloseRate > 20%` (share of nominations withdrawn or resurrected, Wilson lower bound) → circuit breaker reduces weight and escalates.
- Handled by status: planned → defer; completed → `mark_redundant` (`redundantOf`); running → can only make a cancel suggestion (L3).

#### P5.7 Arbiter

- Only receives exceptions routed by trigger codes; other experts can't see it and can't "go to it for approval" (C2).
- Optimistic commit + veto window (default 10 minutes): L2 cross-partition actions take effect first, and the arbiter can veto within the window (compensating commit).
- Each expert has an escalation quota per epoch; monitor the escalation rate (escalations / intents), alerting and tightening trigger codes above a threshold.

#### P5.8 Expert library UI

- Active list, descriptors, budget consumption, performance (P6.5), hire / drain / retire actions (L2, humans).

**P5 acceptance**: S3, S13 pass; all conflict matrix tests pass; the duplicate rate metric is visible.

---

### P6 · Verification and correction

#### P6.1 Verifier

- Predicate library: `exists(nodeId)`, `status(nodeId) = X`, `metric(nodeId, name) op value`, `report_has(nodeId, field)`, `report_contains(nodeId, field, text)`, `ledger(hypothesisId) = state`, `child_count(nodeId) op n`.
- Verified synchronously at submission; claims that can't be expressed as predicates are marked `infer`, allowed to submit but not counted as evidence (C6).
- Minimum verified evidence required by irreversibility level (B27): L2 ≥ 1, L3 ≥ 2.
- `citationErrorRate` uses the Wilson lower bound, weighted by "number of verified pieces of evidence", to prevent driving down the denominator by "making fewer claims" (C7).

#### P6.2 Ledger

- Hypothesis ledger `{hypothesisId, statement, state: open|supported|ruledOut, evidence[], updatedBy}`; can only be changed via `ledger` intents, which must carry evidence.

#### P6.3 Prediction-error retrospective

- Fill in `expected {metric, direction, magnitude}` when proposing; compare after the node completes; a deviation over the threshold generates a retrospective ticket to the proposing expert; the result counts toward the expert's calibration.

#### P6.4 Disputes

- Table `disputes` (structure from Q13); type → adjudicator mapping (staleness → code; facts → code checks the ledger, then the arbiter; resource quantity → CFS; resource quality / value → arbiter or human; priority inversion → human); timeout defaults to "keep the status quo"; appeals after a ruling must bring new evidence; each dispute consumes budget and counts toward performance.

#### P6.5 Expert performance

- Not acceptance rate (C13), but: best metric improvement attributed to the expert, ledger confirmations / refutations, prediction calibration, judged-duplicate rate (`dupRateByExpert`), `disputesRaised` and `disputesWon`.
- Rotation: the same expert in the same partition for more than N days → deterministic rotation.

#### P6.6 headline

- The report schema adds `headline` (≤ 300 chars), and `summary` is not truncated (D16); index rows of navigation tools use `headline`.

**P6 acceptance**: predicate verification coverage (verified claims / all claims) is measurable; disputes have timeout defaults; the performance panel is readable.

---

### P7 · Pre-issuance argument and cross-machine dispatch

Prerequisite: P3.5 is live, and the system is fully usable with `contest.mode=off`. Each step of this phase is first validated in `shadow` mode: rounds still open and protocols still compute, but issuance still follows the default rules, with the differences recorded.

#### P7.1 Round state machine and hard-rule validator (deterministic)

- Files: `host/coordinator/rounds.js`; round logs are appended separately to `rounds/<roundId>.jsonl`.
- Rounds open only under contention: demand exceeds supply on the same resource set, or a request is waiting for GPUs "about to be released"; otherwise issue immediately.
- Default plan = the planner's result in the current order; when the deadline expires or the agreement is invalid → adopt the default plan.
- Hard rules:
  1. No over-issuance (including time-reserved parts);
  2. Each party can only dispose of its own requests;
  3. In consensus mode all affected parties sign (authenticated with `holderId`);
  4. p0 floor; any request waiting beyond the cap is served forcibly;
  5. Argument window = min(absolute cap, expected job duration × ratio);
  6. The agreement's `maxDurationMs` is written into the lease's `hardEndAt`;
  7. Credit accounting;
  8. **Idle waste cap**: `idleGpuHours` caused by the agreement don't exceed a threshold;
  9. **Reservations can't be pushed back repeatedly**: the same reservation can be pushed back at most N times.
- New interfaces: `/v1/acquire` returns `contested`; `GET /v1/rounds/:id`; `POST /v1/rounds/:id/messages`; `POST /v1/rounds/:id/agreement`; `GET /v1/rounds/watch?after=`.

#### P7.2 Projection tool `round_simulate`

- Based on `planSchedule` (`preordered: true`): input a proposal (order, notBefore, shape concessions, GPU holding), output each request's expected start / end, delay relative to the default plan, `idleGpuHours`, and violated hard rules.
- After an agreement is submitted, the coordinator recomputes it with the same projector as part of validation.

#### P7.3 consensus mode and agent-type strategies

- Files: `host/dispatch/agent-strategy-base.js`.
- Tools: `round_read`, `round_post`, `round_simulate`, `round_sign`.
- Messages: `claim {requestId, urgency{deadlineAt, waitingMs, humanP0}, justification, evidence[traceRef], bid{credits}}`, `offer {proposal}`, `counter`, `concede`, `agree`.
- Arguable: order and `notBefore`, maximum occupancy, partial satisfaction, cross-round trades, explicit GPU holding and its duration, time slicing, preemption, shape concessions. **Specific devices are not arguable**.
- Each argument is an activation child session under the `dispatcher:<id>` identity session (P4.8), traceable throughout.

#### P7.4 Credits and fulfilment statistics

- Files: `host/coordinator/credits.js`. Project-level credits replenish at a rate; bids deduct; fulfilment statistics (how soon requests claiming urgency actually started using GPUs, whether releases promised in agreements were honoured) affect the replenish rate and are visible to the mediator.

#### P7.5 mediated mode

- A neutral mediating LLM on the coordinator side (hosted on the DSH instance running the coordinator) proposes an allocation, which also passes hard-rule validation.

#### P7.6 peer broker (across trust domains)

- `peer:<machine>` broker: the remote coordinator issues leases, and the local side only recognizes leases; the wire protocol takes A2A as a reference (agent card + task lifecycle); reservations carry TTLs; capped by `budget.maxCommitGpuHours`. Evaluated first in shadow mode.

**P7 acceptance**: S12 passes; shadow mode records the distribution of differences "agreement plan vs default plan"; I6, I7, I14 still hold after consensus is enabled; rounds with no responses issue by default after the deadline.

---

## 11. Tests, simulator and invariants

### 11.1 Test layers

| Layer | Location | Run |
|---|---|---|
| Unit / component self-tests | `scripts/*-selftest.mjs` | `npm test` (every commit) |
| Simulation scenarios | `scripts/sim/scenarios/*.mjs` | `node scripts/sim/run.mjs --scenario <name> --seed <n>` (run the relevant scenarios when each WP completes, and all × 5 seeds at each phase acceptance) |
| Legacy parity | S14 | Every migration-type WP |
| Real-environment smoke | Dev DSH Host | Every phase acceptance (read-only project copy) |

### 11.2 Scenario catalog

| # | Scenario | Main checks | Phase implemented |
|---|---|---|---|
| S1 | Steady state: 200 nodes, 4 GPUs, 3 experts | Concurrency, GPU gaps, start latency | P0 |
| S2 | Scale: 10 projects × 5,000 nodes | commit latency, projection memory, tick CPU, navigation tool latency | P0 |
| S3 | 30 concurrent expert proposals (20% duplicates) | Staleness rate, conflict rules, no flapping | P5 |
| S4 | Completion storm: 8 nodes complete in the same second | Wake merging, only 1 activation | P4 |
| S5 | Random crash points (a crash can happen after any write) | I1–I3, I8 after `recover` | P0 / P1 |
| S6 | Lease lost while running | Node terminated, lease released, re-dispatched | P0 / P3 |
| S7 | Slow agent strategy (never decides) | Fallback takes effect, GPUs not idle | P3 |
| S8 | Malicious strategy (forged / reused leases) | All rejected by the safety envelope | P3 |
| S9 | Multi-machine task starvation (`gang-starvation.mjs` implemented) | Starvation bound, utilization | P3.5 |
| S10 | A machine goes offline during a multi-machine task | Revoked as a whole, released, re-planned | P3.5 |
| S11 | A task finishes early | Reservations only move earlier, never later | P3.5 |
| S12 | Two Labs contend for GPUs: one side doesn't respond, the agreement over-issues, it drags to the deadline | Hard rules, default fallback | P7 |
| S13 | Curator false-kill burst | Circuit breaker, weight reduction, escalation | P5 |
| S14 | Legacy parity: with scripted LLM output, new and old paths produce the same event type sequence | G10 | From P1 |

### 11.3 Invariants

| # | Invariant |
|---|---|
| I1 | Every state change corresponds to at least one event carrying an `actor` |
| I2 | Each project's `revision` strictly increases; event `revision` is monotonically non-decreasing |
| I3 | Event `seq` is contiguous from 1 (cold segments + table together), and confirmed events never disappear |
| I4 | At most one `dispatch/claimed` per node per attempt |
| I5 | At any moment, resources used by running nodes under each broker ≤ capacity |
| I6 | At any moment, no device is in two valid leases |
| I7 | Multi-machine leases are never issued partially; the issued shape matches one of the requested shapes |
| I8 | The Projection is consistent with storage (`checkConsistency` is empty) |
| I9 | Every expert activation has an activation record, `sessionId`, `inputDigest` |
| I10 | Every applied intent links to an `activationId`, `sessionId`, `toolCallId` |
| I11 | Every `dispatch/claimed` carries a `decisionId` and a `leaseId` that passed `verify` |
| I12 | deferred nodes are never claimed |
| I13 | A reservation's start time is never later than the previous estimate, unless caused by a machine going offline or an extend |
| I14 | A multi-machine task's start time ≤ the starvation bound (arrival time + the longest remaining walltime of tasks ahead and running) |
| I15 | With free capacity, p0 nodes go from submission to claim in < 1 s |
| I16 | No writes outside the Executor (`strictWrites=throw`) |

---

## 12. Cutover and rollback

| Phase | Cutover | Rollback | When the old path is removed |
|---|---|---|---|
| P1 | Writers migrated file by file, no switch (zero behaviour change, guaranteed by S14) | `git revert` the corresponding commits; data compatible (only new fields) | Removed as soon as migration completes |
| P1.10 | Automatic migration at startup | Import the backup and go back to the old code version | — |
| P3 | `dispatch.strategy`: first run `legacy-llm` + `shadow=deterministic` for a week to compare, then switch to `deterministic` | Change back to `legacy-llm` | Kept for one more version after P4 acceptance |
| P3.5 | `cluster.planner.mode`: first `greedy` (same as the old version), then `easy` | Change back to `greedy` | `greedy` kept as a comparison mode (for the simulator) |
| P4 | `experts.mode`: `runtime` for new projects, manual switch for old projects | Change back to `legacy-cycle` | Kept for one more version after P5 acceptance |
| P7 | `contest.mode`: `off` → `shadow` → `consensus` | Change back to `off` | Not removed (`off` is a valid config) |

---

## 13. Observability: event catalog and metrics

### 13.1 Event catalog

**Kept old events** (names and `data` unchanged): `project/created`, `project/edited`, `node/created`, `node/proposed`, `node/approved`, `node/rejected`, `node/edited`, `node/sealed`, `node/started`, `node/execution_started`, `node/completed`, `node/failed`, `node/cancelled`, `node/timeout`, `node/retried`, `node/resumed`, `node/escalated`, `node/model_changed`, `node/merge_prepared`, `node/merge_turn`, `node/remote_prepared`, `node/resource_waiting`, `node/resource_granted`, `node/resource_lost`, `run/started`, `run/completed`, `run/failed`, `run/cancelled`, `cycle/started`, `cycle/finished`, `auto/started`, `auto/stopped`, `auto/paused`, `auto/waiting`, `gc/finished`.

**New**:

| Category | Events |
|---|---|
| Kernel | `kernel/noop`, `node/priority_changed`, `node/deleted`, `node/planned`, `node/activity`, `node/archived`, `node/restored` |
| Dispatch | `dispatch/claimed`, `dispatch/claim_released`, `dispatch/start_failed`, `dispatch/held`, `dispatch/rejected`, `dispatch/released`, `dispatch/shadow_decided`, `dispatch/fallback`, `dispatch/preempting` |
| Resources | `resource/reserved`, `resource/reservation_moved`, `resource/reservation_slipped`, `resource/imminent`, `resource/revoked`, `resource/extended` |
| Trajectory | `activation/started`, `activation/finished`, `activation/failed` |
| Triggers | `trigger/fired`, `wake/queued`, `wake/dropped` |
| Intents | `intent/submitted`, `intent/applied`, `intent/rejected`, `intent/withdrawn`, `intent/expired`, `intent/vetoed`, `nomination/withdrawn`, `claim/acquired`, `claim/released` |
| Experts | `expert/hired`, `expert/draining`, `expert/retired`, `expert/handover`, `notebook/updated` |
| Correction | `ledger/updated`, `dispute/opened`, `dispute/resolved`, `retro/opened` |
| Argument | `dispatch/round_opened`, `dispatch/round_message`, `dispatch/round_agreement`, `dispatch/round_default` (Lab side, with `roundId` and round log seq) |

### 13.2 Metrics

| Metric | Definition | Target / use |
|---|---|---|
| Time-weighted average concurrency | ∑(running node count × duration) / total duration | Improve over the baseline |
| GPU gap duration | Time with runnable nodes and free capacity | Approach 0 |
| Dispatch latency | runnable → claimed | Local < 1 s, cluster < 3 s |
| commit latency | p50 / p99 | p99 < 20 ms |
| Activation cost | Input / output tokens per activation | Lower than the old snapshot |
| Intent outcome distribution | applied / rejected (by code) / expired | Staleness rate < 10% |
| Duplicate rate | Share of nodes marked redundant; `dupRateByExpert` | Decreasing |
| `falseCloseRate` | Share of curator nominations withdrawn / resurrected | < 20% |
| Escalation rate | Escalations / intents | Monitored |
| Multi-machine wait | Actual start − arrival; ratio to the bound | ≤ 1 |
| Reservation slips | `slips` per reservation | 0 (except machine failures) |
| Reserved idle GPU-hours | Idle time caused by draining and holding GPUs | Monitored, bounded by a cap |
| Argument outcomes | Number of rounds, agreement rate, fallback rate, benefit of agreements over the default plan | P7 evaluation |
| Output per GPU-hour | Nodes completed and metric improvement per GPU-hour | Normalized evaluation (C12) |

---

## 14. Risks and branching on spike conclusions

| Risk / spike | If the conclusion is… | Handling |
|---|---|---|
| S1: storageDomain `put` doesn't guarantee ordered persistence | `recover()` relies on "events persist before records" | Write one "commit record" per commit (a single key with all effects), then write the tables after the record is written; recovery relies on the commit record. The Executor interface is unchanged |
| S1: single records have a size limit | Large nodes (reports) or large effects exceed it | Large fields in `node.put` effects (`report`, `prompt`) become references (`{ref:'node', rev}`), taken from the node record during recovery |
| S2: activations can't inject tools | Experts have no scoped tools | Create child sessions with `agents.create({setup})` + `subagent/catalog` to keep the session tree (Copilot's approach) |
| S2: tool handlers can't get the calling session | Policy can't tell callers apart | Each Lab-created agent registers only its own scoped tools; the global `metainfer_lab` becomes visible only in human session presets (tool allow-list in `presets.patch.yml`) |
| S3: DSH cleans up old sessions and they can't be marked to keep | Trajectories get lost, breaking D2's premise | Before DSH cleans up, the plugin archives sessions to `~/.dsh/metainfer-research-lab/trace-archive/` (copying the raw `session.v4.jsonl.zstd`, plus sha256), and `TraceRef` gains an `archived` field; needs owner confirmation (D15) |
| S3: plugins can't create DSH sessions | Codex trajectories can't converge | Keep the `execution-log` type of `TraceRef` (the branch already in P4.9) |
| S4: the domain can't upgrade in place | A new domain is needed | The copy migration in step 2 of §8.3 |
| Dual writers during migration | Old and new writes interleave during P1.7 | Migrate each file completely in one go; `strictWrites=warn` records leftover writes; run S14 on every commit |
| Expert cost out of control | Multiple experts + multiple query rounds | Token buckets, `queriesPerActivation`, a global planning budget (X% of experiment GPU-hours), deferring tickets rather than dropping them when over budget |
| Arguments dominated by "the side that talks better" | LLMs persuaded by more assertive statements | Cost signals (credits), after-the-fact accountability (fulfilment statistics), traceable evidence (traceRef), deterministic default after the deadline |
| Planner misestimates | Tasks finish early or walltime is too conservative | Early finish triggers re-planning (reservations only move earlier); walltime is enforced by the watchdog and never later |

---

## 15. Definition of done

Done only when all of the following hold:

1. All WPs are done in PROGRESS.md, with all deviations explained.
2. `npm test` all passes; simulation scenarios S1–S14 all pass over 5 seeds, and invariants I1–I16 all hold.
3. §13.2 metrics reach targets on S1 / S2, with the comparison against `baseline.json` recorded in `docs/refactor/results.md`.
4. After `strictWrites=throw` runs in the production config for a week without errors, it becomes the default.
5. Docs: `docs/01-architecture.md`, `docs/02-agents-orchestration.md` updated to the new architecture; append "Implementation results" at the end of this doc.
6. Old paths removed on the §12 schedule.

---

## Appendix A. Mapping design record items to work packages

### A.1 Appendix B decisions

| # | Decision | Handling | WP |
|---|---|---|---|
| B1 | Narrow `metainfer_lab` actions per preset | Accepted, extended to an all-actor capability table | P2.2 |
| B2 | Expert = descriptor | Accepted | P4.1 |
| B3 | The queue is a derived view | Accepted (G11) | P1.4 |
| B4 | Priority 4-tuple + commit point | Accepted; commit point = `node.claim` | P3 ✅ |
| B5 | Human nodes default to p0, no LLM | Accepted | P3.6 |
| B6 | prune = `deferred` class | Accepted, with an archive tier added | P5.3 |
| B7 | Only planned can be pruned, no cascading | Accepted | P5.3 |
| B8 | Single runnable definition | Accepted (`projection.runnable`) | P1.4 ✅ |
| B9 | Experts only propose | Accepted (G4) | P2, P5 |
| B10 | The dispatcher contains no LLM | Modified: the dispatcher is an interface, deterministic by default; LLM strategies are pluggable but bound by the safety envelope | P3 |
| B11 | Three expert levels | Modified into scope partitioning + escalation routing (D7) | P5.5 |
| B12 | A single chief as exception arbiter | Accepted as the arbiter, with invisibility and quotas added | P5.7 |
| B13 | Escalation driven by deterministic trigger codes | Accepted | P4.5, P5.7 |
| B14 | Optimistic commit + veto window | Accepted | P5.7 |
| B15 | Small pushes + `dag_*` | Accepted, adding `dag_query`, `trace_explain`, `resource_status` | P4.3 |
| B16 | Resident sessions | Modified into stateless activation + notebook + cursor (D6) | P4.2, P4.4 |
| B17 | Deterministic recall + expert ruling | Accepted; recall indexed (tag + LSH) | P5.4, P5.6 |
| B18 | `tag:{hypothesis, variant}` | Accepted, adding `lever` | P5.4 |
| B19 | A single curator | Accepted | P5.6 |
| B20 | Creating a child = a vote | Accepted, with weighting added | P5.2 |
| B21 | Intent log + basis | Accepted | P1.3 ✅, P5.1 |
| B22 | Conflicts default to the status quo | Accepted | P6.4 |
| B23 | Prediction-error retrospective, no voting | Accepted | P6.3 |
| B24 | Claims as predicates | Accepted, adding the `infer` mark and the Wilson lower bound | P6.1 |
| B25 | Explicit truncation | Accepted | P4.3 |
| B26 | `summary ≤ 500` | Rejected; add `headline` instead (D16) | P6.6 |
| B27 | Graded verification strength for irreversible actions | Accepted (L0–L3) | P2.2, P6.1 |

### A.2 Appendix C open questions

| # | Answer | WP |
|---|---|---|
| C1 | deferred backlog: archive after TTL, move out of the hot index, show aggregated on the map, `maxDeferred` | P5.3 |
| C2 | Arbiter degradation: invisibility, quotas, escalation-rate monitoring | P5.7 |
| C3 | Cost of resident sessions: don't use resident sessions (D6) | P4 |
| C4 | Three levels too heavy: no fixed hierarchy (D7) | P5.5 |
| C5 | Code execution boundary: semantic actions are proposed by experts as intents and executed by code; actions that can't be expressed as intents escalate to the arbiter or a human | P5.1 |
| C6 | Claims predicates can't cover: allowed, marked `infer`, not counted as evidence | P6.1 |
| C7 | Countering "making fewer claims": Wilson lower bound + weighting by evidence count + minimum evidence by irreversibility level | P6.1 |
| C8 | Padding nodes to keep a branch alive: vote weighting, quotas | P5.2 |
| C9 | Asymmetric false kills: looser threshold for deferring planned; cancelling running needs the arbiter; completed only marked | P5.6 |
| C10 | Cost model: token buckets + a global planning budget converted from experiment GPU-hours | P4.1 |
| C11 | Curator frequency: triggered by candidate pair count + max interval fallback | P4.5 |
| C12 | Success measures: concurrency, GPU gaps, plus output per GPU-hour | §13.2 |
| C13 | Goodhart: performance looks at outcomes and calibration, not acceptance rate | P6.5 |
| C14 | Zero-downtime migration: switches + shadow mode + legacy parity scenario | §12 |

---

## Appendix B. File change index

| File | WPs changing it |
|---|---|
| `index.js` | P1.4 (load projection), P1.3 (recover at startup), P3.6 (create Dispatchers), P4 (expert runtime lifecycle) |
| `host/store.js` | ✅ P1.2; P1.2 (limit, cold segments), P1.7g (write protection), P1.10 (v2 tables) |
| `host/runtime.js` | P1.7e, P1.8, P3.6 (`dispatchLease`, delete the request-type pump), P3.5.5 (`prepareLaunch`), P3.5.8–9, P4.5 (K8) |
| `host/orchestrator.js` | P1.6, P1.7d, P3.6, P4.6 |
| `host/auto.js` | P1.7b, P1.8, P3.6, P4.6 |
| `host/gc.js` | P1.6, P1.7c, P4.7 |
| `host/lab-service.js` | P1.7f, P1.8, P1.9, P2.1, P3.6 (p0 default), P5.8 |
| `host/reconcile.js` | P1.7a |
| `host/cluster.js` | ✅ P0.1; P3.5.1 (split), P3.7 |
| `host/snapshot.js` | P1.8, P4.6 (delete `reportSummary`) |
| `host/agent-tool.js` | P2.1, P2.2 |
| `host/http.js`, `host/mcp.js` | P1.9, P2.1, P2.3 |
| `host/transcript.js`, `host/execution-log.js` | P4.9 |
| `host/remote-run.js` | P3.5.5 |
| `presets.patch.yml` | P2.2, P4.1 (`lab-expert` family presets), P4.7 (K15) |
| `client.js`, `locale/*.json` | P1.9, P3.5.10, P5.8, P6.5 |
| `package.json` | ✅ `files`, `scripts` |

## 11. Change log: removing legacy-cycle and Step (2026-11-19)

Operator decision: **the legacy advisor cycle compatibility layer is no longer kept**; only the single path "experts + async workers" remains.

- Valid values of `expertsMode` converge to `hierarchy|resident`, default `hierarchy`; `legacy-cycle` is removed from config validation,
  `advance_migration` and status output; existing projects are moved forward to `hierarchy` automatically on read (no error, no data change).
- The starting point of `migration.phase` changes from 1 to 2 (phase 1's old runtime no longer exists).
- `dispatch.strategy` only accepts `deterministic`; `legacy-llm` / `shadow-deterministic` are deleted.
- `hierarchyMode()` is always true (the function name is kept, since the planner references it in several places).
- **The Step concept is removed**: removed the agent tool `step` action, the HTTP `project.step` route, `service.step()`,
  the top-bar Step button, `StepBanner` and its state; `orchestrator.step()` (planning) inside the auto-mode tick is kept,
  but no longer exposed as "run one round manually".
