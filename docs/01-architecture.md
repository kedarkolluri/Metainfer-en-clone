# 01 · Architecture and domain model

> This doc is the MVP's "why the system is designed this way". All DSH API conclusions come from the locally installed DSH source/types (`$DSH_INSTALL/node_modules/@deepseek-ai/`),
> marked as "evidence" in the text; they must be re-checked once more with `cordis_inspect_query` at implementation time.

---

## 1. Goals and design stance

**Goal**: turn DSH into a research experiment IDE: organize experiments as a **dynamic DAG**, bind each node to a **git worktree + subagent session**,
let the **expert-panel agent** grow the DAG and the **scheduler agent** allocate resources, let the user advance with **manual (Step) / auto** mode, and keep a clear iteration history.

Four design stances:

1. **The Host is the sole authority**. DAG structure, node state, the resource ledger and Git operations are all done by the Host plugin; the Client only renders and sends "intents";
   LLM agents only produce "proposals/execution results", and every proposal must pass the Host's schema + business-rule validation before it lands. Agents cannot overstep.
2. **Git is the source of truth for history**. A node commits on completion and gets a tag on sealing; the DAG is only an index pointing at those commits. Even if plugin data is corrupted,
   the experiment history can still be audited with `git log --all --graph`.
3. **Execution is event-driven, not polled**. Subagent completion has a promise (`activation.result`) and a durable event (`turn/end`);
   auto mode is triggered by "state changes + a timer fallback", not by spinning in a busy loop.
4. **Safe by default**. Auto mode is paused by default after a restart; the auto loop has budgets and an idle circuit breaker; the subagents' approval policy is fixed at `never` (no popups, no self-escalation);
   worker resource needs are a "scheduling basis", and real resource isolation is left to v2 (GPU quotas/containers).

**Non-goals (explicitly not in the MVP)**: multiple/remote repos, multi-parent semantic merges, real GPU isolation, multi-user collaboration, an adversarial multi-agent expert panel,
drag-and-drop DAG editing, cross-process executors, per-node custom tools.

---

## 2. Core concepts

| Term | Definition |
|---|---|
| **Project** | One research effort bound to a Git repo. Has a research goal (brief), resource pools, role models, budgets, manual/auto mode |
| **Plan DAG** | A dynamic execution plan made of nodes and directed edges; edge = "whose result inspired whom" |
| **Node** | One experiment = an editable prompt + an independent worktree + a subagent session + an auditable commit |
| **Active leaf** | A node with `status=completed` and no children yet. Can be double-clicked to continue the conversation, or fanned out |
| **Sealed** | Once a node gets its first child it becomes read-only: the worktree is frozen with a tag and the session accepts no more input. **Sealing is irreversible**, but the node can still serve as a base version for more children |
| **Fan-out** | The expert panel creates 1..N successors on a completed node |
| **Advisor (expert panel)** | Global review agent that scans leaves + recent ancestors and proposes successor nodes; output is created after Host validation |
| **Scheduler** | Global resource scheduling agent that decides which `planned` nodes start within resource pools and the concurrency limit |
| **Cycle** | One orchestration step: reconcile → advisor pass → scheduler pass, recorded as one `CycleRecord` |
| **Manual Step** | One button click = run one cycle |
| **Auto** | Runs cycles repeatedly on events, bound by budgets/circuit breakers, can Stop at any time |

---

## 3. System invariants (write each as an assertion when implementing)

| # | Invariant | Enforcement point |
|---|---|---|
| **I1** | Each node has at most one active subagent session at a time (single writer) | Host state machine + per-project mutex |
| **I2** | Each node has exactly one independent git worktree; the node's worker child session must be derived from a **per-node anchor agent** (`session.header.cwd = worktreePath`), and the worker's `session.header.cwd` must equal that worktree | NodeRunner checks `child.session.header.cwd === worktreePath` after start (the sandbox boundary comes from header.cwd, not the workingDirectory projection) |
| **I3** | A node's `baseCommit` must equal the `headCommit` of its (single) parent at sealing time; the root equals the project `baseCommit` | Checked at NodeStore creation |
| **I4** | A node is sealed once it has an **approved** child: worktree tagged, commit frozen, session read-only; sealing is irreversible. **proposed (pending) children do not seal the parent**, and the parent can still continue its conversation during approval | Seal flow + UI read-only + input API check |
| **I5** | A node does one thing: the worker stops after one task round; it doesn't keep going on its own unless the user explicitly continues the conversation | worker prompt + commit at session end |
| **I6** | Only nodes with `status=completed` can be parents (not planned/running/failed/cancelled); proposed doesn't change the parent's state | advisor output validation + manual successor validation |
| **I7** | Resource conservation: sum of `needs` of running nodes ≤ resource pools; running node count ≤ `maxRunningNodes` | Host hard check, agents not trusted |
| **I8** | Same parent + same prompt (normalized hash) never creates a duplicate node (incl. proposed); advisor ≤ 3 proposals per round | Host dedup |
| **I9** | Auto mode must stay within budget, pause by default after restart, and trip the breaker on consecutive no-progress | Orchestrator |
| **I10** | A sealed node's session accepts no more messages; double-click can only view history | `sendNodeMessage` API check + UI disabled |
| **I11** | **Proposing ≠ sealing**: `proposed` nodes have no worktree/session and can be edited/approved/rejected; only on approval is the parent commit+tagged and the node moved to `planned`; rejection deletes the proposal and leaves the parent unaffected | `node.approve` / `node.reject` API checks |
| **I12** | **Human confirmation doesn't block**: the scheduler only picks from `planned`; while pending proposals exist, other running/planned nodes execute as usual | SchedulerRunner input filtering |
| **I13** | **Timeout termination is deterministic**: node timeouts are triggered by the Host's watchdog code (timer + wall-clock scan), never through any LLM/agent; termination = cancel the subagent + kill session jobs + reap OS processes + release the resource ledger, all in `finally` | Watchdog/Reaper implementation; the GC agent is not on the critical path |
| **I14** | **Termination must be verifiable**: after a kill, verify the subagent is not alive, no processes remain under the worktree, no GPU PID matches, and the resource ledger is released; verification failure → `needsAttention` + auto mode paused + UI alert | Reaper verification step; never silent on failure |
| **I15** | **The cleanup agent has no direct kill power**: the GC agent can only request cleanup through a deterministic tool provided by the Host (`lab_cleanup`), and the actual kill is still done by Host code; GC failure/timeout doesn't block resource release | Tool allow-list of the `lab-gc` preset |

> Note: "continue forking" and "freezing" in I4 don't conflict: what is frozen is the parent's **working directory and session**, not its ability to keep being referenced as a base version in the DAG.
> This is exactly the research semantics of "starting a new experiment branch from an old checkpoint".

---

## 4. Overall architecture

```
┌──────────────────────────────────────────── DSH Web GUI (browser) ────────────────────────────────────────┐
│  MetaInfer Research Lab full-screen panel (Client plugin)                                                  │
│  · DAG canvas / node inspector / chat drawer / mode switch + Step / activity log / settings               │
│  · Only renders and interacts; polls state every 1.5s and the transcript while the drawer is open; all writes are POSTed intents │
└───────────────────────────────────────┬──────────────────────────────────────────────────────────────────┘
                                        │ same-origin fetch  /api/metainfer-research-lab/*
                                        ▼
┌──────────────────────────────────────── Host plugin ctx.metainferLab ──────────────────────────────────────┐
│                                                                                                            │
│  ┌──────────────┐   ┌──────────────────┐   ┌────────────────────────┐   ┌──────────────────────────────┐  │
│  │ ProjectStore │   │  GitEngine       │   │  Orchestrator          │   │  NodeRunner                  │  │
│  │ storageDomain│   │  git worktree /  │   │  manual Step / auto    │   │  worktree + subagent lifecycle │  │
│  │ state + events│  │  commit / tag     │   │  cycle + budget + mutex│   │  done→commit→release→seal    │  │
│  └──────────────┘   └──────────────────┘   └───────────┬────────────┘   └──────────────┬───────────────┘  │
│                                                        │                               │                  │
│                       ┌────────────────────────────────┴───────────────┐               │                  │
│                       │ AdvisorRunner            SchedulerRunner      │               │                  │
│                       │ (spawn subagent, outputSchema) (spawn subagent) │               │                  │
│                       └────────────────────────────────┬───────────────┘               │                  │
│                                                        │                               │                  │
│  ┌─────────────────────────────────────────────────────┴───────────────────────────────┴───────────────┐  │
│  │ Agent hierarchy:                                                                                      │  │
│  │  · Project Controller (one root session per project, cwd=repoRoot; parent of advisor/scheduler)       │  │
│  │  · Node Anchor (one root session per node, cwd=node worktree; parent of the worker, and sender for continued conversation) │  │
│  │  · Worker / Advisor / Scheduler are all subagent activations (origin=subagent, not shown in DSH sidebar) │  │
│  └──────────────────────────────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                                            │
│  ┌───────────────┐   ┌──────────────────────┐   ┌──────────────────────┐   ┌───────────────────────────┐  │
│  │ EventBridge   │   │ SessionReader        │   │ HttpRoutes           │   │ Config (cordis.patch.yml) │  │
│  │ subagent/end, │   │ sessionQuery /       │   │ connection.fetch     │   │ 4 presets, resource defaults │  │
│  │ turn/end, ... │   │ sessions.derive      │   │ (same-origin + auth) + command dispatch │ │                │  │
│  └───────────────┘   └──────────────────────┘   └──────────────────────┘   └───────────────────────────┘  │
│                                                                                                            │
│  ┌────────────────────────────────────────────┐   ┌────────────────────────────────────────────────────┐  │
│  │ Watchdog / Reaper (pure code, deterministic) │   │ GC Runner (cleanup agent, off the critical path)    │  │
│  │ deadline scan → cancel/dispose agent tree →  │   │ one-shot spawn of lab-gc: postmortem + leftover explanation; │  │
│  │ kill jobs → reap OS processes → GPU check →  │   │ can only trigger deterministic cleanup via lab_cleanup (I15) │  │
│  │ release resources + verify; no LLM involved   │   │ failure doesn't block resource release              │  │
│  └────────────────────────────────────────────┘   └────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
                                        │                          │
                              ┌─────────▼─────────┐      ┌─────────▼──────────┐
                              │ DSH core services  │      │ User Git repo        │
                              │ agents/subagents  │      │ · worktree/node     │
                              │ storageDomain     │      │ · branch dshex/...  │
                              │ sandboxPolicy     │      │ · tag dshex/...     │
                              │ sessionQuery      │      │ · final commits      │
                              └───────────────────┘      └────────────────────┘
```

### Component responsibilities

| Component | Responsibility | Explicitly does not |
|---|---|---|
| `ProjectStore` | Persistence and in-memory indexes of projects/nodes/edges/run records/event log; per-project `revision` | Make any LLM calls |
| `GitEngine` | Repo validation, worktree add/remove/list, commit, tag, diffstat, HEAD check; the single exit for all git commands | Make business decisions |
| `Orchestrator` | State machine for manual Step / auto loop; resource ledger; budgets and circuit breakers; per-project mutex | Write node contents directly |
| `NodeRunner` | Node start→subagent→complete/fail→commit→release resources→(when needed) seal | Decide whom to start |
| `AdvisorRunner` | Build snapshot → spawn advisor subagent → validate output → create nodes | Start nodes directly |
| `SchedulerRunner` | Build snapshot → spawn scheduler subagent → validate output → start nodes | Create nodes, exceed resources |
| `Controller Agent` | One root agent per project (cwd=repoRoot), as the `parent` of advisor/scheduler; sender during cold resume | Run tasks, converse automatically |
| `Node Anchor Agent` | One root agent per node (cwd=worktree), as the worker's `parent`; guarantees the child session's sandbox boundary = that worktree; the `sendMessage` sender when continuing the conversation | Run tasks, call the LLM |
| `Watchdog / Reaper` | The sole executor of node-level hard timeouts: deadline scan, deterministic termination sequence, process/job/GPU reaping, verification and resource release | **Call any LLM**; decide the business next step |
| `GC Runner` | After termination, asynchronously spawns `lab-gc`, producing a postmortem and leftover explanation; triggers the Host's deterministic cleanup via `lab_cleanup` | Take part in timeout decisions, kill directly, block on failure |
| `WebRoutes` | REST interface + same-origin check; returns JSON | Compute |
| `Client Panel` | DAG rendering, prompt editing, Step/mode, chat drawer | Hold authoritative state |

---

## 5. Data model

DSH's `storageDomain` has only KV tables with no secondary indexes, so fields are designed to "read everything at once", and secondary views are built in memory.

### 5.1 Table structure

| Table | key | value | Notes |
|---|---|---|---|
| `projects` | `projectId` | `ProjectRecord` | Project config and Git binding |
| `nodes` | `${projectId}__${nodeId}` | `NodeRecord` | Full node record |
| `runs` | `${projectId}__${runId}` | `AgentRunRecord` | Input snapshot, output and duration of each advisor / scheduler run |
| `cycles` | `${projectId}__${cycleId}` | `CycleRecord` | Summary of each cycle (creates/starts/errors) |
| `events` | `${projectId}__${seq padded}` | `LabEvent` | Append-only event log (keeps the latest 5000 per project, deleting the oldest beyond that) |

**KV key rule**: with the `per-record` layout, keys become file names and must match `^[a-zA-Z0-9_-]+$` (no `/`),
so they are joined with `__`; aggregate views scan `entries()` by key prefix when a project opens and build in-memory indexes.

Domain: `name: 'metainfer_research_lab'` (**must match `/^[a-z][a-z0-9_]*$/`, no hyphens**), `version: 1`, `layout: 'per-record'`;
value schemas are defined with **`zod`** (the bundle declares the `zod` dependency; the `defineDomain` helper of `@deepseek-ai/dsh-storage-domain` is not used, to avoid importing DSH packages in a local bundle).
Table names are bound by the same regex (`projects`/`nodes`/`runs`/`cycles`/`events` are all valid).
Persistence location `$DSH_HOME/storages/metainfer_research_lab/...` (DSH's JSON storage backend; writes are atomic rewrites).
**No watch API**: after a write in the same process, `project.revision` is incremented, and the Client polls `revision` to decide whether to refetch; the `domain/changed` event is only for cross-plugin observation.
**Event retention**: `events` keeps only the latest 5000 per project (the UI activity stream only needs recent ones); node/run records themselves hold the full results, and history audits rely on Git, nodes and runs.

### 5.2 Type definitions (become zod schemas at implementation)

```ts
type ProjectId = string; // 'prj-xxxxxxxx'  (8-char base36)
type NodeId = string;    // 'n-0001'  (incrementing within the project, readable)
type RunId = string;     // 'run-xxxxxxxx'
type CycleId = string;   // 'cyc-xxxxxxxx'

interface ModelRef {
  provider: string;
  model: string;
  reasoningEffort?: 'minimal' | 'low' | 'medium' | 'high' | 'max' | string;
}

interface ProjectConfig {
  resourcePools: Record<string, number>;      // { gpu: 2 }; keys are arbitrary, the Host only checks sums
  maxRunningNodes: number;                     // default min(4, what the resource pools can support)
  maxNodes: number;                            // default 60
  nodeTimeoutMs: number;                       // default node hard timeout, default 10min (600000)
  maxNodeTimeoutMs: number;                    // the maximum a single node may choose, default 4h (14400000)
  timeoutSweepMs: number;                      // watchdog scan period, default 1000ms
  timeoutWarningRatio: number;                 // soft reminder threshold (e.g. 0.8 = remind the worker at 20% remaining), default 0.8
  models: { worker?: ModelRef; advisor?: ModelRef; scheduler?: ModelRef }; // profile default model when omitted
  prompts: { workerPrefix?: string; advisor?: string; scheduler?: string }; // user-overridable
  advisor: { maxProposalsPerPass: number; ancestorDepth: number;
              acceptMode: 'auto' | 'confirm'; maxPendingProposals: number }; // defaults 3 / 2 / 'auto' / 20
  auto: { maxCycles: number; maxWallClockMs: number; idleCycleLimit: number;
          debounceMs: number; cooldownMs: number };                        // defaults 50/6h/3/1500/5000
  git: { authorName: string; authorEmail: string };                        // fallback commit identity
}

interface ProjectRecord {
  id: ProjectId;
  name: string;
  brief: string;                              // research goal/hypothesis, injected into every role's prompt
  controllerSessionId: string;                // session id of the project controller root agent (persisted, for cold resume)
  repo: {
    path: string;                             // absolute repo path chosen by the user
    gitDir: string;                           // git rev-parse --git-common-dir
    baseBranch: string;
    baseCommit: string;
    worktreeRoot: string;                     // worktree root directory managed by the plugin
  };
  mode: 'manual' | 'auto';                    // persisted "user choice"; doesn't mean auto is currently running
  config: ProjectConfig;
  counters: { nextNodeSeq: number; nodes: number; cycles: number; eventSeq: number };
  revision: number;
  createdAt: number; updatedAt: number;
}

interface NodeRecord {
  id: NodeId;
  projectId: ProjectId;
  title: string;                              // ≤ 80 chars
  prompt: string;                             // task prompt, editable before execution
  successCriteria?: string;                   // completion criteria (injected into the worker prompt and used to check the report)
  status: 'proposed' | 'planned' | 'running' | 'completed' | 'failed' | 'cancelled';
  parentId: NodeId | null;                    // single parent in MVP; type leaves room to become string[]
  proposal?: {                                // only present with acceptMode='confirm'
    runId: RunId;                             // the advisor run that produced it
    rationale?: string;
    expectedInfoGain?: string;
    createdAt: number;
  };
  approvedAt?: number;                        // time of proposed → planned
  createdBy: 'user' | 'advisor' | 'seed';
  createdByRunId?: RunId;
  needs: Record<string, number>;              // { gpu: 1 }
  timeboxMs: number;                          // hard timeout for one execution of this node (project default 10min; changeable at creation)
  termination?: {                             // deterministic termination record after timeout/cancel (written only by the Host)
    kind: 'timeout' | 'cancel' | 'failure';
    requestedAt: number;
    killedAt?: number;
    killedPids?: number[];
    killedJobs?: string[];
    gpuFreed?: boolean;
    verifiedClean: boolean;                   // whether "no leftover processes/GPU" was verified after termination
    leftover?: string[];                      // clues for the GC agent / a human when cleanup fails
    gcRunId?: RunId;                          // run record of the cleanup agent
  };
  git: {
    branch: string;                           // dshex/<projectId>/<nodeId>
    worktreePath: string;                     // <worktreeRoot>/<projectId>/<nodeId>
    baseCommit: string;
    headCommit?: string;                      // last successful commit
    tag?: string;                             // tag created at sealing
    lastCommitAt?: number;
  };
  sessionId?: string;                         // worker subagent session id (the node conversation/transcript comes from it)
  anchorSessionId?: string;                   // session id of the per-node anchor root agent (the worker's parent)
  report?: NodeReport;                        // worker structured report (first run)
  reportText?: string;                        // last final reply (fallback/later rounds)
  error?: { message: string; at: number; stage: 'start' | 'run' | 'commit' | 'seal' | 'timeout' };
  review?: { reviewedAt: number; reviewedHeadCommit?: string; runId: RunId;
             decision: 'proposed' | 'none' }; // whether the expert panel has reviewed this version
  followUps?: Array<{ at: number; user: string; assistant: string; headCommit?: string }>;
  resourcesHeld?: Record<string, number>;     // held while running
  timestamps: { createdAt: number; startedAt?: number; completedAt?: number;
                sealedAt?: number; lastActivityAt?: number };
}

interface NodeReport {                        // the worker's structured_output
  summary: string;
  changes: string[];
  metrics: Array<{ name: string; value: string; unit?: string }>;
  reproduce: string[];
  success: boolean;
  blockers: string[];
  next: string[];
  risks: string[];
}

interface AgentRunRecord {
  id: RunId; projectId: ProjectId; cycleId: CycleId;
  role: 'advisor' | 'scheduler' | 'gc';   // gc = the cleanup agent after a timeout
  sessionId: string;
  model: ModelRef;
  status: 'running' | 'completed' | 'failed';
  inputDigest: string;                        // snapshot hash, for dedup and audit
  inputSnapshot?: unknown;                    // MVP stores only a digest; the full snapshot goes into events
  output?: unknown;                           // structured output before validation
  createdNodeIds?: NodeId[];
  startedNodeIds?: NodeId[];
  rejected?: Array<{ item: unknown; reason: string }>;
  stopReason?: string;                        // completed|error|max-tokens|refusal|aborted
  error?: string;
  startedAt: number; endedAt?: number;
}

interface CycleRecord {
  id: CycleId; projectId: ProjectId;
  trigger: 'manual' | 'auto-start' | 'node-end' | 'timer' | 'mode-switch';
  startedAt: number; endedAt?: number;
  advisorRunId?: RunId; schedulerRunId?: RunId;
  createdNodeIds: NodeId[]; startedNodeIds: NodeId[];
  skipped: Array<{ stage: 'reconcile' | 'advisor' | 'scheduler'; reason: string }>;
  errors: string[];
}

interface LabEvent {
  seq: number; projectId: ProjectId; at: number;
  type: 'project/created' | 'project/config' | 'mode/changed' | 'auto/started' | 'auto/stopped'
      | 'auto/paused' | 'node/created' | 'node/edited' | 'node/started' | 'node/resumed'
      | 'node/committed' | 'node/completed' | 'node/failed' | 'node/cancelled'
      | 'node/sealed' | 'advisor/started' | 'advisor/finished'
      | 'scheduler/started' | 'scheduler/finished' | 'cycle/started' | 'cycle/finished'
      | 'git/error' | 'project/deleted';
  nodeId?: NodeId; runId?: RunId; cycleId?: CycleId;
  data?: unknown;
}
```

### 5.3 Derived views (in memory, not persisted)

- `childrenOf(nodeId)`: indexed by `parentId` → decides `sealed` (number of **approved** children > 0; the first sealing is recorded in `timestamps.sealedAt`).
- `pendingProposals`: nodes with `status=proposed` (awaiting human confirmation, take no resources, don't seal the parent, have no worktree).
- `activeLeaves`: `status=completed && children.length===0` (children counts only planned and later states).
- `actionableLeaves`: nodes in activeLeaves with `review?.reviewedHeadCommit !== headCommit`;
  if the leaf already has `pendingProposals`, it is not reviewed again until the proposals are approved/rejected (avoids flooding proposals).
- `heldResources`: sum of `resourcesHeld` over all `status=running` nodes.
- `freeResources`: `resourcePools - heldResources`.
- `schedulable`: nodes with `status=planned` (**proposed don't take part in scheduling**).

---

## 6. Node lifecycle

```mermaid
stateDiagram-v2
    [*] --> planned: project root node / created manually by the user\n(advisor proposals with acceptMode='auto' also go straight to planned)
    [*] --> proposed: expert panel proposal with acceptMode='confirm'
    proposed --> planned: user approves\n→ commit+tag seals the parent → enters scheduling
    proposed --> [*]: user rejects and deletes the proposal\n(parent unaffected)
    proposed --> proposed: edit prompt/resources/completion criteria
    planned --> running: scheduler allows & resource check passes\n(create worktree + create node anchor + spawn worker)
    planned --> cancelled: user cancels
    running --> completed: activation.result succeeds\n→ auto commit → release resources
    running --> failed: stopReason != completed / execution error / timeout\n→ best-effort commit → release resources
    running --> cancelled: user interrupts / cancels\n→ interrupt → best-effort commit
    failed --> planned: failed at start (no session created yet) → retry
    failed --> running: has a session → retry/continue conversation (unsealed leaves only)
    completed --> running: user double-clicks to continue the conversation (unsealed leaves only)
    completed --> completed: gets a child → sealed (read-only + tag)
    completed --> cancelled: user discards (when it has no children)
    failed --> cancelled: user discards
    cancelled --> [*]
```

| Transition | Trigger | Guard | Side effects (in order) |
|---|---|---|---|
| `→ proposed` | advisor proposal with `acceptMode='confirm'` | parent `completed`; node count ≤ maxNodes; `(parent,promptHash)` not duplicated (incl. proposed); `timeboxMs` ∈ [1min, maxNodeTimeoutMs] | Write the proposed node (with `proposal.runId/rationale` and `timeboxMs`, default the project's `nodeTimeoutMs`); pre-allocate `anchorSessionId`/worker `sessionId`; **no commit, no tag, no parent sealing**; write `review`; event |
| `proposed → planned` (approve) | User clicks "Approve" | parent still `completed` (if running, reject with a retry-later hint); resource keys valid | ① commit the parent's leftover changes and take the current `headCommit` (if it differs from proposal time, update the child's baseCommit and mark "baseline updated" in the UI); ② write the node as planned; ③ parent's first approved child → seal (tag + sealedAt + release anchor); ④ event |
| `proposed → deleted` (reject) | User clicks "Reject" | — | Delete the proposal record (no worktree/session, no side effects); parent stays unsealed and conversable; event `node/rejected` |
| `→ planned` (auto mode) | Project init / advisor proposal with `acceptMode='auto'` / user manually adds a successor | parent `completed`; baseCommit=parent headCommit; node count ≤ maxNodes; `(parent,promptHash)` not duplicated; `timeboxMs` ∈ [1min, maxNodeTimeoutMs] | ① commit the parent's leftover changes and take headCommit; ② pre-allocate `anchorSessionId` and worker `sessionId` (for crash recovery); ③ write the child (with `timeboxMs`, default 10min); ④ if the parent has its first child → seal the parent (tag + `sealedAt` + release anchor); event |
| `planned → running` | Scheduler decision / user "Start now" | Enough resources; concurrency not full; worktree creatable; controller alive | Reserve resources; create worktree; **create the node anchor agent** (root, `meta.cwd=worktreePath`, session hidden); pre-allocate the worker `childId` and spawn (parent=anchor, `cwd=worktreePath`); record `sessionId`/`anchorSessionId`; check `child.session.header.cwd === worktreePath`; event; start the timeout timer |
| `running → completed` | `activation.result.stopReason==='completed'` and structured valid (or text fallback) | Branch/HEAD checks pass | commit (only if dirty); record headCommit/report/reportText; release resources; dispose activation; event; notify the auto loop |
| `running → failed` | stopReason not completed / exception / **timeout (L2 watchdog triggers deterministic termination, see §9.1)** | — | Timeout: cancel/dispose the agent tree → kill jobs → reap worktree processes → GPU verification → best-effort commit → release resources → record `termination` + `error.stage='timeout'` → optional async GC agent; ordinary exception: interrupt (if not a natural end), best-effort commit, record error, release resources, dispose activation; event |
| `completed → running` (continue conversation) | User sends a message in the drawer | No **approved** children (unsealed); resources can be reserved again | Reserve resources; make sure the anchor is live (resume if needed); `subagents.sendMessage(anchor.agent, node.sessionId, ...)` (**the message does not require structured_output**); wait for the session's `turn/end` (only `reason.kind==='completed'` counts); event |
| `completed/failed → completed` (conversation ends) | The continued-conversation turn ends successfully | — | commit; update headCommit/reportText/followUps; release resources; clear review (the new version can be reviewed again); event |
| `completed → sealed` | The first **approved** child is created successfully | Parent not running | Sealing: `git tag dshex/...` + `sealedAt` + dispose leftover activation/anchor; reconcile redoes it after a crash |
| `failed → planned` (retry after start failure) | User clicks "Retry" and the node has no `sessionId` | Unsealed; worktree reusable/rebuildable | Clean up leftovers of the failed worktree/anchor; back to planned; event |
| `planned/running/failed → cancelled` | User cancels | — | Interrupt/release; best-effort commit; dispose anchor; event |

**Sealing order (the only version)**: commit the parent's leftover changes → create the child record → only after the child is persisted, seal (tag + `sealedAt` + release anchor).
If a crash happens between "child written" and "sealing done", reconcile derives sealed from "has children" and adds the tag; tag creation is idempotent.
**Sealing is derived + materialized as a double safeguard**: `sealed` is derived from children, and `sealedAt/tag` are the materializing actions; after a crash reconcile adds the tag.

**Non-blocking semantics of the human-confirmation tier (`acceptMode='confirm'`)**:
- proposed nodes have no worktree/session, take no resources, and don't appear in the scheduler's candidate set;
- other approved/running nodes are completely unaffected by the pending queue (I12);
- only on user approval is "commit parent → seal parent → move to planned" executed, and the node can be scheduled in the next cycle;
- user rejection = delete the proposal; the parent stays unsealed and conversable;
- the parent can still continue its conversation during the proposal: approval recomputes `baseCommit` (the parent's current headCommit). If the parent was sealed by another approval meanwhile, use the sealing commit; if the parent is running, approval is rejected with a retry-later hint.
- When "only proposed remain, no running/planned", auto mode enters the `waitingConfirmation` state rather than spinning or misjudging noProgress; it continues automatically after approve/reject.

---

## 7. Git version binding strategy

### 7.1 Repo binding and validation (at project creation; the project can't be created on failure)

```bash
git -C <repoPath> rev-parse --show-toplevel          # must succeed; gives the real repo root (the user may pick a subdirectory)
git -C <repoRoot> rev-parse --is-bare-repository     # must be false
git -C <repoRoot> rev-parse --git-common-dir         # record gitDir
git -C <repoRoot> rev-parse <baseBranch>             # must resolve to a commit
git -C <repoRoot> status --porcelain                 # only warns "the main worktree has uncommitted changes", doesn't block
```

After validation, `baseCommit` is fixed, and every node in the project evolves forward from this DAG base version, unaffected by later changes in the main worktree.

### 7.2 Node worktrees / branches / tags

| Item | Value | Notes |
|---|---|---|
| worktree root | `<DSH_HOME>/metainfer-research-lab/worktrees/<projectId>/` | Outside the repo, so it doesn't pollute the user's working tree; can be overridden in project config |
| worktree path | `<root>/<nodeId>` | e.g. `~/.dsh/metainfer-research-lab/worktrees/prj-8f3a2c1d/n-0007` |
| branch | `dshex/<projectId>/<nodeId>` | Branched from `baseCommit`, `git worktree add -b` |
| tag | `dshex/<projectId>/<nodeId>` | Put on `headCommit` at sealing, pointing at "the final version of this experiment" |

### 7.3 Command list (all via `GitEngine`, executed with `ctx.subprocess.spawn`)

| When | Command | On failure |
|---|---|---|
| Create worktree | `git -C <repoRoot> worktree add -b <branch> <wtPath> <baseCommit>` | Node failed (stage=start); if the worktree/branch already exists, validate then reuse (crash recovery) |
| After each completion/continued conversation | `git -C <wtPath> add -A`; if dirty `git -C <wtPath> commit -m "dshex(<nodeId>): <title>"` | commit failure → node failed (stage=commit), worktree kept for retry |
| Read HEAD | `git -C <wtPath> rev-parse HEAD` | Failure → node failed |
| Check | `git -C <wtPath> rev-parse --abbrev-ref HEAD` must equal the node branch | Mismatch → node failed (worker broke the rules, see §9) |
| Seal | `git -C <repoRoot> tag -f <tag> <headCommit>` | Failure → record `git/error`, retried at next reconcile |
| Summary | `git -C <wtPath> show --stat --oneline HEAD`, `git -C <wtPath> rev-list --count <base>..HEAD` | Failure degrades to an empty summary |
| Cleanup (user-initiated) | `git -C <repoRoot> worktree remove --force <wtPath>`; `git -C <repoRoot> branch -D <branch>` | Tags and commit history kept |

**Why not use DSH's built-in `ctx.worktrees.create`**: it requires an `Agent` and, after creating, calls
`ctx.workingDirectory.set(agent, path)` to **move the caller session's cwd** (the design intent is "switch to the new worktree within the current session"),
and it only has create, no commit/remove/list. For a DAG that "creates multiple worktrees in one fan-out" the semantics are the opposite.
Evidence: `README.md` and `lib/index.js:357` of `@deepseek-ai/dsh-experimental-worktree`.
So the worktree lifecycle is managed by the plugin's `GitEngine` itself with `ctx.subprocess.spawn` (the plugin runs in the Host process and is not bound by the session sandbox).

**Why each node needs an anchor agent**: DSH's sandbox boundary comes from the **session header's cwd** (`sandboxPolicy.resolve` uses `session.header.cwd`),
and when `startActivation` creates a child session, header.cwd is inherited from the parent header (`childSessionMeta`: `cwd: parentHeader.cwd`);
`request.cwd` only changes the workingDirectory projection, not the header. If the worker hung directly under the project controller (cwd=repoRoot),
its writable boundary would be repoRoot rather than the worktree. So NodeRunner first creates a **root anchor agent with cwd=worktree**
and hangs the worker under it: child header.cwd = anchor header.cwd = worktree, and only then does the sandbox boundary equal the node's worktree.
The anchor doesn't call the LLM and only holds an empty session; both it and the worker child session carry `origin:'subagent'`, are not shown in DSH's sidebar, and are accessed only through the MetaInfer Research Lab panel.

**Commit identity fallback**: if the user's repo has no `user.name/user.email` configured, use
`git -c user.name=<config.git.authorName> -c user.email=<config.git.authorEmail> commit ...` so the flow doesn't get stuck.

### 7.4 How the history path stays "clearly visible"

1. **DAG**: parent-child relations = the experiment's evolution path (branch/merge points are visually forks).
2. **Git**: one `dshex/...` branch per node and one tag per sealing point; `git log --all --graph --decorate` shows the experiment tree directly.
3. **Run records**: each node's report, commit, the expert panel's review inputs/outputs, scheduling decisions, and each cycle's summary.
4. **Event stream**: the `LabEvent` append-only log, replayed chronologically by the UI's "Activity log".

The four can locate each other: tag → nodeId → DAG node → session conversation → run record.

---

## 8. Storage, concurrency and crash recovery

- **Persistence**: `ctx.storageDomain.open({ name:'metainfer_research_lab', version:1, layout:'per-record',
  tables:{ projects:{valueSchema:…}, nodes:{valueSchema:…}, runs:…, cycles:…, events:… } })`,
  opened once in the plugin's `apply` (domains are process-unique by name and can't be opened twice), and `close()`d on dispose.
  Value schemas are written with `zod` (the bundle declares the `zod` dependency; **do not** import the `defineDomain` helper of `@deepseek-ai/dsh-storage-domain`:
  the local bundle is a link install, and importing DSH packages can't be resolved on the Node side).
- **Memory**: `Map<ProjectId, ProjectRuntime>`, holding project, nodes, runs, cycles, `controllerHandle`, a per-node `anchorHandle`,
  in-flight activation handles, auto state, and the mutex. The project list page only loads projects; the other tables load lazily when a project opens.
- **Concurrency**: one **async mutex** per project (serializing all writes). `startNode` does "validate → reserve resources → persist running" inside the lock,
  then spawns outside the lock (avoiding long transactions). The completion callback re-takes the lock to update state.
- **Cycle mutual exclusion**: at most one cycle per project at a time; a manual Step colliding with an in-progress cycle returns `{busy:true}`, and the UI says try later.
- **Crash recovery** (at plugin load):
  1. Auto mode always enters the **paused** state (even if `project.mode==='auto'`), and the UI shows "click to continue".
  2. Nodes with `status=running`: the Host process restarted, so the child session can't still be alive → read the **`reason` of the child session's last `turn/end`**:
     only with `reason.kind==='completed'` try to commit and mark `completed`; `interrupted/aborted/error/max-tokens` or no turn/end
     → mark `failed` (`error.stage='run'`, message "Host restarted, run interrupted"), release resources.
  3. Parents with children but missing `sealedAt`: add commit + tag + mark sealed.
  4. AgentRunRecords with `status=running` (an advisor/scheduler running at unload): mark `failed`, reason "Host restarted".
  5. All failed/cancelled nodes keep their worktrees for manual inspection or retry.
  6. controller / anchor session ids are persisted (`ProjectRecord.controllerSessionId`, `NodeRecord.anchorSessionId`),
     and are cold-resumed with `agents.resume({ resumeSessionId })` when needed; worker child sessions likewise (`node.sessionId`).
- **Plugin unload/reload**: on `ctx.effect` cleanup, in order `abort` the project lifetime (aborting in-flight activations/LLM calls),
  `dispose()` all controlled activations and controller/anchor handles, clear all timers; node state is not rewritten proactively (left to reconcile at the next load).
  HMR reload doesn't kill subagent processes (same process), so abort + dispose must guarantee no orphan sessions are left.

---

## 9. Security, permissions and resources

| Topic | Design |
|---|---|
| **Approval** | DSH automatically fixes subagents at `approvalPolicy='never'` (`dsh-subagent/lib/index.js:403-431`), so they never pop approvals and can't self-escalate; operations that need approval simply fail, and the worker must write them into the report. So every worker prompt requires "when permissions are insufficient, record blockers and finish; don't keep retrying" |
| **File boundary** | The worker's sandbox boundary = its session header.cwd; to make the boundary equal the node worktree, NodeRunner uses a **per-node anchor agent** (`meta.cwd=worktreePath`) as the worker's parent (details in §7.3 and the §10 mapping). After start it asserts `child.session.header.cwd === worktreePath`. At project creation, check the deployment's default mode: `ctx.sandboxPolicy.defaultMode !== 'read-only'`, otherwise refuse to start nodes and point to the config |
| **Delegation boundary** | The worker preset has no delegation tool rows (`subagent`/`subagent_fork`/`workflow`/team), and the activation is a direct service call (not via a delegation tool); the worker gets no team/workflow tools and can't escalate from inside the session (subagent approval fixed at `never`) |
| **Git write permission** | Only the plugin process runs git (commit/tag/create worktree); workers are explicitly forbidden from running git write commands; the Host checks the branch name on completion and judges violations failed |
| **Sealing entry** | All node-related sessions (controller/anchor/worker) carry `origin:'subagent'`, are not shown in DSH's sidebar, and users can only access them through the MetaInfer Research Lab panel; both the panel and the Host API reject input to sealed nodes. Residual risk: if DSH provides another entry that opens child sessions directly, the panel could still be bypassed (M4 adds a `session/event` listener alert as a fallback) |
| **Resources** | MVP's `needs` is a **scheduling basis**, not hard isolation: GPU quota relies on the scheduler + Host ledger to guarantee "no over-allocation"; real GPU memory isolation and containerization are left to v2. Project config tells the user explicitly "if nodes would contend for the same GPU, set the pool to 1" |
| **Credentials** | No repo credentials are stored; git uses the user's local config; network access is governed by DSH's web/bash permissions |
| **Same-origin check** | Data routes go through `ctx.connection.fetch.register`, which itself sits behind the Connection auth fence (reachable only by the owner Peer; untrusted principals always get 403). If switching to bare `ctx.webServer.register` routes, you must call `ctx.connection.requestRejection(req)` yourself |

---

## 9.1 Deterministic timeouts, process reaping and the cleanup agent (GC)

> Requirement: **timeout kills must be deterministic and must not be decided by an agent**; after an agent hangs it must always be possible to clean it up completely.
> This design implements "killing" as a pure-code path in the Host (Watchdog + Reaper), and the LLM only does the cleanup **after the kill** (GC agent).

### Why the plugin needs its own timeout layer

DSH's existing mechanisms are all at the "single tool call" or "cooperative cancellation" level, not enough to contain a hung node:

| Existing mechanism | Limitation |
|---|---|
| `timeoutMs` of `dsh-tool-bash` | Only bounds a single command; with `promoteOnTimeout=true` it becomes a background job that keeps running (needs `ctx.jobs.kill` to finish off) |
| `agent.cancel()` / `activation.dispose()` | Cooperative: cancels the current turn/tool, but **OS processes the worker detached**, background tasks and GPU usage aren't reaped automatically |
| `subagent.interrupt()` / `drainChildren()` | Only manages the agent tree, not OS processes or GPU |
| Process restart | In-process agents disappear with the process, but orphan processes may remain |

So a **node-level hard timeout** is needed: deterministic, verifiable, independent of model behaviour.

### Three timeout layers

| Layer | Executor | Default | Purpose |
|---|---|---|---|
| L1 tool level | DSH bash tool | per-command timeout | Prevents a single command from blocking forever |
| **L2 node level (authoritative)** | **Host Watchdog (pure code)** | **10 minutes**, changeable at node creation (max `maxNodeTimeoutMs`, default 4h) | Enters the deterministic termination sequence immediately on time, without asking any agent |
| L3 host level (ops, v2) | External supervisor | — | When the Host event loop hangs entirely, an external process restarts the Host (only reserved in this design) |

**Determinism boundary**: L2 is implemented in the Host process with "a registry + per-second wall-clock scan", not relying only on `setTimeout` (timers can be delayed by a busy event loop, and the scan catches up);
if the Host event loop itself hangs completely, the only reliable answer is the L3 external supervisor (listed explicitly as a v2/ops limitation, not pretended to be solved in the MVP).

### Watchdog data structure and scanning

```ts
// In-memory state (one entry per running node; registered when a running node starts, removed on finish/failure)
interface DeadlineEntry {
  projectId: ProjectId;
  nodeId: NodeId;
  sessionId: SessionId;        // worker subagent
  anchorSessionId: SessionId;  // used for drain/dispose
  deadlineAt: number;          // startedAt + node.timeboxMs
  warnedAt?: number;           // whether the soft reminder was sent
  phase: 'running' | 'terminating';
}

// Every timeoutSweepMs (default 1s):
//   1) for nodes with deadlineAt - now <= timeboxMs * (1 - warningRatio) not yet reminded: send the soft reminder
//   2) for running nodes with deadlineAt <= now: atomically phase -> 'terminating' and start the termination sequence
//   3) for nodes in phase='terminating' beyond reaperDeadline: take the failure fallback (needsAttention)
```

**Soft reminder (deterministic, not an agent)**: at 20% of the time remaining (configurable), the Host uses the agent handle to `steer`/`inject` a system message into the worker session:
"X of the time budget left, wrap up and write the current results into the report"; it's only a hint, and the hard kill still happens on time.

### Termination sequence (L2's deterministic kill, in order, each step with a time cap)

```
T0  deadline reached, phase='terminating', write node.termination.requestedAt, event node/terminating
1) Cancel the agent tree (≤10s)
   - childAgent.cancel({ kind: 'parent' });            // dsh-agent Agent.cancel
   - activation.dispose() (raced against a timeout; dispose waits for subtree quiescence)
   - ctx.subagents.interrupt(sessionId, authority); then drainChildren/drainDescendants (bounded)
2) Kill the session's jobs (≤10s)
   - ctx.jobs.list(sessionId) → for each live job ctx.jobs.kill(id, sessionId, 'node timeout')
3) Kill OS processes (≤15s; Linux primary, macOS best-effort)
   - Scan all PIDs whose /proc/<pid>/cwd (readlink) falls under node.worktreePath
   - Note: this /proc scan is the Linux main path; macOS/Windows have no equivalent interface and rely on DSH session jobs to terminate the process tree,
     and the termination record notes `reaperSupported`/`reaperNote` rather than falsely claiming a scan.
   - SIGTERM first, 3s grace; if still alive → SIGKILL; poll kill(pid,0) until ESRCH to verify
   - Also terminate "the git/tool child process handles spawned by this plugin itself" (independent of the agent)
4) GPU reaping verification (≤10s, when nvidia-smi is available)
   - `nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader`
   - If the PID ∈ the set killed in step 3 → it exited with the process; if still occupying, SIGKILL again and re-check
   - When a PID can't be attributed to this node, record leftover and don't kill other processes by mistake
5) Release the resource ledger + wrap up the worktree (≤20s)
   - Release resourcesHeld (guaranteed in finally)
   - Best-effort commit of partial changes in the working directory (with a git timeout; failure is only recorded)
   - dispose the anchor handle; node status='failed', error.stage='timeout'
6) Verify (≤5s)
   - `verifiedClean = no live PIDs + no jobs of this session + no matching GPU PIDs + resourcesHeld released`
   - On failure: write termination.leftover, mark the project needsAttention, pause auto mode, red UI alert
7) Events + notify advisor/auto (the node can be reviewed by the expert panel whether or not verification passed)
```

**Key guarantee**: step 5's resource release is in `finally`, so even if an earlier step hangs, the ledger doesn't leak;
all kills are executed by Host code, and no agent (including GC) takes part in deciding "whether to kill, which to kill".

### Cleanup agent (`lab-gc`): only does what comes "after the kill"

After the termination sequence completes, the Host **asynchronously** spawns a one-shot GC agent (blocking none of the flows below):

- Input: node info, timebox, termination record, the reaper's PID/job/GPU report, a summary of the worker's last conversation/logs;
- Tools: read-only fs (read/glob/grep) + the **`lab_cleanup` tool** (deterministic cleanup actions implemented by the Host: e.g. rescanning worktree processes,
  cleaning temp directories, requesting GPU release; GC can only "trigger", and the actual kill is still executed by Host code; see I15);
- Output: a structured postmortem (`cause`, `leftovers`, `suggestedNextSteps`), written into the run matching `node.termination.gcRunId`;
- If GC finds leftovers the reaper didn't cover, it calls `lab_cleanup` to trigger a deterministic cleanup and re-verify; GC failure/timeout is not retried and doesn't block recording the node failure.

**Why GC isn't the one that kills timed-out tasks**: LLM calls can hang, hallucinate, or be injected; timeouts are a hard boundary of resource governance and must be pure code.
GC's value is in "explaining the cause of death + cleaning up the semantic-level mess + advising the expert panel", not the kill itself.

### Choosing a per-node timebox

- Project default `nodeTimeoutMs = 10min` (most experiment steps should finish quickly);
- **Execution time selectable at node creation**: users can pick 5/10/30/60/custom minutes when manually adding successors/editing proposed;
  the advisor's proposal schema adds `timeboxMinutes`, validated by the Host to be within `[1, maxNodeTimeoutMs/60000]`;
- Upper limit `maxNodeTimeoutMs = 4h` (configurable); the node records `timeboxMs`, and retries reset a new deadline;
- In the state machine `running → failed(stage='timeout')`, the expert-panel snapshot carries "timeout + partial report + reaper report", and the advisor decides:
  split the task / retry with a longer timebox / take another route / abandon the branch.

### Crash recovery and re-entry

- At plugin load, scan all `status=running` nodes: if `startedAt + timeboxMs <= now` → **run the same termination sequence immediately** (the agent is gone, so do process/job/GPU reaping directly);
- otherwise re-register the deadline and keep monitoring;
- The termination sequence itself is idempotent: repeated triggers reuse the existing `termination` record and don't spawn GC again.

### Reusability (suggested contribution to DSH)

This "deadline registry + deterministic termination sequence + verifiable reaping" could be extracted into a generic DSH Host service
(e.g. `ctx.termination.arm(owner, deadline, handler)`) for any long-running capability to reuse.
The MVP implements it first as `Watchdog`/`Reaper` components inside the plugin, with a neutral interface design, so it can be upstreamed or split into a separate package later.

---

## 10. Mapping to DSH extension points (implementation basis)

| Need | DSH mechanism | Evidence / notes |
|---|---|---|
| Node = subagent session | `ctx.subagents.startActivation({ provider:'spawn', delivery:'caller', signal, childId?, request:{ parent: nodeAnchorAgent, cwd: worktreePath, prompt, agentPreset:'lab-worker', agentOptions, outputSchema } })` → `{ childId, messageId?, result, dispose }` | `dsh-subagent/lib/types/types.d.ts`; `startChild` in `dsh-workflow-ptc/lib/index.js` is the closest example. **Don't pass `maxDepth`**: child depth=parent+1, and passing 0 throws `SubagentDepthError` immediately; recursion is already prevented by the preset having no delegation tools |
| Node sandbox boundary (anchor) | `ctx.agents.create({ sessionId: anchorSessionId, meta:{ cwd: worktreePath, origin:'subagent' }, setup: agentCtx => ctx.agentPresets.mount(agentCtx,'lab-controller') })`, then use it as the worker's `parent`; after start assert `child.session.header.cwd === worktreePath` | The sandbox uses `session.header.cwd` as the boundary (`dsh-sandbox-policy/lib/index.js`), and a subagent child session's header.cwd inherits from the parent (`childSessionMeta` in `dsh-subagent/lib/index.js`), while `request.cwd` only changes the workingDirectory projection; **this is why this design must introduce the anchor** |
| Completion signal | `await activation.result` → `{ output, structured?, diagnostic?, stopReason }`; the `subagent/end` event only has `stopReason/lastAssistantMessage`, **no structured**, for observation only | Don't poll `agent/status`; the completion signal for a continued conversation is `turn/end` in `session/event` (only `reason.kind==='completed'` counts) |
| Project controller / node anchor (parent agents) | Project level: `agents.create({ sessionId: project.controllerSessionId, meta:{ cwd: repoRoot, origin:'subagent' }, setup: mount('lab-controller') })`, as the parent of advisor/scheduler; node level: the anchor of `NodeRecord.anchorSessionId` as the worker's parent. Both can be cold-resumed with `agents.resume({ resumeSessionId })` | `composeAgent` in `dsh-api-session-controller/lib/index.js` is the example; `meta.agentPreset` is only metadata, **you must mount explicitly in setup** |
| Continue conversation | `ctx.subagents.sendMessage(nodeAnchorAgent, node.sessionId, content, { signal })` (adjacent parent↔child only; child sessions may be cold or resident) | The sender must be a live agent, hence the node anchor; a cold-resumed continued conversation **does not** re-attach `structured_output`, so the Host updates reportText from the last assistant text |
| Role isolation (persona/tools) | A bundle patch array inserts a separate `presets.patch.yml` with 4 `@deepseek-ai/dsh-agent-preset` rows (`lab-worker`/`lab-advisor`/`lab-scheduler`/`lab-controller`), whose `config.plugins` lists the persona and tool sub-rows; selected via `startActivation.request.agentPreset` | The `dsh.bundle.patch` array in `dsh-web-app/package.json` is the example; `dsh-web-app/presets/standard.patch.yml` is the preset template; presets can't declare models, models go through `agentOptions` |
| Structured output | `startActivation.request.outputSchema` (ObjectJsonSchema) → the subagent gets a `structured_output` tool, and `result.structured` is the validated value. The schema must stay within the subset DSH supports (`type/properties/required/additionalProperties(boolean)/items/enum/const/oneOf/description/title/default/examples`; `additionalProperties` cannot be a schema) | `assertObjectJsonSchema` in `dsh-tools/lib/index.js`; when invalid, `startActivation` throws `UNSUPPORTED_SCHEMA` immediately, so a fallback parse is needed |
| Human-confirmation tier | `advisor.acceptMode='confirm'`: advisor proposals are written as `proposed` nodes (no worktree/session); after user approval the Host runs "commit parent → tag/seal → move to planned", and rejection deletes the proposal. The scheduler only reads `planned`, so pending items don't block other nodes | 01 §6 "Human-confirmation tier"; commands `node.approve` / `node.reject`; auto mode has a `waitingConfirmation` state |
| **Deterministic timeout termination** | `childAgent.cancel({kind:'parent'})` + `activation.dispose()` (bounded) + `ctx.subagents.interrupt/drainChildren` + `ctx.jobs.list(sessionId)`/`ctx.jobs.kill(...)` + OS process reaping (read `/proc/<pid>/cwd` to match the worktree, SIGTERM→SIGKILL) + `nvidia-smi` GPU verification; resource release in `finally` | `Agent.cancel` of `dsh-agent`, `interrupt/drainChildren` of `dsh-subagent`, `list/kill` of `dsh-jobs`; Linux main path, macOS best-effort; see 01 §9.1 |
| **GC cleanup agent** | After termination, spawn `lab-gc` asynchronously (one-shot), read-only tools + `lab_cleanup` (Host deterministic cleanup action) → structured postmortem; does not block resource release | preset `lab-gc`; the actual kill of `lab_cleanup` still goes through Reaper code (I15) |
| Model selection | Pass `agentOptions:{provider,model,reasoningEffort}` on each activation; default `ctx.agentDefaultModel.currentSelection()` | `dsh-agent` types; models can be configured per role |
| State persistence | `ctx.storageDomain.open({ name:'metainfer_research_lab', version:1, layout:'per-record', tables:{...} })` + `KvTable.get/put/delete/update/entries`; value schemas with `zod`; no watch, poll with `project.revision` | `dsh-storage-domain`, `dsh-storage-json`; lands in `$DSH_HOME/storages/metainfer_research_lab/`; per-record keys must match `^[a-zA-Z0-9_-]+$` (joined with `__`) |
| UI data channel | Host `ctx.connection.fetch.register({ path:'/api/metainfer-research-lab/...', methods:['GET','POST'], requestBody:'buffered', fetch:(request)=>Promise<Response> })`; routes sit behind Connection's auth fence (reachable only by the owner Peer, 403 for others); Client uses same-origin `fetch` | More reliable than `@Remote`/typert: those need descriptors generated at DSH build time, not applicable to local bundles. Routes are **exact paths** (GET/HEAD/POST), so use a few routes + `POST /commands` dispatch |
| Full-screen panel | The Client plugin registers the `metainfer-research-lab` key in `main` (keyed slot, central panel) and an icon entry in `sidebar.panellist` | Exact registration signatures in doc 03; the Client is declared via the `dsh.client` field |
| Session history | `ctx.sessionQuery.readSession(id)` / `readSurface(id)` (cold read, incl. finished sessions); `ctx.sessions.get(id)?.deriveMessages()` (live read) | `dsh-session-query` README; the UI drawer renders from this |
| Concurrency capacity | `maxActiveSubagents` is the capacity **per activation tree** (default 8). In this design workers each hang under a node anchor and advisor/scheduler under the project controller, so it's usually not a bottleneck; the real concurrency limits are `maxRunningNodes` and the resource pools | `dsh-subagent/README.md`; adjustable in Settings → Subagent |
| Sandbox | `ctx.sandboxPolicy.resolve({ session })` uses the **session header.cwd** as the `workspace-write` boundary (not the workingDirectory projection); the deployment default mode must be `workspace-write`. Nodes use a per-node anchor so the worker's header.cwd = worktree | `dsh-sandbox-policy/lib/index.js`; local deployment defaults to `workspace-write` |

---

## 11. Alternatives and trade-offs (why not use existing mechanisms)

| Existing mechanism | Why not | How this design differs |
|---|---|---|
| DSH `workflow` tool (scripted fan-out) | A one-shot JS script that vanishes when done; no persistent DAG, no human mid-course intervention, no resource scheduler, no worktree version binding | Persistent DAG + per-node Git versions + human Step/continued conversation |
| DSH Agent Teams (`spawn_teammate` + task board) | Aimed at "collaborating to finish one task"; the task board doesn't express experiment versions; no worktrees, no resource pools | Task = experiment node, naturally carrying a commit and sealing |
| DSH schedule (reminders/timed tasks) | Just reminders, no DAG semantics or execution orchestration | The auto loop has its own state machine, budgets and circuit breakers |
| Forking sessions directly | Fork copies the conversation context and shares the same working directory, so experiments can't run in parallel | Independent worktree + fresh context per node (spawn) |
| Pure external scripts calling the DSH CLI | Can't reuse Web GUI extension points; high integration cost for sessions/approval/sandbox | As a native DSH plugin, UI and service live in the same process |

**Core trade-off**: structure (DAG/resources/versions) is guaranteed by deterministic Host code, and the LLM is only responsible for "what to do next" and "what to run first".
This hands the hardest-to-automate part of research (judgment and decisions) to agents, and the most error-prone part (state, concurrency, versions) to code.

---

## 12. Deferred designs (v2 roadmap, not affecting MVP data structures)

1. **Multi-parent merges + branch merging (inevitable direction)**: nodes become `parentIds: string[]`. The Host creates an integration worktree:
   using the "first parent"'s commit as the base, merge the other parents' `dshex/...` branches in (`git merge --no-ff` / cherry-pick), with layered conflict handling:
   - **v2.0 (human in the loop)**: the merge node is bound to an **interactive merge agent session**: it scouts conflicts and proposes a merge plan,
     and the user confirms the choices in the conversation; the Host only runs the merge commands the user confirmed, then commits it as the merge node. The UI supports "double-click the merge node to continue the conversation".
   - v2.1: routine conflicts (e.g. lockfiles, formatting) are resolved automatically by the merge agent; semantic conflicts still go to human review.
   - Data structure: `parentIds[]` + `mergeInfo { baseParent, mergedParents[], strategy }`; the DAG layout supports merge points.
2. **Adversarial multi-agent expert panel + heterogeneous models**: `advisor.reviewers: [{ lens, model, weight }]`; the Host spawns N reviewers in parallel
   (methodology / feasibility / novelty / reproducibility perspectives, etc.), and **each reviewer can specify a different provider/model** to avoid a single model's blind spots;
   aggregation stage: `aggregation='meta'` (run one more meta-reviewer) or `'host'` (dedup by `(parentId, promptHash)` + sort by weight).
   The output schema is fully compatible with the single advisor; `acceptMode='confirm'` can be reused directly on the aggregated result.
3. **Real resource isolation**: hard GPU checks with `nvidia-smi`/cgroup; containerized workers; per-node resource-time billing.
4. **Per-node tools/environments**: each node declares an environment (conda env, dataset mounts, image), prepared by the Host before start.
5. **Cost budgets**: count token spend from session logs, with limits per project/auto loop.
6. **DAG editing**: drag to create edges, rename nodes, batch fan-out.
7. **Multiple repos/remote push**: push branches/tags to the remote after experiments complete, enabling PR-style review.
8. **Host-level external supervisor**: the L2 watchdog is inside the Host process; if the Host event loop hangs entirely, external process monitoring is needed
   (heartbeat file/Unix socket + restart the Host after a timeout). The MVP explicitly doesn't solve this and lists it as ops-layer v2;
   it's also suggested to extract §9.1's deterministic termination sequence into a generic DSH `ctx.termination` service.

---

## Appendix: revision record after independent review (2026-10-23, DSH 0.2.1-rc.2)

| Original design | Source-level problem | Revision |
|---|---|---|
| Worker hangs directly under the project controller, `request.cwd=worktree` | The child session's header.cwd inherits from the parent (`childSessionMeta`), and the sandbox uses `session.header.cwd` rather than the workingDirectory projection → the writable boundary is actually repoRoot, and the worktree ends up not writable | Introduce a **per-node anchor agent** (root, cwd=worktree) as the worker's parent; after start assert `child.session.header.cwd === worktreePath` |
| Activation passes `maxDepth: 0` | Child depth = parent+1, 0 → `SubagentDepthError`, every activation fails | Remove `maxDepth`; recursion is prevented by "the preset has no delegation tools" |
| nodes/runs/events keys use `<projectId>/<id>` | per-record keys must match `^[a-zA-Z0-9_-]+$`, and `/` is rejected | Changed to `${projectId}__${id}` |
| Storage domain name `research-lab` | `UNIT_NAME_RE = ^[a-z][a-z0-9_]*$`, hyphens are illegal | Changed to `metainfer_research_lab` |
| advisor `needs` uses a map + an `additionalProperties` schema | The DSH schema subset requires `additionalProperties` to be a boolean | Changed to an array `[{key, amount}]` |
| "`subagent/end` contains the structured output" | The event only has runId/stopReason/lastAssistantMessage | Completion relies on `activation.result.structured`; the event is observation only |
| Controller session id not persisted | Cold resume/`sendMessage` need the exact live parent session id | `ProjectRecord.controllerSessionId`, `NodeRecord.anchorSessionId`, `node.sessionId` all pre-allocated and persisted |
| Follow-ups also require `structured_output` | Cold resume doesn't re-attach the structured runtime, so follow-ups don't have the tool | Follow-ups use a plain-text template, and the Host updates `reportText` from the last assistant text |
| Crash recovery treats any `turn/end` as success | `TurnEndReason` has interrupted/aborted/error/max-tokens | Only `reason.kind === 'completed'` counts |
| Host only declares `inject:['connection']` | Also depends on storageDomain/agents/agentPresets/subagents/sessionQuery/sessions/sandboxPolicy/agentDefaultModel/subprocess | Complete the inject list |
| GET and POST registered separately on the same exact path | Exact Fetch routes are deduplicated by path, so the second registration is rejected | Register once with `methods:['GET','POST']` |
| Nodes lack a `successCriteria` field | Used by prompts/UI/advisor schema but not stored in the record | `NodeRecord.successCriteria?: string` |
| `node.remove` can delete the only child | Would break "sealed is derived from children" | MVP removes the "remove node" operation; cancelled is kept read-only |
| `node.retry` always sends a follow-up | Start-stage failures have no `sessionId` | Branch: no session → rerun via `failed→planned`; with session → follow-up |
| Two contradictory sealing orders | "seal first then write child" vs "write child first then seal" | Unified: commit parent → write child → seal (tag idempotent, reconcile redoes it) |
| Auto mode gets triggered by changes the cycle itself produced | Self-excitation/idle spinning | Events carry `cycleId` (null for external), in-cycle events ignored; the end of a cycle explicitly calls `maybeScheduleNext()` |
| Events grow unbounded | Opening a project with per-record loads everything | Keep the latest 5000 per project, delete old events (node/run records still keep results) |
| "Host has zero dependencies" conflicts with zod | storageDomain's valueSchema needs zod | The bundle declares the `zod` dependency; run `pnpm install` before a local link install; don't import DSH packages |

---

# Appendix: M3–V2 implementation additions (2026-10-23)

## Data model additions

- NodeRecord: `kind?: 'merge'`, `parentIds?: string[]` (merge nodes have 2–4 parents, `parentId` still kept as the first parent),
  `merge?: { primaryParentId, parentIds, state: 'pending'|'conflict'|'clean'|'committed', conflictFiles, prepared, committedAt, headCommit }`,
  `proposal?: { runId, rationale, expectedInfoGain, createdAt }` (confirm-mode proposed),
  `review?: { reviewedAt, reviewedHeadCommit, runId, decision }`, `usage?: aggregated TokenUsage`,
  `lastReport?` (latest assistant text of an interactive merge), `approvedAt?`, `followUps[]`.
- ProjectRecord: `mode: 'manual'|'auto'`; config additions
  `advisor{acceptMode,maxProposalsPerPass,ancestorDepth,maxPendingProposals,reviewers[]}`,
  `auto{maxCycles,maxWallClockMs,idleCycleLimit,debounceMs,cooldownMs,maxTokens}`,
  `models{worker,advisor,scheduler,controller,merge}`, `prompts{workerPrefix,advisor,scheduler}`, `git{authorName,authorEmail,remote}`.
- New tables: `runs` (advisor/scheduler/gc role runs, with lens/panelSize/usage/output/rejected/inputSnapshot),
  `cycles` (Step/auto loop records: trigger, created/started, skipped, errors, advisorRunIds/schedulerRunId).

## Role and flow additions

- **advisor panel**: when `reviewers[]` is non-empty, run several `lab-advisor`s in parallel (different lenses/models), aggregated and deduplicated by the Host;
  a single advisor is the default. With `acceptMode='confirm'`, proposed nodes are created first.
- **merge nodes**: the Host pre-merges into the worktree with `git merge --no-ff --no-commit`; on conflict, the interactive `lab-merge` agent
  (no structured_output, doesn't complete on its own); after human confirmation, `node.finish_merge` validates and stages resolved files and commits the merge commit.
- **auto controller**: scans auto projects every 2s, budget/pause conditions (maxCycles/maxWallClock/maxNodes/noProgress/idle/errors/maxTokens/awaitingConfirmation/hostRestarted),
  woken after approve/reject/retry; `waiting` does not block running/approved nodes.
- **GC**: async `lab-gc` postmortem after deterministic termination (takes no part in kills/resource release).
- **rebuild/reconcile**: at plugin load, stale running nodes are marked failed(restart).

## API additions (Host, all registered via `connection.fetch`, HTTP 200 envelope)

`GET /runs?projectId&runId`; commands: `project.step`, `project.delete`, `project.push`, `project.update` (config merge),
`node.start/cancel/retry/message/successor/merge/finish_merge/approve/reject`, `auto.start/stop/resume`.
The agent tool `metainfer_lab` exposes the same set of actions (incl. state/transcript/runs/merge/push).

## Known boundaries

- Interactive merge conflict resolution is done by an agent + human confirmation; a step-by-step strategy for multiple conflicted files and automatic rerere are left to V2.x.
- Real GPU isolation/containers, DAG drag-and-drop layout and multiple repos are still later roadmap items; the token budget is based on usage reported by DSH (no fallback estimation when usage is absent).
