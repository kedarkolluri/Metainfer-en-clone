# DAG change log (WAL)

## 1. Why it is needed

Once the graph got big, "what changed since I last looked" became a must-have:

- The scheduler only wants **new/dispatchable** nodes, without scanning the whole graph each time;
- The dashboard only wants to refresh **changed nodes**, not 1000 of them;
- Agents want to advance with a cursor: remember the last position seen and fetch only the delta next time.

Neither of the two existing facilities was enough:

| Facility | Problem |
|---|---|
| `changes_since` (in-memory ring buffer, max 5000) | Lost on restart; returns `full` past 5000 entries; gives only each node's **final snapshot**, no history |
| `events` (append-only event stream) | Oriented to run/decision events, not node state changes; no "per node + range + cursor" query surface |

So we added a **dedicated node-change WAL**.

## 2. Storage: SQLite (WAL mode)

File: `<DSH_HOME>/metainfer-research-lab/wal.sqlite`

Why this choice:

- The runtime ships `node:sqlite` (Node 22), so **zero new dependencies**;
- `PRAGMA journal_mode = WAL` is real write-ahead logging: crashes don't tear, reads don't block writes;
- Range/cursor/per-node queries are all indexed, no need to read the whole table into memory;
- Persistent, which `changes_since` cannot do.

```sql
CREATE TABLE wal (
  seq        INTEGER PRIMARY KEY AUTOINCREMENT, -- global row number: strictly increasing, never reused
  project_seq INTEGER NOT NULL,                -- per-project sequence: each project starts at 1
  project_id TEXT    NOT NULL,
  node_id    TEXT,
  kind       TEXT    NOT NULL,
  at         INTEGER NOT NULL,                  -- millisecond timestamp
  actor      TEXT,
  revision   INTEGER,                           -- project revision at write time
  payload    TEXT                               -- JSON: before/after/snapshot
);
CREATE INDEX wal_project_seq    ON wal(project_id, project_seq);  -- cursors/ranges use this one
CREATE INDEX wal_project_global ON wal(project_id, seq);
CREATE INDEX wal_project_node ON wal(project_id, node_id, seq);
CREATE TABLE wal_meta (key TEXT PRIMARY KEY, value TEXT);  -- backfill markers
```

Two numbering schemes, each with its own use:

| Column | Meaning | Use |
|---|---|---|
| `project_seq` | **Per-project** sequence, each project starts at 1, no gaps | Human reading, per-project cursor (`fromSeq`/`cursor` both use it) |
| `seq` | **Global** row number, `AUTOINCREMENT`, never reused | Ordering and audit; absolute order across projects |

Why not "one file per project": that would make cross-project queries and archiving N-file operations; a single database + per-project sequence
keeps the global order and also lets each project's log start at 1. Both are indexed, so queries don't degrade.

## 3. Which events are recorded

Every `store.saveNode` / `deleteNode` appends one row; the kind is decided uniformly by `describeNodeChange()`:

| kind | Trigger |
|---|---|
| `node.created` | New node written |
| `node.status` | status change (planned → running → completed …) |
| `node.priority` | `priority.class` change |
| `node.title` | title change |
| `node.updated` | change in other fields (prompt, needs, report…) |
| `node.removed` | node deleted |
| `node.snapshot` | backfill: nodes that existed before the log was enabled get one snapshot row, once |

The payload looks like:

```json
// node.status
{ "changed": ["status", "rev"],
  "before": { "status": "planned", "rev": 0, "priority": "p2", "title": "…" },
  "after":  { "status": "running", "rev": 1, "priority": "p2", "title": "…" } }
```

A write failure **does not block** the node write: it is caught and `console.warn`ed (the log is an accelerator for audit and incremental reads, not the state itself).

## 4. Query semantics

```
fromSeq  —— exclusive lower bound: returns only project_seq > fromSeq ("I've processed up to 42, give me what comes after")
toSeq    —— inclusive upper bound (project_seq)
cursor   —— the previous page's nextCursor (encoded as "w<seq>", kept opaque so the encoding can change later)
limit    —— 1..1000, default 100
kinds    —— comma-separated or an array
nodeId   —— only one node's history
order    —— asc (default) / desc
```

Returns:

```json
{ "projectId": "prj-…", "entries": [ … ], "count": 100,
  "hasMore": true, "nextCursor": "w4231",
  "latestSeq": 4300, "latestGlobalSeq": 1_000_231,
  "fromSeq": 4100, "toSeq": null }
```

Each row carries both `projectSeq` (human/cursor) and `seq` (global row number, shown as a tooltip in the table).

Typical use (scheduler):

```
latest = GET /wal?projectId=P&limit=1&order=desc   → latestSeq 4300 (or use wal_latest)
consume = GET /wal?projectId=P&fromSeq=<own cursor>&limit=200
advance = cursor = last seq; keep paging while hasMore is true
```

The first read (`fromSeq=0`) on an old project triggers a one-time **backfill**: each existing node gets one `node.snapshot`,
and it is not repeated afterwards (a marker is recorded in `wal_meta`).

## 5. Interfaces

### HTTP (read-only policy)

```
GET /api/metainfer-research-lab/wal?projectId=…&fromSeq=…&toSeq=…&nodeId=…&kinds=…&limit=…&cursor=…&order=asc
```

### Agent tool `metainfer_lab`

| action | Use |
|---|---|
| `wal_query` | Main entry: `{projectId, fromSeq, toSeq, nodeId, kinds, limit, cursor, order}` |
| `wal_latest` | Cursor helper: `{projectId}` → `{seq, count}` (get the latest position first, then decide whether to read the delta) |

Both have `read` permission and can be called by worker/lead/advisor.

## 6. Relation to other mechanisms

- **Does not replace `events`**: the event stream records "which decisions/runs happened"; the WAL records "how node state changed".
- **Does not replace the store**: the log can replay the change sequence, but the authoritative state is still the nodes table; deleting the log only loses incremental capability and never corrupts the DAG.
- **Retention**: kept forever for now (append-only). A single node write is about 200–400 bytes, and a full snapshot of a 936-node project is < 0.5 MB, so no trimming is needed at normal experiment scale; if needed later it can be archived by `at` (the structure is designed append-only).

## 7. Tests

`scripts/wal-selftest.mjs` (18 checks) covers:

- seq strictly increasing, pagination cursors with no duplicates or gaps, range `(from, to]`;
- filtering by node/by kind;
- data survives closing and reopening the database, and seq keeps growing;
- two projects sharing one database each start at 1, and the global row number stays monotonic;
- store writes produce the correct kind sequence and before/after;
- old projects are backfilled once and not repeated;
- paging, ranges and filters of HTTP `GET /wal`.

## 8. Human query UI (history dialog)

The WAL is not only for programs. The "History" button in the canvas toolbar opens a **history module dialog** with two tabs:

| tab | Contents |
|---|---|
| Change log | WAL query panel: seq range, node ID, type filter, page size; result table (seq / time / type / node / change summary); "Query" "Latest" "Next page" (cursor paging); the top shows the latest seq and this page's count |
| DAG replay | The existing playback: after loading replay data, drag the timeline, play/pause, and the canvas rebuilds the DAG as of that moment |

Why the two live in one dialog: they answer two directions of the same question: the **change log** says "what changed",
**replay** says "what it looked like at that moment"; operators usually alternate between them when investigating.

Implementation notes:

- The panel **loads the latest page on open** (first get `latestSeq`, then query from `latestSeq - limit`), no need to click Query first;
- Node IDs in the result table are buttons; clicking selects that node (linked with the canvas);
- Types are clickable chips (`node.status`, `node.priority`…), matching the Host's kind constants;
- Paging passes only `cursor`, never re-sending the previous page's range;
- Errors are shown in the panel (`role="alert"`) and never disguised as "no records";
- Inputs use `onInput` (not `onChange`): controlled inputs are more reliable under synthetic events and easier to verify automatically.

Tests: `scripts/wal-ui-selftest.mjs` (13 checks) cover first-screen auto-load, row rendering and summaries, kind filtering,
range+node filter passthrough, node jump, error state, switching between the dialog's two tabs, and closing.

## 9. Operations

### 9.1 Probes must not write to the production log

Self-test scripts open in-memory storage via `storeContext()`; if they don't specify a WAL file, they write into
`<DSH_HOME>/metainfer-research-lab/wal.sqlite`. This once made a real project's sequence start at 67
(the first 66 rows were test projects like `p`, `profiler-p`, `dispute-route-p`).

Now `storeContext()` in `scripts/lib/memory-domain.mjs` gives each probe process its own
`$TMPDIR/mirl-probe-wal-<pid>/wal.sqlite` by default, deleted on process exit; to override, pass
`{ kernel: { walFile } }` explicitly.

### 9.2 Maintenance script

```
node scripts/wal-maintenance.mjs --purge-non-projects   # clear probe leftovers (project_id not prj-*)
node scripts/wal-maintenance.mjs --renumber             # recompute project_seq in global order
node scripts/wal-maintenance.mjs --file /path/to/wal.sqlite
```

Both switches print each project's row count and `project_seq` range, so you can check "does it start at 1".

## 10. History entry point and change details

- **The entry point is not in the canvas toolbar** (WAL queries are not a high-frequency action): instead the top bar's **clock icon** opens
  the "History" dialog; the old "click the clock → a replay bar appears at the bottom of the canvas" was removed, and replay lives only in the history dialog.
- **Change details**: the summary in the table is one line and is bound to be truncated, so every row offers
  - clicking the summary text, or
  - the "Details" button at the end of the row

  to open a **change detail dialog** containing: per-project sequence + global row number + type + time + node (clickable to jump),
  a **before/after table of the changed fields**, and **the full raw payload (formatted JSON, scrollable)**.
  Closing the history dialog also closes the details and stops any replay that may still be running.
