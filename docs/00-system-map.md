# 00 · System map (entry point)

> **Purpose of this page**: within 3 minutes, build a picture of "how many layers the system has, which layers the agents live in, and where to look up a given fact", instead of reverse-engineering it from scattered code.
>
> **Maintenance rule**: this doc **does not copy** facts from other docs; it only gives layering + index + pitfalls. Wherever it disagrees with the code, the code wins, and log an entry in `docs/issues/`.
>
> **Last checked**: 2026-11-09 @ `867d277`; check method in §5 (reproducible).
> Only checked conclusions go in; anything unchecked is marked "to verify".

---

## 1. Layer overview

```mermaid
flowchart TB
  subgraph L0["L0 · Humans / external observers"]
    H["Human<br/>Web GUI + chat"]
    X["External strong model<br/>monitor — planned"]
  end

  subgraph L1["L1 · Thinking controllers (make decisions)"]
    C["Main session standard preset<br/>32–33 tools · incl. metainfer_lab"]
  end

  subgraph L2["L2 · Lab Host (no LLM, deterministic orchestration)"]
    I["Interface layer<br/>MCP 1 write+12 read · HTTP 22 routes · agent tool 49 actions"]
    O["orchestrator + auto driver<br/>Step cycle · circuit breakers · snapshot"]
    S["runtime · store · git-engine · cluster<br/>lifecycle · events · worktree · GPU leases"]
  end

  subgraph L3["L3 · Role agents (think, one-shot activation)"]
    A1["advisor + review panel"]
    A2["scheduler"]
    A3["gc · merge · intake · copilot · dashboard"]
  end

  subgraph L4["L4 · Session shells (do not think)"]
    SH["project controller shell + node anchor<br/>lab-controller preset · 0 messages"]
  end

  subgraph L5["L5 · Worker agent (the only one that actually runs experiments)"]
    W["lab-worker preset<br/>13 tools · bash/fs/web"]
  end

  subgraph L6["L6 · Platform"]
    P["DSH runtime · 8×K100_AI · git/worktrees"]
  end

  H --> C
  C --> I
  X -.-> I
  I --> O --> S
  O --> A1
  O --> A2
  S --> SH
  SH -->|spawn| W
  W --> P
```

**One-line mnemonic**: `human → controller → orchestration → role agents / shells → worker → platform`.

## 2. How many agent layers: 3 thinking layers + 1 shell layer

| Layer | preset | Thinks? | Actual tools (runtime `request/header.tools`) | Count evidence |
|---|---|---|---|---|
| L1 controller | `standard` (main session, not the plugin's `controllerSessionId`) | ✅ | 32–33, incl. `metainfer_lab` | 4 sessions / 1238 messages |
| L3 role | `lab-advisor` | ✅ | `metainfer_lab`, `working_directory`, `structured_output` | 44 sessions / 117 messages |
| L3 role | `lab-scheduler` | ✅ | same as above | 38 sessions / 120 messages |
| L3 role | `lab-gc` / `lab-merge` / `lab-intake` / `lab-chat` / `lab-dashboard` | ✅ | see `docs/02 §1` | — |
| L4 shell | `lab-controller` (shared by project controller and node anchor) | ❌ | never runs, **0 assistant messages / 0 tool calls** | 75 sessions / 0 |
| L5 execution | `lab-worker` | ✅ | 13 (bash / fs / web / structured output) | 72 sessions / 7357 messages |

**About the L4 shell**: it is not a "lazy agent" but a **deliberate session container**: DSH's sandbox boundary comes from the parent session's `header.cwd`, so the worker must hang under a parent session with `cwd = worktree` to be confined to the node's working directory. Design notes in [01-architecture.md](01-architecture.md) §7.3.

## 3. Three entry points, one facade

```
MCP       /mcp/metainfer-research-lab      1 write + 12 read ← external clients
HTTP      /api/metainfer-research-lab/*    22 routes + /commands(29)
agent tool metainfer_lab                   49 actions         ← agents inside DSH
                          ↓
                    lab-service (the single facade)
```

Changing any write operation only requires changing `lab-service`; the interface layers only handle auth, argument validation and presentation.

## 4. Four pitfalls (each matches a real incident; written here to save one debugging session)

1. **`metainfer_lab` is registered globally**: its 49 actions (incl. `delete_project`, `start_node`) are visible in every preset. Read-only behaviour is enforced by prompt, not at the tool level.
   → See [`docs/issues/0001-agent-tool-scope-drift.md`](issues/0001-agent-tool-scope-drift.md).

2. **The anchor does not call the LLM**. A `lab-controller` session with 0 messages is **normal**; don't treat it as a bug to "fix".

3. **A retry resets two sessions**. `prepareNewAttempt` generates both a new `sessionId` **and** a new `anchorSessionId` (`host/runtime.js`), so the anchor does not survive across retries.

4. **The Host does the commit**, not the worker. The worker only leaves its changes on its own branch; the Host runs `git.commitWorktree` when the node wraps up.

## 5. How to check (reproducible)

The tool list cannot be read from source alone: **what the code declares** and **what is actually sent at runtime** are two different things. Check with session logs:

```bash
python3 - <<'PY'
import zstandard, json, glob
dctx = zstandard.ZstdDecompressor()
def load(f):
    with open(f,'rb') as fh:
        return [json.loads(l) for l in dctx.stream_reader(fh).read().decode('utf8','ignore').splitlines() if l.strip()]
res = {}
for d in sorted(glob.glob('/root/.dsh/sessions/*/session-*/session.v4.jsonl.zstd')):
    try: recs = load(d)
    except Exception: continue
    preset = recs[0].get('agentPreset') or '?'
    for r in recs:
        if r.get('type') != 'request/header': continue
        h = (r.get('data') or {}).get('header') or {}
        # Both schemas exist; query both, or you get empty results
        tools = h.get('tools') or (h.get('config') or {}).get('tools') or []
        if tools: res.setdefault(preset, set()).add(tuple(x['name'] for x in tools))
for p, s in sorted(res.items()):
    for t in s: print(p, len(t), ','.join(t))
PY
```

## 6. Index of authoritative sources

| To find | Go to |
|---|---|
| Why it is designed this way, invariants, data model, node state machine | [01-architecture.md](01-architecture.md) |
| Roles and prompts of the five agent types, orchestration, budgets, failure handling | [02-agents-orchestration.md](02-agents-orchestration.md) |
| UI information architecture and interaction | [03-ui-spec.md](03-ui-spec.md) |
| Scope/milestones/acceptance | [04-mvp-plan.md](04-mvp-plan.md) |
| Cluster, model routing, GPU coordinator | [06-multi-tenant-and-model-routing.md](06-multi-tenant-and-model-routing.md) |
| Known defects and design drift | [issues/](issues/) |
| External MCP interface | [../MCP.md](../MCP.md) |

## 7. To verify / known gaps

- `docs/02 §1` says advisor/scheduler have **no tools**; in practice they have 3 (see issue 0001).
- The `lab_cleanup` tool referenced by `docs/02` and the `lab-gc` persona **does not exist in the code** (see issue 0001).
- The tables in this doc are currently **checked by hand** with no automated guard; once the `audit` action is implemented, the plan is to wire §2's tool column into contract tests.
