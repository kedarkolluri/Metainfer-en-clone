# 02 · Agent design and orchestration

> Division of labour among the five agent types: **worker** executes nodes, **advisor (expert panel)** grows the DAG, **scheduler** allocates resources,
> **GC (cleanup)** does postmortems/cleanup requests after deterministic termination, and **controller** acts as the project-level parent; in addition each node has a
> **node anchor** (root agent, cwd=worktree) that is not an LLM role; it only solves the sandbox boundary and the `sendMessage` sender problem
> (see 01 §7.3). All task agents run through DSH's subagent mechanism as "one-shot activation + structured output".

---

## 1. Role overview

| Role | preset id | When created | Lifecycle | Tools | Output |
|---|---|---|---|---|---|
| **worker** | `lab-worker` | When a node is scheduled to start / the user continues the conversation | One task round per activation; disposed on completion; later conversation is cold-resumed | coding tools (bash/fs/fs-search/todo/web) + compaction; **no** delegation, no ask-user | First run: `NodeReport` (structured_output); follow-up: plain text |
| **advisor** | `lab-advisor` | Each cycle's advisor pass | Spawned once, disposed after the result is read | No file/command tools (the snapshot provides the information), only the auto-injected `structured_output` | `AdvisorOutput` |
| **scheduler** | `lab-scheduler` | Each cycle's scheduler pass | Spawned once, disposed after the result is read | No tools, only `structured_output` | `SchedulerOutput` |
| **controller** | `lab-controller` | Root session created at project creation, resumed on demand | Project lifecycle | None | Produces no task output; project-level parent (parent of advisor/scheduler, sender for cold resume) |
| **GC cleanup** | `lab-gc` | After a node is deterministically terminated (timeout/cancel/abnormal cleanup) | Spawned once, async, does not block resource release | read-only fs + `lab_cleanup` (Host deterministic cleanup tool, visible only to GC) | `GCOutput` (postmortem) |
| **node anchor** (not an LLM role) | `lab-controller` | Root session created when the node starts, resumed on demand | Node lifecycle (seal/dispose) | None | Does not call the LLM; acts as the worker's parent and the sender for continued conversation; provides the sandbox boundary `header.cwd=worktree` |

Design points:

- **Model**: presets cannot declare a model (DSH presets only compose plugin rows), so each role's model is passed at activation via
  `request.agentOptions = { provider, model, reasoningEffort }`; when the project config has none, use
  `ctx.agentDefaultModel.currentSelection()`.
- **Why advisor / scheduler use one-shot activation instead of resident sessions**: both are stateless "snapshot in → decision out" functions;
  one-shot activation isolates context naturally, can enforce structure with `outputSchema`, and is discarded on failure; tokens don't accumulate over iterations.
- **Why the controller and node anchor must exist**: `ctx.subagents.startActivation` requires a live `Agent` as the `parent`;
  later `sendMessage` also requires a live `Agent` as the sender, and only adjacent parent↔child is allowed. The Host plugin itself is not an agent,
  and DSH's sandbox boundary comes from the parent session's `header.cwd`, so two layers are needed:
  the project controller (cwd=repoRoot, parent of advisor/scheduler) and a per-node node anchor (cwd=worktree, parent of the worker).
  The anchor does not call the LLM; it only holds an empty session (`origin:'subagent'`, not shown in DSH's sidebar).

---

## 2. Four presets (declared in the bundle patch)

They live in a separate `presets.patch.yml`, referenced by the `dsh.bundle.patch` array in `package.json`:

```json
{ "dsh": { "bundle": { "patch": ["./cordis.patch.yml", "./presets.patch.yml"] } } }
```

> Basis: `dsh.bundle.patch` accepts a string or an array of strings, and `@deepseek-ai/dsh-web-app` uses an array to add
> `presets/standard.patch.yml` and 3 other preset files to the profile together (see `dsh.bundle.patch` in its `package.json`).
> The plugin rows of a preset reference packages shipped with DSH (persona/tool-*/compaction), so the local bundle needn't declare those dependencies.

They appear in the agent preset picker with the description "used automatically by MetaInfer Research Lab",
and a high `order` value puts them last. **The entries in 2.1 / 2.2 below are finally merged into the same `insert:` list (the same `presets.patch.yml`).**

### 2.1 `lab-worker`

```yaml
- insert:
    - id: preset-lab-worker
      name: '@deepseek-ai/dsh-agent-preset'
      config:
        id: lab-worker
        name: MetaInfer Research Lab Worker
        description: Created automatically by MetaInfer Research Lab: runs a single experiment node. Do not select manually.
        order: 90
        plugins:
          - id: persona
            name: '@deepseek-ai/dsh-persona'
            config:
              prefix: |
                You are the experiment-execution agent of MetaInfer Research Lab. You execute exactly one
                experiment node inside an isolated git worktree, then stop. You do not plan the
                research roadmap, you do not start other experiments, and you never ask the user
                questions. Your final action must be calling structured_output with the report.
              suffix: ''
          - id: agent-instructions        # read AGENTS.md in the worktree and follow repo conventions
            name: '@deepseek-ai/dsh-agent-instructions'
            config: { maxBytes: 65536 }
          - id: time-context
            name: '@deepseek-ai/dsh-time-context'
          - id: tool-bash
            name: '@deepseek-ai/dsh-tool-bash'
            disabled: !!js process.platform === 'win32'
          - id: tool-pwsh
            name: '@deepseek-ai/dsh-tool-pwsh'
            disabled: !!js process.platform !== 'win32'
          - id: tool-fs
            name: '@deepseek-ai/dsh-tool-fs'
          - id: tool-fs-search
            name: '@deepseek-ai/dsh-tool-fs-search'
            config: { sampleOverCapGlobResults: false }
          - id: tool-todo
            name: '@deepseek-ai/dsh-tool-todo'
          - id: tool-web                    # research experiments often need to look things up; can be turned off per project (v2)
            name: '@deepseek-ai/dsh-tool-web'
            config: { fetch: true, searchTimeoutMs: 60000 }
          - id: compaction
            name: cordis:group
            group: true
            isolate: { compaction: true, toolResultPruner: true }   # same as the shipped standard preset
            config:
              - id: compaction-basic
                name: '@deepseek-ai/dsh-compaction-basic'
              - id: tool-result-pruner
                name: '@deepseek-ai/dsh-compaction-tool-result-pruner'
                config: { thresholdChars: 8192, headChars: 4096, tailChars: 1024 }
```

**Deliberately excluded**: the delegation group (`subagent`/`subagent_fork`/`workflow`), `ask_user_question`, plan-mode, goal/schedule/jobs/skill/present.
Recursive delegation is prevented simply by "the preset has no delegation tool rows"; **do not pass `maxDepth` to the activation**:
the child depth is always parent depth+1, and passing `0` makes every activation throw `SubagentDepthError` (`resolveChildDepth` in `dsh-subagent/lib/index.js`).
`structured_output` is attached to the child session automatically by DSH's subagent layer (`dsh-subagent/lib/types/structured.d.ts`), so it need not be declared in the preset.

### 2.2 `lab-advisor` / `lab-scheduler` / `lab-controller`

```yaml
- insert:
    - id: preset-lab-advisor
      name: '@deepseek-ai/dsh-agent-preset'
      config:
        id: lab-advisor
        name: MetaInfer Research Lab Advisor
        description: Created automatically by MetaInfer Research Lab: reviews experiment results and proposes successor nodes. Do not select manually.
        order: 91
        plugins:
          - id: persona
            name: '@deepseek-ai/dsh-persona'
            config:
              prefix: |
                You are the review board (advisor) of MetaInfer Research Lab. You never write code and
                never run experiments. You read a snapshot of the experiment DAG, judge the
                results, and submit zero to three successor experiment nodes. Your entire answer
                is submitted through structured_output.
              suffix: ''
              includeRuntimeContext: false

    - id: preset-lab-scheduler
      name: '@deepseek-ai/dsh-agent-preset'
      config:
        id: lab-scheduler
        name: MetaInfer Research Lab Scheduler
        description: Created automatically by MetaInfer Research Lab: decides which pending nodes to start under resource constraints. Do not select manually.
        order: 92
        plugins:
          - id: persona
            name: '@deepseek-ai/dsh-persona'
            config:
              prefix: |
                You are the resource scheduler of MetaInfer Research Lab. You never write code and never
                run experiments. Given the resource pools and the current DAG state, you choose
                which planned nodes may start now. Your entire answer is submitted through
                structured_output.
              suffix: ''
              includeRuntimeContext: false

    - id: preset-lab-controller
      name: '@deepseek-ai/dsh-agent-preset'
      config:
        id: lab-controller
        name: MetaInfer Research Lab Controller
        description: Controller session for each MetaInfer Research Lab project; does not run tasks directly.
        order: 93
        plugins:
          - id: persona
            name: '@deepseek-ai/dsh-persona'
            config:
              prefix: |
                This session is the controller root of a MetaInfer Research Lab project. It only hosts the
                project's experiment sub-sessions; it does not execute experiments itself. Use the
                MetaInfer Research Lab panel in the sidebar to drive the project.
              suffix: ''
              complete: true
              includeRuntimeContext: false

    - id: preset-lab-gc
      name: '@deepseek-ai/dsh-agent-preset'
      config:
        id: lab-gc
        name: MetaInfer Research Lab GC
        description: Created automatically by MetaInfer Research Lab: cleanup and retrospective after deterministic termination. Do not select manually.
        order: 94
        plugins:
          - id: persona
            name: '@deepseek-ai/dsh-persona'
            config:
              prefix: |
                You are the post-mortem and cleanup agent (GC) of MetaInfer Research Lab. A node's
                deterministic watchdog has already killed its agent tree and OS processes; your job
                is to explain what happened, verify leftovers, request deterministic cleanup if
                needed, and produce a concise postmortem. You never decide whether to kill anything:
                the Host does that deterministically. You may only request cleanup through the
                lab_cleanup tool, which the Host executes as code.
              suffix: ''
              includeRuntimeContext: false
          - id: tool-fs
            name: '@deepseek-ai/dsh-tool-fs'
            config: { write: false, edit: false }
          - id: tool-fs-search
            name: '@deepseek-ai/dsh-tool-fs-search'
```

> Note: **do not use `complete: true` for `lab-worker`**. `complete: true` makes the persona the only prompt section,
> suppressing even tool-use instructions and structured-output instructions. advisor/scheduler have no tools (apart from the auto-injected `structured_output`),
> so `includeRuntimeContext: false` is enough to reduce noise; enabling `complete` is not recommended either (it suppresses the structured_output hint).

---

## 3. Prompts

### 3.1 worker: activation prompt template (assembled by the Host; the node prompt is one section of it)

```text
# Project
Name: {project.name}
Research goal / brief:
{project.brief}

# Your node
Node: {node.id} — {node.title}
Parent node: {parentTitle or "project base"}
Base commit: {node.git.baseCommit}
Working directory: {node.git.worktreePath}   (this is your git worktree; work only inside it)

# Task (the experiment to perform)
{node.prompt}

# Success criteria
{successCriteria or "The task's code/data/artifacts are written into the working directory and are reproducible."}

# Context from ancestor experiments (read-only reference)
{ancestor summaries: title, report.summary, key metrics, commit, ≤600 chars each}

# Constraints
- Resources requested for this node: {needs as "gpu=1" or "none"}. Do not launch work beyond these.
- Time box: {timeboxMinutes} minutes (`{timeboxMs}` ms). This is a HARD deadline enforced by the
  lab's deterministic watchdog: when it fires, your agent tree and processes are killed, so plan to
  finish well within it and submit the report early rather than risk being cut off. If the task
  clearly cannot finish in time, do the smallest useful slice and report it.
- Do NOT run git write commands (commit/checkout/branch/tag/worktree/push). Versioning is
  handled automatically by the lab after your turn.
- Do NOT delegate to sub-agents or ask the user anything; delegation is disabled and questions
  will not be answered.
- Operations requiring approval are rejected automatically; if you hit one, record it in blockers
  and finish the rest of the task.
- Do exactly this node. Ideas for follow-up experiments go into `next`, not into this run.

# Finish
Call structured_output exactly once with the report schema. After that your run ends.
```

> **Only the first activation requires `structured_output`**. The user's later "continue conversation" uses the same cold-resumed session,
> and cold resume does not re-attach `structured_output` (the descriptor doesn't include it), so the follow-up message template **must not** ask for the structured tool;
> instead the worker summarizes in text, and the Host updates `reportText`/`followUps` from the last assistant message (see §4.2).

**Follow-up message template (assembled by the Host when continuing the conversation)**:

```text
Additional instruction for node {node.id} "{title}":
{userText}

Work only inside the current worktree, do not run git write commands, and finish with a short
plain-text summary of what changed and what you observed. Do not call structured_output.
```

### 3.2 worker report schema (`outputSchema`)

```json
{
  "type": "object",
  "properties": {
    "summary":      { "type": "string", "description": "3-6 sentences: what you did and what you concluded." },
    "changes":      { "type": "array", "items": { "type": "string" }, "description": "Files/directories created or modified." },
    "metrics":      { "type": "array", "items": {
                        "type": "object",
                        "properties": {
                          "name":  { "type": "string" },
                          "value": { "type": "string" },
                          "unit":  { "type": "string" }
                        },
                        "required": ["name", "value"],
                        "additionalProperties": false } },
    "reproduce":    { "type": "array", "items": { "type": "string" }, "description": "Exact commands to reproduce." },
    "success":      { "type": "boolean" },
    "blockers":     { "type": "array", "items": { "type": "string" } },
    "next":         { "type": "array", "items": { "type": "string" }, "description": "0-3 suggested follow-up experiments." },
    "risks":        { "type": "array", "items": { "type": "string" } }
  },
  "required": ["summary", "changes", "metrics", "reproduce", "success", "blockers", "next", "risks"],
  "additionalProperties": false
}
```

> The schema must stay within the subset supported by DSH's `assertObjectJsonSchema` (see the note at the end of §3.3); this schema only uses
> `type/properties/required/items/additionalProperties:false/description`, so it is valid.
> `outputSchema` is validated at `startActivation`; an invalid one throws `UNSUPPORTED_SCHEMA` immediately rather than degrading silently.

Host fallback: if `structured` is missing but `stopReason==='completed'`, use the last assistant text as `reportText`,
and mark the node `completed` with `report=null` (UI hint "report not structured"); the advisor snapshot uses `reportText` instead.

### 3.3 advisor: activation prompt template

```text
# Role
You are the review board of MetaInfer Research Lab. Read the snapshot below and decide the next
experiment steps. You cannot run anything; your proposals are validated and executed by the lab.

# Rules
1. Only propose successors for parents in `candidateParents` (id present). A parent must be a
   completed experiment; branching from an earlier ancestor is allowed (it creates a new
   experiment branch from that frozen commit).
2. At most {maxProposals} proposals. Prefer 1; propose 2-3 only when they are genuinely
   informative alternatives (different hypotheses, not duplicates).
3. Each proposal must be self-contained: a fresh execution agent with no prior context must be
   able to do it from `prompt` + the project brief + ancestor summaries.
4. `needs` is an array of `{key, amount}` objects; `key` must be a resource key listed in
   `resources.pools`, and no node may exceed the pool size. Omit `needs` (or use `[]`) when the
   node needs no special resource.
5. Do not duplicate an existing node or a recent proposal (see `recentProposals`).
6. If the results are inconclusive and need a human decision, set `needUserDecision: true` and
   explain in `note`; you may still return proposals.
7. If no further experiments are worthwhile, return `proposals: []` and explain why.
8. Your entire answer must be submitted via structured_output.
9. A node may be in `failed` with `error.stage='timeout'`: the deterministic watchdog killed it.
   Treat this as information (scope too large / wrong approach / resource contention). You may
   propose a successor on the same parent (e.g. split into smaller nodes, or retry with a larger
   `timeboxMinutes` when justified), or abandon that branch. Never propose "run longer" without a
   concrete reason.

# Snapshot
{snapshot JSON}
```

**Advisor snapshot** (built by the Host, injected after truncation):

```jsonc
{
  "project": { "name": "...", "brief": "..." },
  "budget": { "nodesUsed": 7, "maxNodes": 60, "cyclesRun": 12 },
  "candidateParents": [
    { "id": "n-0007", "title": "...", "kind": "leaf", "headCommit": "3f2a1b0",
      "prompt": "…≤800 chars", "report": { "summary": "…≤600 chars", "metrics": ["val_loss=0.84"],
        "success": true, "next": ["…"] },
      "needs": { "gpu": 1 }, "children": 0, "reviewedHeadCommit": null },
    { "id": "n-0005", "title": "...", "kind": "ancestor", "headCommit": "…", "report": {…} }
  ],
  "running": [ { "id": "n-0008", "title": "...", "elapsedMs": 360000, "needs": { "gpu": 1 } } ],
  "failed":  [ { "id": "n-0006", "title": "...", "error": "…", "errorStage": "timeout",
                 "timeboxMinutes": 10, "termination": { "killedPids": [1234], "gpuFreed": true,
                 "verifiedClean": true, "postmortem": "…≤400 chars" } } ],
  "resources": { "pools": { "gpu": 2 }, "free": { "gpu": 1 }, "maxRunningNodes": 4 },
  "pendingProposals": [
    { "parentId": "n-0007", "nodeId": "n-0012", "title": "...", "promptHash": "…",
      "createdAt": 0, "ageMs": 3600000 }
  ],
  "recentProposals": [ { "parentId": "n-0007", "title": "...", "promptHash": "…" } ]
}
```

When building the snapshot, the Host excludes "leaves that already have pending proposals" from the leaves in `candidateParents`,
and lists them in `pendingProposals`, telling the advisor not to propose again (a human may handle them much later).

**Advisor output schema**:

```json
{
  "type": "object",
  "properties": {
    "analysis": { "type": "string", "description": "Assessment of the current experimental state." },
    "proposals": { "type": "array", "items": {
      "type": "object",
      "properties": {
        "parentId":        { "type": "string" },
        "title":           { "type": "string" },
        "prompt":          { "type": "string" },
        "needs":           { "type": "array", "items": {
                             "type": "object",
                             "properties": {
                               "key":    { "type": "string" },
                               "amount": { "type": "integer" }
                             },
                             "required": ["key", "amount"],
                             "additionalProperties": false } },
        "successCriteria": { "type": "string" },
        "timeboxMinutes":  { "type": "integer", "description": "Hard execution deadline for the new node; default 10, max from project config." },
        "rationale":       { "type": "string" },
        "expectedInfoGain":{ "type": "string" }
      },
      "required": ["parentId", "title", "prompt", "rationale"],
      "additionalProperties": false } },
    "needUserDecision": { "type": "boolean" },
    "note": { "type": "string" }
  },
  "required": ["analysis", "proposals", "needUserDecision"],
  "additionalProperties": false
}
```

> **Schema subset constraint**: `outputSchema` first goes through DSH's `assertObjectJsonSchema`, which only accepts
> `type/properties/required/additionalProperties/items/enum/const/oneOf` + the annotations `description/title/default/examples`;
> `additionalProperties` must be a **boolean**, not a schema object (which is why `needs` is an array rather than a map).
> Violations throw `UNSUPPORTED_SCHEMA` immediately at `startActivation`.

### 3.4 scheduler: activation prompt template

```text
# Role
You are the resource scheduler of MetaInfer Research Lab. Decide which planned nodes may start now.
You cannot create or modify nodes; the lab enforces the resource limits after your answer.

# Rules
1. Only choose nodeIds from `planned`. Never choose running/completed/failed nodes.
2. The sum of chosen `needs` plus `resources.held` must stay within `resources.pools`;
   the number of running plus chosen nodes must not exceed `maxRunningNodes`.
3. Array order is priority. Prefer experiments that are cheap, high-information, or unblock
   later work; with a scarce resource, prefer the highest-value node.
4. It is valid to start nothing (`starts: []`), e.g. when planned nodes are low value or the
   scheduler wants to wait for a running result.
5. Your entire answer must be submitted via structured_output.

# Snapshot
{snapshot JSON}
```

**Scheduler snapshot**:

```jsonc
{
  "project": { "name": "...", "brief": "..." },
  "resources": {
    "pools": { "gpu": 2 }, "held": { "gpu": 1 }, "free": { "gpu": 1 },
    "maxRunningNodes": 4, "runningCount": 1
  },
  "running": [ { "id": "n-0008", "title": "...", "needs": { "gpu": 1 }, "elapsedMs": 360000 } ],
  "planned": [ { "id": "n-0009", "title": "...", "promptExcerpt": "…≤400 chars",
                 "needs": { "gpu": 1 }, "parentTitle": "...", "createdAt": 0 } ]
}
```

**Scheduler output schema**:

```json
{
  "type": "object",
  "properties": {
    "analysis": { "type": "string" },
    "starts": { "type": "array", "items": {
      "type": "object",
      "properties": {
        "nodeId": { "type": "string" },
        "reason": { "type": "string" }
      },
      "required": ["nodeId", "reason"],
      "additionalProperties": false } },
    "note": { "type": "string" }
  },
  "required": ["analysis", "starts"],
  "additionalProperties": false
}
```

### 3.5 GC (cleanup) agent: `lab-gc`

**Trigger**: after a node is deterministically terminated (timeout / cancel / abnormal), the Host spawns it **asynchronously**, without blocking resource release or later cycles.
**Input**: node info, `timeboxMs`, the `termination` record (killedPids/killedJobs/gpuFreed/verifiedClean/leftover),
the reaper report, a summary of the worker's last few messages/logs, and project and parent-node summaries.
**Tools**: read-only fs (read/glob/grep) + `lab_cleanup` (a deterministic cleanup tool implemented by the Host; GC can only trigger it, not run kills directly).
**Constraints**: GC cannot decide "whether to kill, when to kill"; cannot change node state; failures/timeouts are not retried and block nothing.
**Implementation**: GC is spawned once with the controller as parent (cwd=repoRoot); in `agent/created` the Host uses the pre-allocated childId to
register the `lab_cleanup` tool in that GC child session's agent scope (other roles can't see the tool).

```text
# Role
You are the GC agent of MetaInfer Research Lab. The deterministic watchdog has already killed the
node "{nodeId}" at its deadline ({timeboxMinutes} min). You cannot see or control the live processes.
Read the post-termination report below, inspect the worktree read-only, and produce a postmortem.

# Rules
1. Explain the likely cause: task too large, wrong approach, resource contention, tool hang, or an
   environment issue (use the reaper report: killed PIDs, jobs, GPU state).
2. Verify leftovers from the report. If something is still leaked, call lab_cleanup with the exact
   target; the Host executes the cleanup deterministically and returns the resulting state.
3. Recommend one of: retry / split_into_smaller_nodes / extend_timebox / abandon_branch / none.
4. Keep it short and factual; do not speculate beyond evidence.
5. Submit your answer via structured_output.
```

**GC output schema**:

```json
{
  "type": "object",
  "properties": {
    "cause": { "type": "string" },
    "leftovers": { "type": "array", "items": { "type": "string" } },
    "cleanupRequested": { "type": "boolean" },
    "recommendation": { "type": "string",
      "enum": ["retry", "split_into_smaller_nodes", "extend_timebox", "abandon_branch", "none"] },
    "summary": { "type": "string" }
  },
  "required": ["cause", "leftovers", "cleanupRequested", "recommendation", "summary"],
  "additionalProperties": false
}
```

GC's postmortem is written into the run matching `node.termination.gcRunId`, and appears in the next advisor snapshot as
`failed[].termination.postmortem`; **it only affects the expert panel's decision input, not the resource ledger or the termination result**.

---

## 4. Invocation (Host-side pseudocode)

### 4.1 controller / node anchor / role activation

```ts
// 1) At project creation: the project controller (root, cwd=repoRoot, parent of advisor/scheduler)
const controllerSessionId = `session-${randomUUID()}`;    // SessionId is a compile-time brand, just a string at runtime
const controller = await ctx.agents.create({
  sessionId: controllerSessionId as SessionId,
  meta: { cwd: project.repo.path, origin: 'subagent', agentPreset: 'lab-controller' },
  agentOptions: ctx.agentDefaultModel.currentSelection(),  // the controller runs no tasks, so the deployment default model is fine
  setup: async (agentCtx) => { await ctx.agentPresets.mount(agentCtx, 'lab-controller'); },
});

// 2) At node start: the node anchor (root, cwd=worktree, parent of the worker; does not call the LLM)
const anchorSessionId = node.anchorSessionId;             // pre-allocated and persisted at node creation
const anchor = await ctx.agents.create({
  sessionId: anchorSessionId as SessionId,
  meta: { cwd: node.git.worktreePath, origin: 'subagent', agentPreset: 'lab-controller' },
  agentOptions: ctx.agentDefaultModel.currentSelection(),
  setup: async (agentCtx) => { await ctx.agentPresets.mount(agentCtx, 'lab-controller'); },
});

// 3) Role activation (shared by worker / advisor / scheduler)
const activation = await ctx.subagents.startActivation({
  provider: 'spawn',
  label: `${project.id}/${node.id}`,                      // or `advisor@cycle-123`
  delivery: 'caller',                                     // caller: the result is awaited by the caller, no settlement push
  signal: runtime.lifetime.signal,
  childId: node.sessionId as SessionId,                   // pre-allocated; on crash recovery we know which session to read
  request: {
    parent: role === 'worker' ? anchor.agent : controller.agent,
    cwd: role === 'worker' ? node.git.worktreePath : project.repo.path,
    prompt: [{ type: 'text', text: composedPrompt }],
    agentPreset: rolePreset,                              // 'lab-worker' | 'lab-advisor' | 'lab-scheduler'
    agentOptions: roleModel(role),
    outputSchema: roleSchema,                             // worker=NodeReport; advisor/scheduler=decision
    // do not pass maxDepth
  },
});
// sandbox boundary assertion: header.cwd must equal the worktree (not the workingDirectory projection)
if (role === 'worker') {
  const child = ctx.agents.get(activation.childId as SessionId);
  if (child?.session.header.cwd !== node.git.worktreePath) throw new Error('sandbox boundary mismatch');
}
const result = await activation.result;                   // { output, structured?, diagnostic?, stopReason }
// NodeRunner arms the watchdog after a successful activation: deadline = now + node.timeboxMs (default 10min)
// soft reminder/hard termination are all executed by Host code, see 01 §9.1 and §5.4 here
await activation.dispose();                               // release the activation slot
```

### 4.2 Continuing the conversation (unsealed leaves only)

```ts
// make sure the node anchor is alive (agents.resume after a plugin restart; the anchor session id is persisted)
const anchor = await ensureAnchorLive(project, node);     // cold resume: agents.resume({ resumeSessionId: node.anchorSessionId })

const content = [{ type: 'text', text: composeFollowUpPrompt(node, userText) }];
await ctx.subagents.sendMessage(anchor.agent, node.sessionId as SessionId, content, { signal });
// completion signal: listen for this session's durable turn/end with reason.kind === 'completed'
// a cold-resumed follow-up has no structured_output: the report uses the last assistant text (reportText),
// and the node is still processed as "commit → update headCommit/reportText/followUps → completed".
```

`sendMessage` only allows adjacent parent↔child; both cold and resident child sessions work. **Do not** try to have the Host plugin call `agent.followup` directly
(there's no stable handle to the child agent; the subagent service rebuilds it on cold resume and keeps cwd/preset/toolFilter).
The anchor session runs no LLM conversation; it only gives the worker "a parent with cwd=worktree" and "the sender for continued conversation".

---

## 5. Orchestration loop (cycle)

### 5.1 Manual Step

```
Step click
  └─ POST /api/metainfer-research-lab/commands {type:'project.step', projectId}
       └─ Orchestrator.runCycle('manual')
            1. reconcile()                # fallback: check the session state of running nodes
            2. advisor pass (manual mode always tries, unless there are no completed nodes at all)
                 candidates = active leaves ∪ their k-level ancestors (k=advisor.ancestorDepth)
            3. scheduler pass (when there are planned nodes)
            4. write the CycleRecord + events, return {cycleId, created, started, skipped, errors}
```

- Manual mode is **not** subject to auto budgets (maxCycles/maxWallClock); but `maxNodes` and resource limits are still hard checks.
- Manual Step is non-reentrant: if a cycle is in progress it returns `{busy:true}` and the UI shows "advancing…".
- Step's advisor runs even with no "new results" (the user explicitly asked for a review), and the candidate set degrades to the most recent completed nodes.

### 5.2 Auto mode

```mermaid
stateDiagram-v2
    [*] --> off
    off --> running: user clicks "Start auto"
    running --> paused: budget/idle/errors/user decision needed
    running --> waiting: only pending proposals remain (confirm tier)
    waiting --> running: continues automatically after the user approves/rejects
    waiting --> off: user stops/switches to manual
    paused --> running: user clicks "Continue"
    running --> off: user clicks "Stop" or switches back to manual
    paused --> off: user clicks "Stop" or switches back to manual
```

> **`waiting` is not blocking**: nodes already planned/running keep executing and the scheduler works as usual;
> it just stops spinning cycles when there is nothing new to review, and continues after a human handles pendingProposals.

Triggers:

| Trigger | Action |
|---|---|
| Switching into auto | Run a cycle immediately (trigger=`auto-start`) |
| Worker completes/fails (external event) | Run a cycle after debounce `auto.debounceMs` (default 1.5s) |
| User command (start/cancel/continue conversation) | Run a cycle after debounce |
| Timer fallback | Run a cycle every 30s (mainly for "retry starting after resources free up") |
| User manual Step | Step is hidden in auto mode (avoids two entry points) |

**Self-excitation guard**: mutations produced by the cycle itself (advisor creating nodes, scheduler starting nodes) do **not** trigger the next round;
every event carries a `cycleId` (null for external events), and the auto loop only marks dirty on events with `cycleId === null`.
At the end of a cycle it explicitly calls `maybeScheduleNext()`: if planned nodes remain and resources have headroom, or unreviewed leaves remain, it schedules the next round immediately;
otherwise it waits for external events/the fallback timer. That way it neither misses progress nor "triggers itself" into idle spinning.

Each cycle:

```
1. reconcile()
2. if (actionable leaves exist) and (advisor cooldown not reached) and (budget allows):
       run advisor → validate → acceptMode='auto': create planned + seal parent nodes
                              acceptMode='confirm': create proposed (no parent sealing), wait for a human
3. if (planned nodes exist) and (resources have headroom):
       run scheduler → validate → start nodes (hard-checked against resources/concurrency; proposed don't take part)
4. update counters; check pause conditions / waitingConfirmation
5. if running nodes remain → wait for the next round's events (node completion triggers the next advisor with new results)
```

**Auto-mode behaviour in the human-confirmation tier**:
- With running/planned nodes, auto mode runs cycles as usual; pending proposals only occupy the "pending" list;
- When `actionableLeaves` is empty, planned is empty, running is empty, but `pendingProposals > 0`, it enters the `waiting` state (not paused, not counted as noProgress);
- After the user approves/rejects any proposal, the Host calls `maybeScheduleNext()` directly to resume;
- If the number of `pendingProposals` exceeds `advisor.maxPendingProposals` (config, default 20), the advisor pass is skipped with a prompt to clean up, avoiding unbounded pile-up.

Pause conditions (written to `auto.pauseReason`; the UI shows the specific reason and a "Continue" button):

| reason | Condition |
|---|---|
| `maxCycles` | auto cycle count ≥ `auto.maxCycles` (default 50) |
| `maxWallClock` | ≥ `auto.maxWallClockMs` since auto started (default 6h) |
| `maxNodes` | project node count ≥ `config.maxNodes` (default 60) |
| `noProgress` | `auto.idleCycleLimit` (default 3) consecutive cycles neither created nor started a node |
| `idle` | no planned, no running, no actionable leaf (nothing to do) |
| `needUserDecision` | the advisor explicitly returns `needUserDecision: true` |
| `errors` | advisor/scheduler run failures in 3 consecutive cycles |
| `hostRestarted` | at plugin load `project.mode==='auto'` but there is no runtime (safe default: don't auto-resume) |

**Crash/restart semantics**: the auto-mode run state lives only in memory; after a plugin restart auto mode always enters `paused` (reason=`hostRestarted`),
and resumes only when the user clicks "Continue". This is the key safety valve against "burning money unattended after a restart".

**Missed-trigger fallback**: if a node completes/changes state while a cycle is running, set `pendingCycle = true`; when the current cycle ends, run one more immediately.
The fallback timer (30s) also covers "should have started after resources freed up but missed the event".

### 5.3 Locks and transaction boundaries of each cycle

LLM calls can take tens of seconds to minutes, so they **must not be made while holding the lock**. Three phases:

1. **Prepare (lock held)**: read state, build the snapshot, record the run start, release the lock.
2. **Wait (no lock)**: await the advisor/scheduler activation result.
3. **Apply (lock held)**: re-validate the candidate set → execute creates/starts; on failure, record the rejection reason.

User operations (cancel a node, edit a prompt, switch mode) proceed normally during phase 2; phase 3's validation safely rejects stale proposals.

### 5.4 Node timeout: deterministic termination → Reaper → GC

The timeout path is executed entirely by Host code, **with no agent called to decide whether to kill** (see 01 §9.1):

```
deadline reached (Watchdog scans wall clock every second; not relying on setTimeout alone)
  → phase='terminating', write termination.requestedAt / event node/terminating
  → [deterministic termination sequence, all bounded]
       1) childAgent.cancel({kind:'parent'}) + activation.dispose() + subagents.interrupt/drainChildren
       2) ctx.jobs.list(sessionId) → ctx.jobs.kill(...) (clear jobs that bash moved to the background on timeout)
       3) scan PIDs whose /proc/<pid>/cwd is under node.worktreePath → SIGTERM → SIGKILL → verify ESRCH
       4) nvidia-smi query: confirm no PID of this node holds GPU memory
       5) finally: release resourcesHeld; best-effort commit of partial changes; dispose the anchor
       6) verify: verifiedClean = no leftover processes/jobs/GPU and resources released; otherwise → needsAttention + pause auto mode
  → node.status='failed', error.stage='timeout', full termination record
  → notify the auto loop / advisor (node enters the failed list)
  → async spawn lab-gc (non-blocking): postmortem + leftover explanation + lab_cleanup (if needed)
  → the next advisor round sees the timeout info and postmortem, and decides to split the task/extend the time limit/change approach/abandon the branch
```

**Soft reminder**: at `(1 - timeoutWarningRatio)` before the deadline (default 20% remaining), the Host steers a message into the worker session:
"X of the time budget left, wrap up and submit the report"; it's only a hint, and the hard kill still happens on time.
**Per-node timebox**: `node.timeboxMs` defaults to 10min, advisor proposals can carry `timeboxMinutes`, and users can change it when creating/approving/editing nodes,
with the limit `maxNodeTimeoutMs` (default 4h); retries reset the deadline.
**Auto mode**: a node failing on timeout does not pause auto mode; whether to continue in that direction is up to the advisor (this is exactly the "use timeouts as information" design).

---

## 6. Host-side validation rules (agent output → state change)

### 6.1 Advisor output validation

| Order | Check | On failure |
|---|---|---|
| 1 | `stopReason === 'completed'` and `structured` exists and matches the schema | The whole run is recorded failed with an error; the cycle continues into the scheduler |
| 2 | `proposals.length ≤ config.advisor.maxProposalsPerPass` | The excess is recorded rejected; the first N are kept |
| 3 | `parentId ∈ candidateParents` and the parent has `status=completed` and a `headCommit` | That entry is rejected |
| 4 | `title` non-empty ≤ 80 chars; `prompt` 20..8000 chars | That entry is rejected |
| 5 | `needs` array elements: `key` ∈ `resourcePools`, `amount` a non-negative integer, per-node total ≤ pool capacity | That entry is rejected |
| 5b | `timeboxMinutes` is an integer in `[1, maxNodeTimeoutMs/60000]`; when omitted use `nodeTimeoutMs` (default 10) | That entry is rejected |
| 6 | At most 1 proposal per cycle from an ancestor (not an active leaf) (avoids endless forking on old nodes) | The excess is rejected |
| 7 | Dedup: `(parentId, hash of normalize(prompt))` differs from every existing node/recent proposal | That entry is rejected |
| 8 | Node count does not exceed `maxNodes` | That entry is rejected; if full, pause auto mode |
| 9 | When all pass, apply in order: `acceptMode='auto'` → **commit the parent's leftover changes → write planned children → seal the parent (tag + sealedAt)**; `acceptMode='confirm'` → **only write proposed children (with pre-allocated anchor/worker session ids), no commit/tag/sealing of the parent** | If sealing fails → record `git/error` and leave it for reconcile to redo; children are kept |

After each proposal lands, write `LabEvent(node/created)` (the confirm tier also writes `node/proposed`) and write a `review` on the parent.
Even if no proposal passes in this advisor round, write `review.decision='none'` on every reviewed active leaf (so auto mode doesn't keep re-reviewing the same version).

### 6.1.1 Human-confirmation tier: approve / reject / approve after editing

| Action | Host check | Side effects (in order) |
|---|---|---|
| **Approve** `node.approve` | The node is `proposed`; the parent is still `completed` and not running; resource keys valid | ① commit the parent's current leftover changes and take the current `headCommit`; if it differs from proposal time → update the child's `baseCommit` and mark "baseline updated" in the event/UI; ② node `status='planned'`, `approvedAt=now`, clear `proposal`; ③ if the parent has its first approved child → seal the parent (tag + sealedAt + release anchor); ④ event `node/approved`; ⑤ `maybeScheduleNext()` |
| **Reject** `node.reject` | The node is `proposed` | Delete the node record (no worktree/session, no Git side effects); the parent stays unsealed; event `node/rejected`; `maybeScheduleNext()` |
| **Approve after editing** | Same as approve; first apply edits to `title/prompt/needs/successCriteria/timeboxMinutes` | Same as approve (edits are written first, then approval runs; the timebox is checked to be within `[1, maxNodeTimeoutMs/60000]`) |
| **Bulk approve** (optional, v1.1) | Each validated by the approval rules | Applied one by one; failures shown individually |

After approval the node enters `planned` and competes for resources normally in the next scheduler pass; **approval itself does not bypass resource checks**.
If the user continues the parent's conversation during approval (headCommit changes), the new headCommit at approval time becomes the child's baseline (research semantics: branch from the latest result).

### 6.2 Scheduler output validation

| Order | Check | On failure |
|---|---|---|
| 1 | Schema valid | run failed |
| 2 | Each `nodeId` is a `planned` node of the current project, deduplicated | rejected |
| 3 | Try to start in array order, checking each time: the resource ledger (`free ∓ needs ≥ 0`), `runningCount < maxRunningNodes`, `subagent` capacity | Over-limit ones are rejected (with reason recorded), and later ones are still tried |
| 4 | Start failure (worktree/subagent creation error) | Node marked failed (stage=start), reserved resources released |

**The Host always recomputes from its own ledger** and does not trust resource numbers the scheduler writes in `analysis`.

### 6.3 Node completion validation

**First run** (worker activation ends):

1. `stopReason !== 'completed'` → failed (error taken from `diagnostic` or the last assistant text).
2. Check the worktree exists, the current branch == `node.git.branch`, and the remote HEAD belongs to this branch's history.
   If the worker ran git write commands in violation (e.g. checked out another branch) → failed (stage=run), not sealed.
3. Check `child.session.header.cwd === worktreePath` (sandbox boundary, see 01 §9).
4. `git status --porcelain` non-empty → `git add -A && git commit` (with identity fallback); skip if empty.
5. Update `headCommit`, `report` (when `structured` is valid)/`reportText` (always the last assistant text), `completedAt`;
   release `resourcesHeld`; dispose the activation; write events.
6. If auto mode is on → schedule the next cycle.

**Continued conversation** (a follow-up turn ends):

1. Only accept the session's `turn/end` in `session/event` with `reason.kind === 'completed'`;
   `interrupted/aborted/error/max-tokens` → node failed (stage=run).
2. Check branch + commit (same as steps 2–4 above).
3. Update `headCommit`, `reportText`, `followUps[]`, `lastActivityAt`; clear `review`; release resources; write events.

> Note: a cold-resumed follow-up has no `structured_output`, so **do not** wait for a structured report in a follow-up;
> the last assistant text + commit is enough. The initial run's `NodeReport` is kept, and later rounds append to `followUps`.

---

## 7. Failure matrix

| Fault | Node/run state | Auto-mode behaviour | User-visible |
|---|---|---|---|
| worker error / max-tokens / refusal | node `failed` | Continue; the advisor snapshot includes failed nodes | Red node + error + conversation history |
| worker didn't call structured_output | node `completed` + `report=null` | Treated as complete | "Report not structured" hint, last text used |
| worktree/anchor/activation creation failed (no session) | node `failed` (stage=start) | Continue | Error details + "Retry" restarts via `failed→planned` |
| Failure after a session was created (commit/branch check/timeout) | node `failed` (stage=commit/run/timeout) | Continue | worktree kept; retry goes through continued conversation |
| Continued-conversation turn not completed | node `failed` (stage=run) | Continue | Error details |
| Node timeout (L2 watchdog) | node `failed` (stage=timeout), deterministic kill + reaper + optional GC | **Not paused**; after seeing the timeout, the advisor decides to split/extend/change approach/abandon | Timeout badge, reaper report, GC postmortem, remaining resources released |
| Reaper verification failed (leftover processes/GPU) | node `failed` + project `needsAttention` | Pause auto mode | Red banner + leftover details + GC cleanup entry |
| Invalid advisor/scheduler output | run `failed` | 3 in a row → pause | Raw output visible in run details |
| Subagent capacity full (`ACTIVATION_LIMIT_REACHED`) | Node stays planned | Retry next round, not counted as a cycle failure | Top hint (each worker has its own tree, so this usually only happens with concurrent advisor/scheduler) |
| Storage write failure | — | Pause auto mode immediately | Global error banner (state is never dropped silently) |
| Host restart | running nodes reconciled | Auto mode paused | Recovery reason + "Continue" |

---

## 8. Capacity, budget and cost

- **Subagent capacity (per activation tree)**: the default `maxActiveSubagents` of 8 is a limit **per activation tree**.
  In this design each worker hangs under its own node anchor (root agent), so each tree has only 1 worker; advisor/scheduler hang under the project controller,
  at most 2 at a time. So 8 doesn't limit node concurrency (the real limits are `maxRunningNodes` and the resource pools).
  Only if the architecture changes to "all workers under one controller" would `maxActiveSubagents` need to be ≥ `maxRunningNodes + 2`.
- **Activation slots**: workers `dispose()` on completion; advisor/scheduler `dispose()` after reading; continued conversation re-takes a slot on cold resume.
- **Timeout and GC cost**: default 10min hard timeout + per-second scans (nearly free); GC runs only once, asynchronously, after termination (with a small model),
  is not counted in the node resource ledger, and doesn't delay recording the failure.
- **Agent session count**: each node = 1 anchor session + 1 worker child session (both hidden), each project = 1 controller session;
  60 nodes ≈ 121 sessions. They don't show in DSH's sidebar but take a little space in session storage.
- **Cost**: each auto cycle makes about 2 decision LLM calls (advisor + scheduler, only when there is work to do) + node execution calls.
  Default budgets `maxCycles=50`, `maxWallClock=6h`, `maxNodes=60`; the UI shows these numbers and asks for confirmation when switching to auto.
- **No token-level budget (MVP)**: DSH session logs have token metering, but aggregation across child sessions and price mapping are left to v2;
  the cycle/node/time triple budget is the backstop for now.

---

## 9. Prompt editability

| Content | Stored in | Editable? |
|---|---|---|
| Role personas (identity and hard rules of worker/advisor/scheduler) | preset YAML (updated with plugin upgrades) | Not in MVP; v2 supports project-level overrides |
| worker activation prompt template | Default in code + `project.config.prompts.workerPrefix` override | Yes |
| advisor prompt | Default in code + `project.config.prompts.advisor` override | Yes |
| scheduler prompt | Default in code + `project.config.prompts.scheduler` override | Yes |
| Node task prompt | `node.prompt` (edited in the UI, changeable before execution) | Yes |
| Project research goal | `project.brief` | Yes |

Override templates support placeholders: `{{project.name}}`, `{{project.brief}}`, `{{snapshot}}`, `{{maxProposals}}`, `{{candidateCount}}`, etc.;
the UI's "Restore default" clears the override. **A missing placeholder makes the Host error out** (to avoid sending an empty prompt to the model).

---

## 10. v2: adversarial multi-agent expert panel + heterogeneous models (reserved design)

```yaml
advisor:
  reviewers:
    - { lens: methodology, model: { provider: deepseek-account, model: deepseek-pro }, weight: 1.0 }
    - { lens: feasibility, model: { provider: anthropic, model: claude-x }, weight: 1.0 }
    - { lens: novelty,     model: { provider: openai, model: gpt-x }, weight: 1.0 }
  aggregation: 'meta'   # 'meta' = run another aggregation agent; 'host' = Host dedups and merges
  maxProposalsPerPass: 3
```

The Host spawns N reviewers in parallel (same snapshot + different perspective prefixes; **each reviewer can be configured with a different provider/model** to avoid a single model's blind spots),
each outputting `AdvisorOutput`; aggregation=meta: feed the N sets of proposals into one more spawned `lab-advisor-meta`;
aggregation=host: the Host dedups by `(parentId, promptHash)` + sorts by weight/expected information gain and takes the top N.
The output schema and validation rules are fully reused from this version; `acceptMode='confirm'` can apply directly to the aggregated result (multiple reviews → human confirmation → apply).
