# [bug] Agent tool scope drift: every preset gets the full 49-action `metainfer_lab`

- **Status**: to fix
- **Severity**: high (privilege surface + mismatch with the design doc)
- **Found**: 2026-11-09
- **How found**: comparing the runtime `request/header.tools` against the design table in `docs/02-agents-orchestration.md §1`
- **Affected version**: `dsh-metainfer-research-lab` @ `867d277`

---

## 1. Symptom

`docs/02-agents-orchestration.md §1 Role overview` states explicitly:

| Role | Tools declared in the doc |
|---|---|
| advisor (`lab-advisor`) | **No file/command tools**, only the auto-injected `structured_output` |
| scheduler (`lab-scheduler`) | **No tools**, only `structured_output` |
| controller (`lab-controller`) | **None** |
| worker (`lab-worker`) | coding tools (bash/fs/fs-search/todo/web) + compaction |
| GC (`lab-gc`) | read-only fs + `lab_cleanup` (**visible only to GC**) |

But the tool lists actually obtained at runtime (decompress `~/.dsh/sessions/*/session-*/session.v4.jsonl.zstd` and read `request/header`) are:

```
lab-advisor       3   metainfer_lab, structured_output, working_directory
lab-scheduler     3   metainfer_lab, structured_output, working_directory
lab-worker       13   bash, edit, glob, grep, metainfer_lab, read, read_image, structured_output,
                      todo_write, web_fetch, web_search, working_directory, write
standard         33   ...(main session)..., metainfer_lab, ...
```

That is: **`metainfer_lab` is visible in all 4 preset kinds**, and its action enum has **49 entries** (`ACTION_ENUM` in `host/agent-tool.js`), including:

```
start_node  cancel_node  delete_project  update_project  update_node
retry_node  escalate_node  approve_node  reject_node  auto_start  auto_stop
push_project  create_merge  finish_merge  create_project  ...
```

Destructive actions such as `delete_project`, `start_node` and `auto_stop` are callable by **every experiment worker**.

## 2. Impact

1. **Privilege surface**: workers and advisors can, if they "want" to, delete projects, start/cancel any node and turn off the auto driver. They share the same all-powerful tool with the human controller.
2. **Constraints exist only in prompts**: the advisor persona in `presets.patch.yml` says "You never write code and never run experiments"; this is a **gentlemen's agreement** with no tool-level enforcement.
3. **It has actually happened**: across 44 sessions, the advisor made **93** calls through this tool and the scheduler **95**; they **really use** it (all read-only actions such as `state`/`status`/`projects`/`node_files`/`transcript`, but that only shows the model chose restraint, not that permissions were limited).
4. **Conflicts with the doc**: the design table in `docs/02` is this project's single source of truth for "agent division of labour"; now it disagrees with the implementation, which will mislead every later doc-based judgment (including architecture reviews and onboarding of external monitor models).

## 3. Reproduction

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
        tools = h.get('tools') or (h.get('config') or {}).get('tools') or []
        if tools: res.setdefault(preset, set()).add(tuple(x['name'] for x in tools))
for p, s in sorted(res.items()):
    for t in s: print(p, len(t), ','.join(t))
PY
```

Note that `request/header` has two schemas (`data.header.tools` and `data.header.config.tools`); querying only one gives empty results.

## 4. Root cause

In `index.js` the tool is **registered globally**:

```js
ctx.effect(
  () => registerAgentTool(ctx, service),
  'metainfer-research-lab: agent tool',
);
```

It is registered on the plugin's root context, so it enters the "visible to all agents" tool pool. The presets in `presets.patch.yml` only **append** their own tools (`tool-bash`, `tool-fs`…), and nothing anywhere does **removal/allow-listing**, so tool differences between roles depend only on "who wasn't appended", not on "who is forbidden".

## 5. Fix options

### Option A (recommended): narrow actions per preset, not tools

Keep the single `metainfer_lab` tool, but take the preset of the `ctx` at registration and give each role an action allow-list:

| Role | Allowed actions |
|---|---|
| worker | `projects` `status` `state` `node_files` `transcript` `runs` `run` `replay` (**read-only**) |
| advisor | same as above (read-only) |
| scheduler | same as above (read-only) |
| gc | read-only + `node_files` |
| controller / main | all 49 |
| intake | `intake_read` `intake_patch` `intake_ready` |
| copilot | read-only |

Implementation: double check in the schema `enum` and the handler of `host/agent-tool.js`. The schema `enum` makes forbidden actions **invisible** to the model (the first line of defence; the model won't guess), and the handler **rejects** calls that bypass the schema (the second line).

Pros: the change is concentrated in one file and also solves "permission isolation when onboarding external monitor models" (see #2).

### Option B: register a different tool name per role

E.g. register `lab_read` / `lab_control` / `lab_cleanup` separately, with each preset attaching its own.

Pros: clearest semantics; also matches the `lab_cleanup` (GC-only) already written in `docs/02`.
Cons: requires changing DSH's tool-registration scoping, a large change surface; more tool names, which prompts must explain.

**Recommend A + add `lab_cleanup` along the way** (see below).

## 6. Acceptance criteria

1. The `metainfer_lab` schema `enum` for `lab-worker` / `lab-advisor` / `lab-scheduler` / `lab-gc` contains no write action.
2. A directly constructed out-of-scope call (e.g. calling `metainfer_lab(action="delete_project")` in a worker session) must return a `forbidden_action` error and **produce no side effects**.
3. The tool column in `docs/02-agents-orchestration.md §1` matches the actual `request/header.tools` (guarded by an automated comparison test).
4. Existing read-only calls (advisor 93 / scheduler 95) are unaffected.

## 7. Test plan

- `scripts/tool-scope-selftest.mjs`: build the tool schema for each preset and assert the allowed/forbidden action sets; out-of-scope calls return `forbidden_action`.
- Contract test: parse the table in `docs/02` (or maintain a `presets.policy.json` as the single source of truth) and compare with the allow-lists in code; fail on mismatch.

## 8. Side findings (same check)

1. **The `lab_cleanup` tool does not exist**: both `docs/02` and the `preset-lab-gc` persona require GC to "only request cleanup through the `lab_cleanup` tool", but `grep lab_cleanup` across the repo finds no implementation. GC actually gets `metainfer_lab`, which has no cleanup action → **GC is told to use a tool that doesn't exist**.
2. **"Controller has no tools" in `docs/02`**: `lab-controller` sessions indeed never run (75 sessions, 0 assistant messages), so "no tools" holds in effect; but as soon as one starts, its tool list would include `metainfer_lab` like every other role, from the same root cause.
3. **The doc itself is accurate** (`01-architecture.md §7.3` states clearly "the anchor does not call the LLM; it only holds an empty session"). This drift is **the implementation departing from the doc**, not a stale doc. After the fix, the doc table should be tested as a contract.
