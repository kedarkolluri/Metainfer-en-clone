# 06 · Extension plan: cross-project/cross-user GPU coordination and per-node model routing

> Status: **V3 implemented and verified locally** (2026-10-23; per-node models + lightweight multi-instance whole-GPU coordinator). The original design stays in the body; the implementation mapping and verification are in section 8. It covers two follow-up directions:
> 1. Global resource coordination when multiple projects / multiple users share a GPU cluster;
> 2. Different nodes using different models and reasoning effort.
>
> This doc is based on the currently implemented `0.6.0-v2` code and real API facts of DSH `0.2.1-rc.2` (sources listed at the end), and gives the data model, scheduling algorithm, failure handling, migration path and acceptance criteria.

---

## 0. Conclusions first

| Priority | Capability | Suggested form | Risk | Estimate |
|---|---|---|---|---|
| P1 | **Per-node model + reasoning effort** | Node fields + project allowlist + effective-value resolution + cost accounting | Low (no change to scheduling semantics) | 1–2 days |
| P2 | **Single-Host global GPU coordinator** | In-process Coordinator + global lease table + fair queue + waiting-state UI | Medium (start lifecycle rework) | 3–5 days |
| P3 | **Multi-instance/multi-user cluster coordination** | Standalone coordinator service (HTTP + SQLite/Postgres) + heartbeats/quotas/auth | High (deployment/ops/isolation) | 2–3 weeks |

Key judgments:

- **GPU coordination can't stay in project.config**. Today each project maintains its own `resourcePools` and `held` ledger, so 10 projects each with `{gpu:1}` would all believe they own a GPU exclusively. The "capacity fact" must be lifted into a **cluster-level, single authoritative lease ledger**, with projects only declaring "requested amount + quota".
- **Model/effort is a node execution attribute, not a project attribute**. Today `project.config.models[role]` can only configure one model per role; a research DAG needs exactly "cheap models for sweeps, strong models for attribution/merging". Per-node overrides are a low-cost, high-value change.
- Both eventually meet at **cost**: GPU leases are priced in GPU-seconds, inference in tokens; only by unifying into "node cost + project budget + user quota" can real multi-tenant fair scheduling be done.

---

## 1. Current state and code facts (design constraints)

| Fact | Location | Implication |
|---|---|---|
| The resource ledger exists only within a project | `host/runtime.js` `ensureCapacity()`, `releaseNode()`; `project.config.resourcePools` | No cross-project view; multiple projects would oversell the same GPU repeatedly |
| The scheduling snapshot only covers this project | `host/snapshot.js` `buildSchedulerSnapshot()` | advisor/scheduler can't see cluster queueing or other projects' usage |
| Auto mode is independent per project | `host/auto.js` `tickOne()` | One project exhausting its budget doesn't affect others, as expected, but resource waits need a new pause reason/backoff |
| Models are configured per role | `host/runtime.js` `roleModel(project, role)`; `project.config.models` | Nodes have no model field; `agentDefaultModel.currentSelection()` as the fallback |
| One working session per node | `childId: node.sessionId`, `agentOptions: roleModel(...)` in `runtime.start()` | The model is bound when the working session is created; `sendMessage` options only have `signal`, so **later conversation cannot switch models** |
| Model capabilities are queryable | DSH `ctx.llm.listModels(provider)`, `ctx.llm.resolveModel(provider, model)` | Gives `reasoning.efforts[]` / `defaultEffort` / contextWindow, for validating effort values |
| A single model override point | `SubagentStartRequest.agentOptions` (provider/model/reasoningEffort/maxTokens) | worker/merge/reviewer can each get a different model per node |
| Storage is a local domain of this profile | `host/store.js` (storageDomain `metainfer_research_lab`) | Not shared between DSH instances; cross-instance coordination needs an external service |
| Crash recovery already has a foundation | `host/reconcile.js` | Can be extended to "reclaim all leases of this holder" |

---

## 2. Direction A: per-node model and reasoning effort

### 2.1 Data model

```ts
// Node execution attributes (NodeRecord additions)
model?: {
  provider?: string;          // omitted = follow the project/role
  model?: string;
  reasoningEffort?: string;   // the adapter's own id, e.g. 'low'|'high'|'max'
  profileId?: string;         // references project.modelOptions[].id, one or the other
  source?: 'user' | 'advisor' | 'escalation';
  reason?: string;            // why it was chosen (advisor proposal/upgrade reason)
};
attempt?: {                   // model upgrades/retries open a new attempt
  index: number;
  sessionId: string;
  anchorSessionId: string;
  model: ModelSelection;
  startedAt: number;
  endedAt?: number;
  stopReason?: string;
  usage?: TokenUsage;
};

// Project config additions
modelOptions?: Array<{         // options defined by the admin/project owner
  id: string;                  // 'flash-max' / 'reasoner-high'
  provider: string;
  model: string;
  reasoningEffort?: string;
  tags?: Array<'cheap' | 'strong' | 'long-context' | 'vision'>;
  pricePerMTokIn?: number;     // for cost estimation
  pricePerMTokOut?: number;
}>;
models?: {
  default?: ModelRef;          // project default
  roles: { worker; advisor; scheduler; controller; merge; gc };
  allowed?: string[];          // modelOptions id / provider:model allowlist; empty = all
};
routing?: {
  advisorMaySelectModels?: boolean;   // advisor proposals may carry recommendedModel
  escalation?: {
    onTimeout: 'same' | 'next-tier' | 'strongest';
    onRunFailure: 'same' | 'next-tier';
    maxEscalations: number;           // default 1
  };
  requireEffortWithinBudget?: boolean;
};
```

### 2.2 Effective-value resolution order (new `host/models.js`)

```
resolveModel(project, node, role):
  1. node.model (editable by the user while planned/running; a suggested value while proposed)
  2. project.config.models.roles[role]
  3. project.config.models.default
  4. ctx.agentDefaultModel.currentSelection().{provider,model,reasoningEffort}

resolveEffort(selection):
  node.model.reasoningEffort
  > project.config.models.roles[role].reasoningEffort
  > provider default (ctx.llm.resolveModel(provider,model).reasoning.defaultEffort)
```

Validation rules:

- **Planning-time validation** (when creating/editing a node): `ctx.llm.resolveModel(provider, model)` resolves, and the requested effort is in `reasoning.efforts[].id`; resolution failure → 400/422, with a list of "available models/efforts".
- **Start-time fallback**: `runtime.start()` validates once more (the model catalog may have changed); failure is handled as `stage='start'`, node failed(start) with an actionable error, and `node.retry` is possible.
- **No silent fallback to another model**: if an explicit choice fails, it fails, avoiding the research-reproducibility problem of "thought it used the strong model but actually used the default".

### 2.3 Who can set the model/effort

| Source | Behaviour |
|---|---|
| User | Chooses when creating projects/successors/merge nodes and editing planned (or proposed) nodes; the picker is rendered from `GET /models` |
| advisor | Proposals may carry `recommendedModel { profileId or provider/model/effort, rationale }`; the Host validates allowlist and budget and stores it as `node.model.source='advisor'`; in confirm mode a human approves finally |
| scheduler | Doesn't choose models (resource scheduling only); avoids the scheduler also taking on quality decisions |
| Auto upgrade | After timeout/failure, upgrade model/effort per the `routing.escalation` policy: **new attempt, new session**, keeping the old session as history |
| reviewer panel | The existing `advisor.reviewers[]` already has provider/model/effort; unify it to reference `modelOptions`, avoiding two sets of config |

### 2.4 Key limitation: the model can only switch on a "new attempt"

DSH fact: `SubagentSendMessageOptions` only has `signal`, no model field. So:

- Model/effort is fixed via `agentOptions` when the worker session is created;
- **follow-ups (continued conversation) keep the original session's model**, which is acceptable and explainable;
- To switch models, a new attempt must be opened for the node (new `sessionId`/`anchorSessionId`, reusing the same worktree/branch). The node record keeps `attempts[]`, and the transcript drawer can switch attempt tabs.
- Upgrade policy = new attempt; ordinary retry = same-model follow-up (current behaviour).

### 2.5 API / UI changes

```
GET  /models?projectId=            -> { defaults, roles, options[], routing, availability }
POST /commands node.edit           -> allows { model, reasoningEffort } (planned/proposed)
POST /commands node.successor|node.merge -> payload allows model
POST /commands project.update      -> merged validation of config.models/modelOptions/routing
GET  /state                        -> node.modelResolved (effective value), node.modelSource, node.attempts[]
GET  /runs                         -> run.model/effort/usage/cost
```

UI:

- Card badges: `flash·max` / `reasoner·high`, a small dot for cost tier;
- Inspector: model picker (sorted by tags/price, showing effort levels and estimated cost), editable while planned;
- New successor/merge, advisor proposal cards: show the suggested model with one-click adoption;
- Settings: `modelOptions` table (provider/model/effort/price/tags), role defaults, whether the advisor may choose models, upgrade policy;
- Run records: model/effort/tokens/cost of each attempt;
- Budget: project/auto mode gains `maxCostUsd`, accumulated as `tokens × price`, pausing with `paused/maxCost` when exceeded.

### 2.6 Cost accounting

- Reuse the existing `node.usage` (already aggregated from `assistant/message.usage`).
- New `cost = inputTokens*inPrice/1e6 + outputTokens*outPrice/1e6 + cacheRead*price*discount` (prices from `modelOptions`).
- Role runs (advisor/scheduler/reviewer/gc) also count toward project/user cost.
- Auto-mode budget adds `maxCostUsd`; upgrade policy is constrained by the remaining budget (no upgrade if insufficient, with a skipped reason recorded).

### 2.7 Acceptance criteria (P1)

1. Node A explicitly chooses `model X + effort high`, and after start the child session really uses that route (check the session model/run record).
2. Node B chooses nothing and follows the project role default; node C inherits the project default;
3. Choosing a nonexistent provider/model or an invalid effort → 4xx at create/edit, with the available values listed in the error;
4. An advisor proposal carries a recommended model and is stored after Host validation; outside the allowlist it is rejected and recorded as rejected;
5. Timeout upgrade: attempt 2 uses a stronger model, attempt 1 stays queryable; with insufficient budget no upgrade happens and the reason is recorded;
6. Cost display and budget pause are correct (unit tests with fake prices + E2E with real token accumulation).

---

## 3. Direction B: cross-project/cross-user GPU cluster coordination

### 3.1 Goals and invariants

Goal: when N DSH instances / M users / K projects share one GPU cluster, guarantee:

1. **No overselling**: at any moment the usage of all active leases ≤ physical capacity;
2. **Lease before use**: a node must get a lease before it may create an agent/worktree and run;
3. **Fairness**: allocate by user weight/quota and project priority, so big projects don't starve small ones;
4. **Recoverable**: after an instance crash/plugin hot reload, leases expire and are reclaimed, never holding GPUs forever;
5. **Observable**: who is using which GPU, queue position, and GPU-second/token cost are queryable;
6. **Optional strong isolation**: at least "exclusive per GPU + CUDA_VISIBLE_DEVICES + process cleanup", stronger with containers/MIG.

### 3.2 Layered architecture

```
DSH instance A (lab plugin) ─┐
DSH instance B (lab plugin) ─┼─ HTTP/Unix socket ─> ClusterCoordinator
DSH instance C (lab plugin) ─┘                       ├─ Inventory providers: local / slurm / k8s / ssh
                                                     ├─ Lease store (SQLite WAL / Postgres)
                                                     ├─ Fair queue + quotas + usage accounting
                                                     └─ Audit log / admin API
```

- **Embedded mode (P2)**: the Coordinator is an optional Host sub-service of the lab plugin (or a standalone Host plugin `dsh-metainfer-cluster`), with in-process calls + local persistence. Suits single machine, single instance, multiple projects sharing.
- **Standalone mode (P3)**: a standalone service (Node + SQLite/Postgres); DSH instances connect via `cluster.url + token`; multi-user/multi-machine/multi-instance.
- **External allocator (P3+)**: Slurm/K8s as the real allocator, with the Coordinator mapping leases to `salloc`/Pods and doing queueing and auditing.

### 3.3 Data model

```sql
-- Physical capacity (synced by the provider/declared by an admin)
pools(id, key, unit /* device|mib|mig */, provider, node, meta_json)
devices(id PK, pool_id, vendor, model, memory_mib, mig_profile, state, lease_id, updated_at)

-- Leases (the single authoritative ledger)
leases(
  lease_id PK, idempotency_key UNIQUE,
  holder_id          -- dsh instance id
  user_id, project_id, node_id,
  pool_id, amount, device_ids_json,
  state /* pending|active|releasing|expired */,
  priority, generation,
  acquired_at, renewed_at, expires_at,
  meta_json
)

-- Queue
queue(id PK, request_json, user_id, project_id, node_id,
      priority, fair_key, enqueued_at, not_before, state)

-- Quotas and usage
quotas(user_id, max_gpus, max_gpu_hours_per_day, max_cost_usd_per_day, weight, priority_class)
usage(user_id, project_id, pool_id, gpu_seconds, tokens_in, tokens_out, cost_usd, day,
      PRIMARY KEY(user_id, project_id, pool_id, day))
audit(id, at, actor, action, lease_id, detail_json)
```

- **Whole-GPU exclusive mode (recommended MVP)**: `amount` only allows whole GPUs, assigning some `device_id`s; lease states go `pending→active→releasing→expired`.
- **GPU memory mode**: `unit='mib'`, allowing sharing; real isolation requires MPS/MIG, not done in the MVP.
- **MIG mode**: each MIG slice enters the pool as an independent device, naturally supporting exclusivity and fairness.

### 3.4 Scheduling algorithm

1. Request enqueue: `needs` → pool matching + priority + fairness key.
2. Each heartbeat/release triggers one scheduling pass:
   - filter available devices;
   - sort by `(priority_class, fair_key)`: `fair_key = GPU-seconds used by the user within the window / weight`, smaller first; FIFO within the same key;
   - allocate to the head request if possible, otherwise skip it (avoiding head-of-line blocking), but with an aging cap to prevent starvation;
   - record `queue_position` and estimated wait (optional).
3. Back-pressure: with no available resources, don't cycle repeatedly; on the Host side the node gets "waiting for resources" metadata and listens/polls `lease` state.
4. Preemption: not in the MVP; P3+ optionally "preempt only queued requests" or "preempt running + grace period + node marked preempted → retry". Research tasks should usually queue rather than preempt, to avoid losing experiments.
5. Fairness metrics: per-user GPU-second curves, queue length, average wait, rejection rate.

### 3.5 Lifecycle and failure handling (Host side)

```
start(node):
  lock: node.status='reserving' (new intermediate state, avoids duplicate starts)
  unlock
  lease = cluster.acquire({holderId,userId,projectId,nodeId,needs,ttl:timebox+5min,priority})
       ├─ GPU available → return a lease
       └─ none → return queued (doesn't block the process; poll/long-poll)
  lock: if obtained → node.leaseId=...; status='running'; resourcesHeld=...
        if queued → status='planned'; node.resourceWait={queuePosition,pool,since}; event node/resource_waiting
  // then create anchor/worktree/activation
```

- **Heartbeat**: the watchdog renews active leases every 10s (TTL ≥ timebox + grace); renewal failure → terminate the node deterministically with `resource_lost`.
- **Release**: `cluster.release(leaseId)` in the `finally` of `finish/terminate/cancel/finishMerge/failNode`, idempotent.
- **Crash recovery**: plugin load → `cluster.listLeases(holderId)` → release all; local running nodes are marked failed(restart) by the existing `reconcile.js`.
- **Orphan processes**: run the existing worktree reaper before release; in whole-GPU exclusive mode, the provider checks before allocation that the device has no leftover CUDA context (nvidia-smi), and quarantines with an alert if not clean.
- **Lock order**: the project lock is never held while waiting on the network for `cluster.acquire`; use the two-phase "reserving → acquire → lock again to commit", avoiding long transactions and deadlocks.

### 3.6 Integration points with existing code

| Existing | Change |
|---|---|
| `runtime.ensureCapacity` / `resourcePools` | Kept as the "project quota limit" (may be empty); real capacity comes from `cluster.pools`; `ensureCapacity` becomes a quota check, and `cluster.acquire` does the real allocation |
| `runtime.start/terminate/finish/finishMerge` | Add a leaseId field, two-phase start, release in finally, heartbeat renewal |
| `runtime.tick` | Add lease renew; lease loss counts as a termination reason |
| `host/reconcile.js` | Add releasing all leases of this holder |
| `host/snapshot.js` | Scheduling snapshot carries `cluster: {pools, free, queuePosition, eta, userQuota}`; the advisor sees global resources |
| `host/auto.js` | New pause/wait reason `resourcesQueued`; avoid idle cycles with no GPU |
| `host/lab-service.js` `getState` | Add a `cluster` snapshot, `node.resourceWait/leaseId` |
| `client.js` | Cluster panel (pools/devices/leases/queue), node waiting badge, lease details, admin quota page |
| New plugin | `dsh-metainfer-cluster` Host plugin (P2); standalone service (P3) |
| New injection | lab `inject` adds an optional `metainferCluster` (obtained optionally with `ctx.get()`, falling back to local mode when missing) |

**Compatibility strategy**: without cluster configured, keep the existing single-project behaviour; once configured, `project.config.resourcePools` becomes the project quota and is no longer treated as physical capacity.

### 3.7 Multi-user / multi-instance

- **Identity**: `ProjectRecord.owner` (userId); coordinator tokens are bound to a user/instance; leases record user/project/node/holder;
- **Auth**: the DSH Host holds the cluster token (only in the Host, never passed to agents); the coordinator checks the token's user/instance permissions;
- **Isolation**: P2 uses "whole-GPU exclusive + CUDA_VISIBLE_DEVICES + process cleanup + audit"; P3 recommends containers/the K8s Device Plugin or Slurm GRES for real isolation;
- **Quotas**: per-user concurrent GPUs, daily GPU-hours, daily cost; over the limit returns `quota_exceeded`, and the node goes `failed(start)` or queues (configurable);
- **Audit**: who took which GPU when, for which project/node, and the release reason; for team chargeback and troubleshooting;
- **Multi-user UI**: ordinary users only see their own projects' queues/usage; admins see global pools, leases, quotas and audit.

### 3.8 Deployment forms and migration

| Phase | Deployment | Fits | Key risk |
|---|---|---|---|
| C0 | In-process Coordinator + JSON/SQLite | Single machine, single DSH, multiple projects | No cross-instance fairness; brief leaks on process crash (TTL recovers) |
| C1 | Standalone Coordinator (HTTP+SQLite WAL, shared disk/local) + N DSH | Multiple instances, multiple users on one machine | SQLite write concurrency/shared-disk locks; a single-writer coordinator is recommended |
| C2 | Coordinator + Postgres + Slurm/K8s provider + container isolation | Multi-machine/team clusters | Ops complexity, provider adaptation, permission model |

Migration: `project.config.resourcePools` is kept as the project limit; add a `cluster` config (pools/provider/url/token); the UI first shows "local mode/cluster mode"; during gradual rollout, whether to use the cluster can be toggled per project.

### 3.9 Acceptance criteria (P2/P3)

1. Two projects each request 1 GPU and the cluster has only 1: A gets the lease and runs, B waits; after A finishes/is cancelled, B starts within ≤ 2 ticks;
2. Host hot reload/crash: after restart the old lease expires and is reclaimed, and new requests can be allocated; the node is marked restart;
3. Heartbeat: the scheduler stops renewing → the lease is released after the TTL, node terminated(resource_lost);
4. Quotas: a user over max_gpus is rejected/queued with an explainable error; admins can view/adjust;
5. Fairness: with two users of different weights, the long-run GPU-second ratio approaches the weights (simulate 10 short tasks);
6. Audit: any lease can be traced to user/project/node/holder/time/release reason;
7. Isolation: the GPU context of a terminated node is cleaned up (nothing left in nvidia-smi), otherwise the device is quarantined;
8. Multi-instance (C1): two DSH instances request at once and only 1 gets it; wrong tokens are rejected; leases expire automatically after an instance goes offline.

---

## 4. Where the two meet: cost-aware scheduling

- **Lease cost**: pools can configure `pricePerGpuHour`; at lease end write `usage.gpu_seconds` and the cost.
- **Inference cost**: per-node model prices → token cost (see 2.6).
- **Unified budget**: project `budget {maxGpuHours, maxCostUsd, maxTokens}`; the auto-mode budget can pause on any dimension; per-user daily quotas are enforced by the coordinator.
- **Scheduling policy enhancement (P3+)**: the scheduler snapshot adds "cluster queue + user quota + cost", letting the advisor/scheduler make explicit trade-offs between "waiting for a GPU" and "switching to a cheaper model/smaller task"; the policy is configurable (e.g. prefer cheap models for sweeps when GPUs are scarce).

---

## 5. Implementation roadmap (suggested)

1. **M5 (P1, 1–2 days)**: `models.js` + node fields/UI/validation + cost display; scheduling untouched.
2. **C1 (P2, 3–5 days)**: single-Host global Coordinator, lease lifecycle, queueing/waiting state, cluster panel, E2E with two projects competing for 1 GPU.
3. **C2 (P3, 2–3 weeks)**: standalone service (HTTP+SQLite→Postgres), multi-instance onboarding, auth, quotas/usage, audit.
4. **C3 (P3+)**: Slurm/K8s provider, container/MIG isolation, preemption/checkpoints, cost-aware scheduling, billing panel.

Every phase keeps: off by default (unconfigured = old behaviour), offline self-tests + real-machine E2E, hot reload never breaks running nodes.

---

## 6. Decided (2026-10-23)

1. **Multi-user form**: multiple DSH instances, shared across machines; the coordinator is provided as a DSH Host plugin, with no extra service.
2. **GPU granularity**: whole-GPU exclusive.
3. **Scheduler**: no Slurm/K8s; as lightweight as possible, usable with just DSH.
4. **Model selection**: users choose freely; upgrading to more expensive models offers both **manual + automatic** paths, with automatic upgrade toggled by project config (off by default).
5. **Undecided**: quota/billing units, preemption policy and container-level isolation are left for later (the current implementation already records usage/GPU-seconds, and quotas can be added on top).

---

## 7. Appendix: sources of DSH API facts

- `ctx.agentDefaultModel.currentSelection()`：`@deepseek-ai/dsh-agent-default-model/lib/types/index.d.ts`
- `AgentOptions { provider?, model?, reasoningEffort?, maxTokens? }`：`@deepseek-ai/dsh-agent/lib/types/runtime-types.d.ts`
- `SubagentStartRequest.agentOptions`：`@deepseek-ai/dsh-subagent/lib/types/types.d.ts`
- `SubagentSendMessageOptions { signal }` (no model override): same as above
- `ctx.llm.listModels(provider)` / `resolveModel(provider, model)` / `LlmResolvedModelInfo.reasoning.efforts`：`@deepseek-ai/dsh-llm/lib/types/index.d.ts`、`types.d.ts`
- Existing implementation: `host/runtime.js`, `host/snapshot.js`, `host/auto.js`, `host/reconcile.js`, `host/store.js`, `host/orchestrator.js`


---

## 8. V3 implementation and verification (2026-10-23)

### 8.1 Per-node model + reasoning effort

- New module `host/models.js`: `resolveModelSelection` (node > role > project default > agentDefaultModel),
  `validateModelSelection` (provider registration, `resolveModelInfo` resolution, effort enum, allowlist),
  `buildModelCatalog` (`GET /models`: config items + provider/model catalog + role defaults + routing),
  `costOfUsage` (billing by `modelOptions` unit prices) and `nextTierSelection` (upgrade tier).
- Project config additions: `modelOptions[{id,provider,model,reasoningEffort,tags,pricePerMTokIn/Out}]`,
  `models.default` (compatible with the old flat `models.<role>` form), `routing{advisorMaySelectModels,autoUpgrade,maxAttempts}`.
- Node additions: `model`, `modelResolved`, `attempts[]` (one attempt per run: session/model/startedAt/endedAt/
  status/stopReason/usage/costUsd), `usage`, `costUsd`; the model can be set by `node.edit` / `node.successor` / `node.merge` / advisor
  proposal `recommendedModel`; `GET /models` serves the UI picker.
- New attempt semantics: the model is bound when the worker session is created, and DSH `sendMessage` has no model parameter, so **switching models = a new attempt (new session,
  reusing the same worktree/branch)**; follow-ups still keep the original model.
- Two upgrade paths:
  - Manual: `node.escalate` (failed, or a completed unsealed leaf) or `node.retry {model|upgrade}`;
  - Automatic: with `routing.autoUpgrade=true`, on a `timeout`/run failure with attempt count < `maxAttempts`, the Host automatically opens a new attempt
    with the next, more expensive profile (bound by the `auto.maxCostUsd` budget; merge nodes are not auto-upgraded).
- Cost: `auto.maxCostUsd` budget + `auto.costUsed` + `paused/maxCost`; nodes/attempts/auto mode/run details all show tokens and dollar cost.

**Verification**:

1. `prj-d53b72c0/n-0003`: set `model.profileId=flash-max` → after start, `modelResolved` and attempt 1 use that profile,
   and after cancel `usage/costUsd=0.005632` (the unit price config takes effect).
2. Invalid model `{provider:no-such-provider}`: `node.edit` returns `model_unavailable` (provider-unregistered),
   and `GET /models` can also show the available providers/models.
3. `prj-319bed92`: 1-minute timeout + `autoUpgrade=true`: attempt 1 cheap times out (usage 5174 tokens, cost 0.000191) →
   `node/model_changed`/escalation enters attempt 2 with the premium profile (cost 0.000525, cumulative 0.000716); manual
   `node.escalate` works the same way.
4. An early auto-upgrade bug (`newSessionId` not imported, so attempt 2 didn't start) was fixed and retested.

### 8.2 Lightweight multi-instance whole-GPU coordinator

- `host/cluster.js`:
  - **Coordinator** (can run inside any DSH instance): `node:http` + a JSON state file
    `~/.dsh/metainfer-research-lab/cluster-state.json`; Bearer token auth; endpoints
    `GET /health`, `GET /v1/status`, `POST /v1/register|acquire|renew|release`.
  - **Machine/instance registration**: each DSH instance reports `machineId + instanceId + devices[]` (enumerated with `nvidia-smi` by default,
    or listed explicitly in config, convenient for testing without GPUs); 10s heartbeat, offline after 30s.
  - **Whole-GPU leases**: idempotent by `requestId`; `machineId` affinity (leases only come from the requesting instance's machine); with no free GPU, enter a FIFO
    queue (priority first); after release/TTL expiry the queue is scheduled automatically; 2s TTL reaper; GPU-second usage accounted per user/project.
  - **Client manager**: registers at startup and heartbeats periodically; `acquire/renew/release/releaseAllMine/getStatus`;
    coordinator and client can be the same instance (`role:'both'`).
- Runtime integration:
  - GPU nodes (`needs.gpu>0`) take a lease before `runtime.start`; with no GPU the node stays `planned` and writes
    `resourceWait{requestId,position,machineId,amount}` (no agent/worktree creation, no CPU subagent used);
  - `startLeasePump` polls waiting nodes every 2s, and once a lease arrives writes `node.lease` and continues starting;
  - the watchdog schedules every second and renews leases every heartbeat, and renewal failure terminates deterministically with `resource_lost`;
  - `releaseNode` in `finish/terminate/cancel/finishMerge/failNode` releases the lease uniformly; at plugin load
    `releaseAllMine()` + `reconcileRunningNodes()` clean up leases and stale nodes from a crashed instance;
  - auto mode enters `waiting/awaitingGpu` on `resourceWait`/no free GPU, without idle cycles;
  - `getState.cluster`, `GET /cluster`, `metainfer_lab action=cluster` expose pools/machines/leases/queue/usage.
- Config: `~/.dsh/metainfer-research-lab/cluster.json` (off by default; example in the repo's `cluster.example.json`).

**Verification**:

1. Start a coordinator locally (`role:'both'`, fake 1 GPU): auth off/wrong token → 401; health/status OK;
   machine inventory and heartbeats visible.
2. Project A (needs gpu=1) start → gets lease `lease-...`, `node.lease.deviceIds=['local-machine:gpu0']`;
   project B (needs gpu=1) start → `queued position=1`, `resourceWait` written, no deadline/agent.
3. Cancel A → lease released; the pump hands the lease to B within ~2s and starts B automatically (no manual Step needed).
4. Plugin hot reload: B is reconciled to failed(restart), `releaseAllMine` releases its lease; usage records GPU-seconds
   (A 10.1s / B 50.3s); after reconcile the lease/resourceWait fields are cleared (fixed).
5. Multi-machine/multi-instance: register a second machine over HTTP (2×fake GPU, instance `dsh-remote-1`, user alice) →
   `GET /v1/status` shows 3 GPUs, broken down by machine; the remote machine's acquire gets `remote-machine:gpu0`;
   after `ttlMs=2000` expires, the reaper reclaims it automatically and writes usage; missing token → 401.
6. Fix: the coordinator didn't close its HTTP server on exit, so after hot reload the port was held by the old instance and the reaper stopped working → now
   `coordinator.close()` closes the server + clears timers (the leftover 8791 port from the old code instance only affected the dev machine, which switched to an 8794 config).
7. Offline self-tests 19/19 (new `/cluster` route); Host version `0.8.0-v3` hot-loaded.

### 8.3 Known limitations

- **Machine affinity**: leases only allocate GPUs on the requesting instance's machine; using GPUs across machines requires DSH running on the target machine too (worktree and
  subagent run locally). Real cross-machine execution needs a shared FS + remote subagent provider and is follow-up work.
- No preemption/quotas/container isolation; whole-GPU exclusive mode is implemented by Host-side convention + `CUDA_VISIBLE_DEVICES`-style hints,
  and strong isolation needs later container/MIG support.
- Multi-machine networks must be able to reach the coordinator's HTTP port, and the token should be set to a long random string; coordinator state is a single JSON file
  (single writer, enough for lightweight scenarios).
- The auto-upgrade policy is currently "next tier by price"; an adaptive policy based on evals/success rate is not yet implemented.

---

## 9. Coordinator usage, visualization and "multiple coordinators" governance (added 2026-10-24)

### 9.1 How to use the coordinator (**pure GUI**, recommended)

**No command line, no JSON editing, no plugin reload needed.** All configuration is done in the DSH UI:

1. **Coordinator machine**: refresh the DSH page → open any project (or the project list page) → click **"Cluster settings"**
   (reachable from the project list header, the workspace `⋯` menu, the gear next to the cluster chip, and "Configure cluster" in the cluster dialog).
2. Fill in the form: tick **Enable cluster**; choose role **Coordinator** or **Both**; `clusterId` (unique across the cluster);
   `machineId` (unique per machine); `listen` host/port (e.g. `0.0.0.0:8794`); **token** (long random string);
   keep device mode **Auto (nvidia-smi)** or switch to a manual list; turn `dashboard` on.
3. Click **Save and apply**. The Host validates and persists the config, then **hot-restarts the coordinator in process** (closes the old listener, writes
   `cluster.json`, starts the new coordinator, registers this machine), and the response returns the new status directly; the UI shows
   `enabled/connected/clusterId/coordinatorId/pools/machines` and an **Open board** button.
4. **Other machines**: likewise go to "Cluster settings" → tick enable → choose role **Client** → `clusterId` and token match the coordinator →
   set `url` to `http://<coordinator-ip>:<port>` → Save and apply. Success when the status shows connected and the machine pool.
5. Then create/start nodes in DSH as usual: GPU nodes queue for whole GPUs automatically; the cluster chip/dialog show it live.

> The token is a password field: leaving it empty keeps the saved token; only a new value overwrites it; the UI only shows a `tokenSet` mask.
> If nodes still hold GPU leases when saving, the Host refuses (409 `cluster_busy`); wait for the nodes to finish or stop them first.
> Saving doesn't reload the plugin or require a page refresh; the first install of a new client version needs one page refresh to load the GUI.

**Config fields (one-to-one with the GUI form)**

| Field | Description |
|---|---|
| `enabled` | Master switch; when off, coordinator listening/heartbeats/leases all stop and nodes use local mode |
| `role` | `coordinator` / `client` / `both`; a cluster should have only one instance that includes the coordinator |
| `clusterId` | Unique across the cluster; a client whose id differs from the coordinator's is rejected with 409 `cluster-mismatch` |
| `instanceId` / `machineId` | Instance and machine identifiers; machineId is used for whole-GPU ownership and machine-claim conflict detection |
| `coordinatorId` | Optional display name of the coordinator |
| `url` | Address clients use to reach the coordinator; the coordinator also uses it to connect to itself |
| `listen.host/port` | Coordinator listen address; cross-machine needs `0.0.0.0` and a firewall opening |
| `token` | Bearer auth; the GUI only shows whether it's set; empty keeps it unchanged; empty + already set = kept |
| `heartbeatMs` / `leaseTtlMs` | Heartbeat period and lease TTL (entered in seconds/minutes in the GUI) |
| `devices` | `null` = auto nvidia-smi; or manual `[{id,model,memoryMiB}]` (also works for testing without GPUs) |
| `dashboard` | Whether the coordinator serves a built-in read-only board |
| `allowMultipleCoordinators` | Allow different coordinators on the same machine (default false; overrides the machine-claim protection) |

**Advanced/fallback (only for ops automation, not required)**

- The config file is still `~/.dsh/metainfer-research-lab/cluster.json` (written automatically by the GUI, permissions 0600), and can go under config management;
- `GET /cluster/config` and `POST /commands {type:'cluster.config'}` are used by the GUI and can also be used for automation;
- `node scripts/cluster-status.mjs` and the coordinator's built-in board are for on-call/monitoring;
- Only nodes with `needs.gpu > 0` go through the cluster: start first takes a whole-GPU lease, and with no GPU stays planned + `resourceWait{position,...}`
  (no worktree/subagent created), continuing automatically once the lease arrives; cancel/complete/timeout releases it.

**Common ops operations**

| Goal | Operation |
|---|---|
| Pause cluster scheduling | Cancel/let all nodes wait; set coordinator config `enabled:false` and hot reload |
| Clean up leftovers of a crashed instance | Restart the coordinator instance (expired leases are reclaimed at load) + hot reload each instance to trigger `releaseAllMine` |
| Verify the token | A wrong token returns HTTP 401 |
| View the coordinator state file | `~/.dsh/metainfer-research-lab/cluster-state.json` (written only by the coordinator) |
| Reset the cluster | Stop all instances → delete the state file and `*.lock` → restart the coordinator |

### 9.2 How to visualize cluster state

Four complementary views are provided:

1. **DSH panel (operation entry)**: the **cluster chip** in the project workspace's top bar (when enabled shows `mode · GPU free/total · queue length`);
   click to open the **cluster dialog**: overview (clusterId/coordinator/machines/gpu summary), device list per machine, active leases
   (project/node/user/machine/device/expiry), queue position and wait time, usage (GPU-seconds); the dialog only polls every 2s while open.
   Node cards/inspector also show `Waiting for resources (gpu×N) · #position` and the lease (machine/device/expiry), and start/retry buttons are disabled while waiting.
2. **Coordinator built-in dashboard**: open `http://<coordinator-ip>:8794/` in a browser (when `dashboard:true`).
   The page is zero-dependency HTML: after entering the token it auto-refreshes every 3s, showing overview, machines/GPUs, leases, queue, usage;
   suitable for an on-call wall display or ops staff without a DSH client. The token is only stored in the browser's localStorage.
3. **CLI**: `node scripts/cluster-status.mjs [--url URL --token TOKEN] [--json] [--watch 3]`,
   reads the local `cluster.json` by default; prints a human-readable table or JSON, read-only with no side effects.
4. **API**: `GET /v1/status` (Bearer token) returns the full JSON, which can feed Prometheus/home-grown monitoring; `GET /v1/health` needs no auth,
   suitable for load balancer health checks.

In addition, node-level events `node/resource_waiting|granted|lost` go into the project activity log, so you can trace a single node's queueing/lease grant/lease loss.

### 9.3 What if different users start multiple coordinators?

**Semantics**: the coordinator is a **single writer**. Multiple coordinators = multiple independent, mutually invisible "cluster islands"; each maintains its own
machines/leases/queue and they **do not** coordinate with each other. If clients of the same GPUs point at different coordinators, those GPUs could in theory be leased twice,
which is a configuration error that must be avoided.

**Three safeguards implemented**

1. **`clusterId` consistency**: client register/acquire/renew/release all carry `clusterId`, and the coordinator returns
   `409 cluster-mismatch` on a mismatch, so machines/leases never get mixed into the wrong cluster.
2. **State file lock**: at startup the coordinator takes a `*.lock` (with pid/url) on its `stateFile` (default `cluster-state.json`);
   if another live coordinator already holds the same state file, the new coordinator refuses to start and returns
   `coordinator-already-running (pid …, url …)`. This stops the same machine/same user from starting a coordinator twice.
3. **Machine claim**: each cluster-enabled DSH writes
   `{machineId,pid,coordinatorUrl,clusterId,at}` to `~/.dsh/metainfer-research-lab/machine-claim-<machineId>.json`;
   if another live DSH process on the same machine has claimed a different `coordinatorUrl` that hasn't expired (120s), the new instance enters
   `blocked=true`, `error='machine-claimed-by-other-coordinator'`, and refuses acquire; it can be overridden explicitly with
   `allowMultipleCoordinators:true` (not recommended).

**Ops rules (recommended)**

- **One cluster runs only one coordinator**: the admin machine has `role:"both"` (or `"coordinator"`), all other machines `role:"client"`;
  unify `clusterId` and token, and use a firewall to allow only the cluster subnet to reach the port.
- **Different clusters must be isolated physically/logically**: different `clusterId`, ports, tokens and machine sets; don't share GPU machines.
- **Failover**: currently a single writer with no HA. After the coordinator dies its state file remains; after a restart leases expire by TTL and are reclaimed,
  and client heartbeats reconnect automatically (each heartbeat re-registers/fetches status). Before restarting make sure the old process has exited, otherwise the state file lock prevents
  the new process from taking over (a deliberate protection).
- **Diagnosis**: `clusterId/coordinatorId` from `/v1/status`, the client's `state.cluster.error/blocked/claimConflict`,
  the coordinator log `metainfer-cluster: coordinator listening on …`, and `cluster-status.mjs` can all pinpoint "connected to the wrong coordinator".

**Residual risk (known)**: the machine claim only covers **the same machine**; if a machine's DSH deliberately points at another coordinator,
it won't know that the coordinator on another machine also manages the same set of machines. Cross-machine scenarios still rely on deployment discipline + firewall +
clusterId governance. When multi-coordinator disaster recovery is really needed, introduce a shared database/lease service (Postgres/etcd) and leader election,
which is beyond the current "lightweight, usable with just DSH" scope.

---

## 10. Relation between the in-project Scheduler and the cluster Coordinator (multi-machine, multi-node)

### 10.1 First, "is it a leftover?"

**Partly yes.** The "scheduler prompt" in project settings comes from M3's single-project orchestration stage, when there was only the in-project
`resourcePools` ledger and no notion of a cluster; after V3 introduced the coordinator, the snapshot/prompt at first still only described project resources,
so a leftover "two sets of scheduler semantics" wording existed. The following corrections have been made:

1. `buildSchedulerSnapshot` adds a `cluster` section (global pools/free, this machine's machineId, this project's leases/queue,
   project GPU quota), and states the coordinator's authority explicitly;
2. The default scheduler prompt adds a "Two-layer authority" note; **user-defined prompts also get the same environment facts appended**
   (avoiding custom prompts assuming "the scheduler can reserve GPUs");
3. In cluster mode `project.config.resourcePools.gpu` is enforced explicitly as a **project-level GPU concurrency quota**;
4. New `project.config.clusterPriority` (0–100) as the coordinator queue priority;
5. In cluster mode the auto controller uses the coordinator's free/project quota to judge whether it can start, no longer misjudging with local pools;
6. UI copy updated in V5 (scheduler prompt explanation, clusterPriority, coordinator authority hint).

### 10.2 The two "schedulers" are different layers

| Layer | What it is | Who runs it | Decision authority |
|---|---|---|---|
| **In-project Scheduler (LLM role 'scheduler')** | Reads this project's DAG/planned nodes/project quota/cluster snapshot and outputs `starts:[{nodeId,reason}]` | One activation per project, within each DSH instance; its prompt is `prompts.scheduler` in project settings | **Advises**: which planned nodes of this project start first, and in what order; cannot pre-reserve GPUs or allocate across projects/machines |
| **Cluster Coordinator (deterministic service)** | Whole-GPU lease ledger: machine registration, acquire/renew/release, queue, TTL, usage | The single authoritative instance in the cluster (an HTTP service inside a DSH Host, no LLM) | **Hard authority**: whether and when to grant a given GPU; doesn't read the DAG/prompts or care about experiment content |
| Runtime / Auto | Turns advice into execution; checks quota then acquires a lease; queue pump, heartbeat renewal, release at the end; auto waiting | Each DSH Host | Executes/gatekeeps: the scheduler's advice only really starts once a lease is obtained |

### 10.3 "Whom to listen to": conflict resolution rules

1. **For GPU admission, listen to the coordinator**. The scheduler saying start doesn't mean it can start: the runtime must
   acquire whole GPUs from the coordinator; with no GPU the node enters `planned + resourceWait` (the coordinator queue), and only once the lease pump gets a GPU does it actually create the
   worktree/agent. The scheduler cannot override, pre-reserve or grab GPUs across projects.
2. **For which starts first within a project, listen to the scheduler** (within what can be admitted). The coordinator decides the grant order only by queue priority/FIFO,
   and makes no semantic judgment of "which experiment is more valuable"; `project.config.clusterPriority` is the only weight when projects compete for GPUs.
3. **For the project GPU quota, listen to the Host**: `resourcePools.gpu` is the project-level concurrency limit; over it, the runtime rejects directly with `project_gpu_quota`
   (the scheduler should see the quota in the snapshot and avoid this).
4. **For whether an experiment should be done, listen to the advisor/humans**: the advisor generates the DAG; humans can approve/reject/cancel; neither the coordinator nor the scheduler changes
   experiment content.
5. Lease lost/renewal failure: the Host terminates the node deterministically (`resource_lost`), and the scheduler sees failed in the next round without taking part in the kill.

### 10.4 Full timeline of a multi-machine multi-node request

```
Advisor(LLM)  ──proposal──▶  planned nodes (DAG)
                                      │
Auto/Step ──▶ project Scheduler(LLM, prompts.scheduler)
                                      │ starts:[nodeId...]
                                      ▼
                              Host Orchestrator
                                      │ runtime.start(node)
                                      ▼
                     project GPU quota check (resourcePools.gpu)
                                      │
                                      ▼
                 Coordinator.acquire(whole GPU, machine-affine, priority)
                         │ granted                    │ no free card
                         ▼                            ▼
                 node=running, lease            node=planned + resourceWait
                 heartbeat renew                2s lease pump retries acquire
                         │                            │
                         ▼                            ▼
                 worker/merge agent            auto start once the lease arrives
                         │
                         └── finish/cancel/timeout ──▶ release lease
```

**Multi-machine meaning**: each DSH instance maintains its own project schedulers. Two placements:
- **local**: the node runs on the DSH machine itself, with machine-affine leases;
- **fleet** (V6): the DSH control machine may have no GPU; when a node requests `needs.machines>1` or the project's placementMode=fleet,
  the coordinator grants a whole-GPU combination from several registered remote GPU machines at once (multi-machine lease); the worker still runs on the control machine
  (local worktree, visible via NFS), but GPU commands are executed by the generated `.dshex-run` wrapper via SSH inside the remote container.
The scheduler still only suggests node ids and doesn't pick machines; the coordinator decides which machines to grant.

### 10.5 Is the scheduler prompt in project settings still useful?

Yes, but its responsibility is limited to **the in-project experiment start strategy**: priority, exploration order, cost/time preferences, avoiding duplicate experiments, etc.
In cluster mode it's recommended to write:

- "Start nodes that need no GPU first; suggest starting GPU nodes only when the snapshot's `cluster.pools.gpu.free > 0` or queueing is explicitly accepted";
- "Respect `cluster.project.gpuQuota` and `maxRunningNodes`";
- "Don't treat the scheduler as resource reservation; the actual start is decided by the coordinator".

Even if a custom prompt says "start everything", the Host still checks quota item by item + acquires, and the coordinator may still queue, so safety is not compromised.

### 10.6 Fixes and measurements this round (2026-10-24)

**Corrected "leftover" points**

1. `buildSchedulerSnapshot(store, project, cluster)` adds a `cluster` section: global pools/free, this machine's `machineId`,
   this project's leases/queue, the project's `gpuHeld/gpuQuota`, with explicit authority wording;
2. The default scheduler prompt adds "Two-layer authority"; **custom scheduler prompts also get the same environment facts appended**
   (it only limits "in-project advice" and won't let the scheduler mistakenly think it can reserve GPUs);
3. In cluster mode `project.config.resourcePools.gpu` is enforced as the **project GPU concurrency quota**:
   the runtime checks before acquire and rejects directly with `project_gpu_quota` when over;
4. New `config.clusterPriority` (0–100, settable in the GUI), by which the coordinator queues at acquire;
5. In cluster mode the auto controller uses the coordinator's free/project quota to judge `canRunPlanned`, no longer misjudging with local pools;
6. UI (V5): in settings the scheduler prompt is renamed "In-project experiment scheduling prompt (does not allocate GPUs)" with an explanation;
   the cluster status/config dialogs add the hint "the coordinator is the final authority on GPU admission"; waiting nodes add "the scheduler cannot reserve GPUs";
   new "Cluster scheduling priority" setting.
7. Recovery/boundary fixes:
   - For the orphan state "lease obtained but node still planned" after a hot reload, the pump first renews the lease, then starts with it;
     if the lease is lost/start fails, it releases and cleans up;
   - In cluster mode, a follow-up (continued conversation) on a GPU node is **rejected with a hint** (because follow-ups don't go through leasing);
     use `node.retry`/`node.escalate` to open a new attempt instead (new session + re-acquire whole GPUs);
8. Scheduler run records now include `inputSnapshot.cluster`, making it easy to audit "what it saw at the time".

**E2E (within this project, fake 1×GPU, clusterId=sched-test, project gpuQuota=1)**

- After the project root completed, two GPU planned nodes; after starting the first, `start_node` on the second → coordinator queue
  (old code path); after reload, corrected to:
- `retry_node` on a failed GPU node → new attempt, re-acquire lease → running;
- with the GPU taken (held 1/1), `retry_node` on another GPU node → **`project_gpu_quota: project GPU quota reached: held 1/1, node needs 1`**;
- after freeing the GPU, Step (scheduler pass only) → scheduler run `run-7e0ad40b`'s `inputSnapshot.cluster` contains
  `pools.gpu.free=1, project.gpuQuota=1, machineId=local-machine, leases:[], authority:"coordinator is final authority..."`;
  the LLM output explicitly says "No GPU is claimed here; n-0004 will still have to acquire a whole-GPU lease from the
  coordinator at start", proposing only one start, n-0004 (respecting the quota), after which the coordinator granted the lease and started it.

**Conclusion**: the in-project scheduler is still a project-level "advisor"; the coordinator is the cluster-level "GPU grant/queue authority"; the runtime is the execution gatekeeper.
In multi-machine scenarios each DSH's project scheduler only sees whole GPUs available on its own machine (machine-affine), and cross-machine fairness is carried by the coordinator's
queue/priority/usage; really "dispatching tasks to another machine" is still a future remote-execution capability.

---

## 11. Remote GPU fleet (SSH + containers + NFS) and "multi-machine multi-node" support

### 11.1 Use case (supported in V6)

Typical deployment: **DSH Lab runs on a control machine without GPUs**; GPUs are on several GPU servers; all machines mount the same NFS;
each GPU machine's training environment is in a container; the control machine can SSH into these GPU machines and `docker exec` into the containers.
The worktree is on NFS, so remote containers see the same code paths.

V6's fleet mode is implemented for exactly this scenario:

```
Control machine DSH (no GPU)
 ├─ worker agent + git worktree (local/NFS)
 ├─ requests a multi-machine whole-GPU lease from the coordinator (needs: {gpu:N, machines:M})
 ├─ Host generates worktree/.dshex-run/{manifest.json, remote.sh, launch.sh, runner.mjs}
 └─ worker SSHes to the leased machines via the .dshex-run wrapper → docker exec into the container → runs the GPU program
GPU machines (registered by the control machine's DSH; no DSH needed on the GPU machines)
 ├─ existing containers (runtime docker/podman/apptainer/none)
 ├─ mount the same NFS (pathMap maps the local worktree to the container path)
 └─ N whole GPUs each, leased to the control machine centrally by the coordinator
```

### 11.2 Mechanism ("request first, then use")

1. Configure the **Fleet** in the cluster GUI: the machine list (machineId, SSH host/user/port/keyPath, container, workdir, devices,
   pathMap), plus `placementMode`, `masterPort`, and a global pathMap.
2. On startup/heartbeat, the control machine's DSH discovers each GPU machine's GPUs via SSH (or explicitly configured devices) and registers them with the coordinator;
   the GPU machines need no DSH installed.
3. When a node needs multiple machines it declares `needs: {gpu: 4, machines: 2}` (**request first**). After checking the project GPU quota, the Host requests
   a fleet lease from the coordinator: the coordinator allocates **whole GPUs, across machines, all-or-nothing** over all online fleet machines; if not enough, the whole request
   queues, never granting only half.
4. Once the lease is granted (**then use**), the Host writes `.dshex-run/` in the worktree:
   - `manifest.json`: lease, each machine, rank, CUDA_VISIBLE_DEVICES, remote worktree path, master address;
   - `remote.sh <machineId> <cmd...>`: runs a command inside the given machine's container;
   - `launch.sh "<cmd with $DSHEX_*>"`: runs the same command concurrently on all leased machines, injecting rank/world size/GPU count/
     master address and other env vars (suitable for `torchrun`/MPI launch scripts);
   - the leader script runs via SSH, inside the container; `.dshex-run/` is added to git exclude and never committed into the experiment history.
5. Heartbeats renew the lease; complete/cancel/timeout releases the whole lease group and records GPU-second usage.

### 11.3 Support matrix (updated)

| Need | Current | Notes |
|---|---|---|
| Concurrent nodes on a single machine in a single project | ✅ | local placement; whole-GPU leases |
| A single node requesting multiple local GPUs | ✅ | local placement (`needs.gpu:N`) |
| **Control machine without GPUs, all GPUs on remote machines** | ✅ | fleet placement; SSH + containers + NFS |
| **One node across multiple GPU machines (torchrun/MPI multi-node)** | ✅ (V6) | `needs.machines>1`; coordinator multi-machine whole-GPU lease; launched via `.dshex-run/launch.sh` |
| Multiple machines each running independent projects/nodes, sharing a coordinator | ✅ | Global queue/quota/GPU-second usage |
| One project DAG shared across multiple DSH instances | ❌ | Project state is still single-DSH local storage |
| Remote execution/container orchestration without SSH | ❌ | Relies on preconfigured SSH, containers and NFS; no built-in container orchestration |
| K8s/Slurm multi-node jobs | ❌ | Outside the lightweight scope; could be a later allocator provider |
| Distributing remote agents/DSH processes | ❌ | The worker agent still runs on the control machine, only GPU commands run remotely |

### 11.4 GUI config fields (no command line needed)

Cluster settings dialog → Remote GPU machines (Fleet):
- Master switch, placementMode (local/fleet/auto), masterPort, global pathMap;
- Per machine: machineId, SSH host/user/port/keyPath/options, container runtime/name/workdir/user/env,
  device auto-discovery or manual list, machine-level pathMap;
- pathMap example: local `/home/lab/.dsh/metainfer-research-lab/worktrees` →
  in-container `/nfs/dsh/worktrees` (can be left empty if both sides use the same path).

Node side: add `machines` to the needs in the inspector (integer, ≤ total gpu); the worker prompt automatically includes
the note "must execute via `.dshex-run`, don't use local GPUs" along with example commands.

### 11.5 GUI (done in V6)

The cluster settings dialog adds a collapsible "Remote GPU machines (Fleet over SSH)" section: fleet.enabled, placementMode, masterPort,
global pathMap, machine list (SSH/container/device auto or manual/machine-level pathMap). The cluster status dialog shows a fleet machine table.
The node inspector's needs support `machines` (hint ≤ total gpu), fleet node cards show "Remote fleet · N machines M GPUs",
and the inspector shows lease.machines/masterPort/`.dshex-run` wrapper hints. All done through the GUI, with no command line/JSON.

### 11.6 Boundaries and caveats

- **SSH keys/permissions**: the Host runs ssh with the configured keyPath; the worker inherits that SSH config/permission when calling the wrapper.
  Prepare a dedicated SSH key for experiments and restrict the remote shell, so the worker can't bypass the lease and connect to other machines directly.
- **Containers must already exist**: the Host only does `docker exec`/`podman exec`/`apptainer exec`, and doesn't pull images/start containers.
- **NFS path mapping**: if the in-container path differs from the control machine's, pathMap must be configured, otherwise the remote can't find the code.
  On a **Windows control machine** the local worktree looks like `C:\...` and must be mapped to a POSIX/NFS path inside the Linux container; otherwise the Host
  refuses to start with `fleet_path_map_required`.
- **Remote process cleanup**: lease release/timeout does not automatically kill processes already started remotely (processes started over SSH may keep running).
  Experiment scripts should trap/clean up themselves; a remote job supervisor can be added later.
- **Network**: the control machine must be able to SSH to the GPU machines; multi-machine rendezvous needs the GPU machines to reach each other (masterAddr/masterPort).
- **No project federation**: each DSH's projects/DAGs are still local storage; the remote fleet is only a GPU execution resource.
- **Real-environment verification**: local E2E used explicit fake devices to verify coordinator multi-machine allocation, leases/queue, `...dshex-run` generation,
  the worker reading the manifest, and git exclusion; real SSH/container execution must be verified in a real fleet environment (this machine has no SSH server/container orchestration).

---

## 12. Natural-language GPU node placement requests (V7)

### 12.1 Goal

Machines in a fleet may differ in GPU model, interconnect, and rack/zone. Besides the quantity request `needs:{gpu,machines}`,
a project also needs to express **a preference for "which machines it should land on"**, for example:

- "must use A100; same rack if possible; NVLink interconnect; no H100"
- "prefer 2 H100s; A100 is acceptable if unavailable, but don't span racks"
- "only run in rack-a"

V7 adds a natural-language field `placementPolicy.text` to project settings, which the Host compiles into structured rules
`placementPolicy.spec`, enforced by the coordinator during fleet allocation.

### 12.2 Compilation rules (deterministic, catalog-driven)

The compiler only matches **machine labels and GPU models that actually exist in the Fleet config** (`host/placement.js`):

| Text semantics | Structured rule | Notes |
|---|---|---|
| must/only/sole/require/only/must (and Chinese equivalents) | `require` | Hard constraint; if not met the whole request queues (no degradation) |
| prefer/if possible/ideally/prefer/ideally (and Chinese equivalents) | `prefer` (ordered) | Soft preference; picks better-matching machines in rule order |
| don't/exclude/except/exclude (and Chinese equivalents) | `excludeGpuModels` / `excludeMachineLabels` / `excludeMachineIds` | Exclusion |
| Machine label values (e.g. `rack-a`, `nvlink`, `a100`) | `machineLabels: {rack:["rack-a"]}` etc. | Case-insensitive, `key=value` allowed |
| GPU model words (A100/H100/4090…) | `gpuModels: ["a100"]` | Matches device model substrings |
| same rack | Hard: `require.colocate="rack"`; soft: `preferColocate="rack"` | Same for zone/network |
| A specific machineId | `machineIds` or `excludeMachineIds` | By registered id directly |

- **Unknown phrases** never take effect silently; warnings are returned to the UI (e.g. "could not identify a configured label/model in some clause").
- When a hard constraint can't be satisfied by the catalog (e.g. must use V100 but the fleet has no V100), the compiled result is still saved and shows
  a "will queue forever" warning; whether to clean it up is the user's call.
- Compilation is **purely local, zero-token** rule parsing; more complex semantics ("training tasks suit high-bandwidth nodes") could later add an LLM compiler,
  but structured rules are still validated by the Host/enforced by the coordinator.

### 12.3 How the coordinator enforces it

Fleet acquire requests gain `constraints`:

```json
{"require":{"machineLabels":{"gpu":["a100"]},"gpuModels":["a100"],"excludeGpuModels":[],
             "machineIds":[],"excludeMachineIds":[],"excludeMachineLabels":{},
             "colocate":null},
 "preferColocate":"rack",
 "prefer":[]}
```

Allocation flow:
1. Filter online machines: machineIds/exclude, require labels, require-excluded labels, excluded GPU models;
2. Keep only machines with enough free whole GPUs "matching the model requirement";
3. Score and sort by the `prefer` rules in order (earlier matches rank higher), then by number of free GPUs;
4. Pick M machines for a balanced allocation (base/rem), and grant the lease only if all are satisfied; otherwise the whole request queues;
5. `preferColocate` (soft same rack) first tries allocating within same-value groups, falling back to ordinary allocation on failure;
6. `require.colocate` (hard same rack) only accepts machine groups with the same label value, queueing otherwise.
7. Queue reasons are returned as `no-matching-machines` / `insufficient-matching-capacity` /
   `colocate-constraint-unsatisfiable` / `machines-exceed-gpus`, for display in the UI.

### 12.4 What the scheduler can see

The `cluster` section of the scheduler/advisor snapshot adds:
- `fleetMachines`: each fleet machine's labels, GPU model, free/total GPUs, online status;
- `placementPolicy`: the project's natural-language text, compiled summary, structured spec.

The scheduler prompt states: it still only picks node ids, and machine choice is done by the coordinator per the rules above; if there are 0 free machines matching the constraints,
prefer `starts: []` to avoid pointless queueing.

### 12.5 Fleet machine labels

Fleet machine config adds `labels` (GUI key-value pairs), for example:

```json
{"gpu":"a100","rack":"rack-a","interconnect":"nvlink","zone":"zone-1"}
```

The Host lowercases them automatically and registers them with the coordinator; both `status.fleet` and `lease.machines[].labels` carry them.
GPU models come by default from the model field of each machine's devices (auto-discovered or manually configured).

### 12.6 GUI (done in V7)

Project settings → **GPU node placement request (natural language)**:
- Enter natural language (examples provided);
- **Parse preview** calls `project.compile_placement`, showing the summary, per-clause explanation, warnings, and chips of available labels/models;
- **Save policy** writes `project.update config.placementPolicy` (the Host validates the spec); clearing is supported;
- Uncompiled/unsaved states have hints; when no fleet is configured, a hint says the policy has no effect yet.

The fleet machine editor adds label key-values; the cluster fleet table/node remote lease panel shows labels.

### 12.7 Boundaries

- The rule vocabulary comes from the actual fleet config; machines without labels can't be precisely distinguished by natural language (this goes into warnings).
- The project-level policy applies to all GPU nodes; no per-node override yet.
- When hard constraints aren't met it **only queues, never degrades** (research reproducibility first); for "best effort", use "prefer/if possible" wording.
- Local placement (single-machine mode) doesn't go through the coordinator, so the policy has no effect; only the fleet/multi-machine path uses it.
- Compilation is rule-based; complex natural language may need manual correction with structured rules (an LLM compiler and editing structured rules in the UI can be added later).

---

## 13. Node session history: reusing DSH's native Conversation / Trajectory (V8)

### 13.1 Why we no longer draw trajectories ourselves

The early Lab "node conversation" drawer just polled `/transcript` itself and rendered simple rows, lacking DSH's native capabilities:
turn/step boundaries, an interactive timeline overview, long-history paging/virtual scrolling, search/folding, categorization of tool calls and nested subtools,
a call-detail inspector (tokens/duration/input-output/images/attachments/timing), etc. Re-implementing them is hard to maintain and can't beat the native experience.

V8 switches to **opening the agent's native DSH Session view directly**, and the Lab no longer renders conversation history.

### 13.2 How it's wired

- The client injects DSH's `sessions` and `uiWorkspace` services;
- When opening a node session:
  1. Take the target Session from `node.sessionId` (falling back to `attempts[].sessionId` if absent);
  2. Write the `view` field of `localStorage['dsh.conversation.<sessionId>']` as `trajectory` or `chat`
     (keeping other keys in the JSON, such as drafts), so the native Conversation restores the matching tab;
  3. `ctx.uiWorkspace.openSession(ctx.sessions.subagentAddress?.(sessionId) ?? sessionId)`:
     either a known Session or a "persistent direct-parent subagent address" works; it switches the main panel to the native Conversation synchronously,
     and history loads inside that Session view.
- The native Conversation provides Chat and Trajectory tabs from DSH; Trajectory is DSH's default trajectory tool.
- If the Trajectory tab of `ui-trajectory` is hidden because "Show code work view" isn't enabled, native falls back to Chat;
  the Lab's "Sessions and trajectories (DSH native)" section hints to enable it in **DSH Settings → General → Show code work view**.

### 13.3 UI entry points

- **Double-click** a node card → native trajectory; "View conversation" on a completed and sealed leaf → native trajectory;
- "Continue" on an unsealed completed leaf / a running merge → the Lab's "Continue conversation" dialog (see 13.4);
- The node inspector adds **"Sessions and trajectories (DSH native)"**:
  - Session id;
  - "Open trajectory in DSH / Open conversation in DSH";
  - one row per attempt, each able to open that attempt's own Session trajectory;
  - hints about native trajectory capabilities and developer-tools.
- The Lab no longer polls `/transcript` and no longer renders its own transcript rows; the Host's `/transcript` API is kept
  for the agent tool (`transcript` action) and automation/tests.

### 13.4 Continued conversation still goes through the Lab

The native view is for **read-only history**; continuing the conversation still sends `node.message` via the Lab's "Continue conversation" dialog, so that:
- it is bound by the node's sealing/leaf/status conditions;
- when it keeps occupying project/GPU resources, the Lab runtime records the follow-up and checks lease/quota;
- the browser can't inject user messages directly into a subagent Session, bypassing the experiment state machine.

### 13.5 Boundaries

- After opening the native view the main panel leaves the Lab; return with the Lab icon on the left (native navigation is managed by DSH, see ui-workspace).
- The native Conversation's input box may be visible/editable for subagent Sessions, but the Lab's recommended path is still 13.4;
  if direct input needs to be forbidden entirely, a read-only policy could later be added on native Sessions.
- Whether the trajectory tab shows depends on DSH's developer-tools setting; the Lab doesn't change global settings and only hints the user to enable it.
- There is no automated screenshot verification in the browser; a stub harness + static audit verify the open call, view preference, attempt target and the no-transcript constraint.
