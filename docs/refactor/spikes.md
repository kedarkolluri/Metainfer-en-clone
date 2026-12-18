# Spike conclusions (measured locally, 2026-11-10)

The five spikes P0.4–P0.8 in the plan need verification on a real DSH Host. This records the three already done,
and the **corrections** they make to the plan. Conclusion first: the S4 conclusion changed twice: technically an in-place upgrade works, but the project decided
not to build a compatibility layer and to use an offline migration tool instead, so P1.10 went from "migration + compatible reads" to "one tool + one run".

Verification method: read the implementation under `/usr/local/lib/node_modules/@deepseek-ai/dsh/`,
together with the actual declarations in this repo's `host/store.js`.

---

## S1 · put/get semantics of `storageDomain`

**Q**: Does `put` hit disk synchronously? Do multiple puts keep their order? Does `get` return a reference or a copy?

**A** (`dsh-storage-domain/lib/index.js`, `KvTableImpl`):

| Question | Reality |
|---|---|
| Does put hit disk synchronously | No. `put` returns `host.enqueue(async () => unit.putRecord(...))`, i.e. **one async write per record**, serialized through **a single per-domain write chain** |
| Order of multiple puts | Call order is preserved (same enqueue chain), but there is no atomicity across records |
| Does get return a reference or a copy | A **reference** (`return this.records.get(key)`); mutating it does not persist |
| Are there multi-record transactions | No |

**What this means for this repo**:

1. The executor's "write the event first, then the record, finally the project" ordering **holds**: each `await store.appendEvent(...)` finishes before the record is written, and the write chain guarantees no interleaving.
2. `get` returning a reference = the "mutate the object first, fail later" risk in plan §8.1 **is real**. `createWorkingSet` already does `structuredClone`, so the foundation code already handles this risk.
3. No multi-record transactions → a crash window must exist → `recover()` is required and cannot be dropped.

**Consistent with the plan; no change needed.**

---

## S4 · Domain version upgrade (**superseded by a project decision**)

**Q**: Can `DOMAIN_VERSION` go from 1 to 2 without losing data? Or do we need a new v2 namespace + migration?

**Technical fact**: `DomainSpec` has a `compatibleVersions` field, and `dsh-storage-json` lets listed old versions through
(`lib/index.js:105`). So **technically** an in-place upgrade is possible.

**But the project decided not to use it**: this is a refactor, and we keep no compatibility layer for a seamless upgrade. Reasons:

1. What `compatibleVersions` buys is "**every reader** tolerates two shapes forever": records missing `actor`/`commit`/`revision`/`priority`.
   The compatibility cost turns from a one-time migration into permanent if branches.
2. It still **drops data silently**: per-record documents are parsed with `parseRecord(text, [current, ...compatible])`,
   and records whose version is not in the list just return `undefined` and are dropped, with no error.
3. The data volume isn't worth it: 254 nodes / 1,702 events / 27 MB, a few seconds to convert offline.

**Chosen approach**: a new domain `metainfer_research_lab_v2`, converted once by the offline tool
[`scripts/migrate-domain.mjs`](../../scripts/migrate-domain.mjs).

- The plugin only knows v2, with **not a single line of v1 compatibility code**;
- The tool also normalizes v1 events (adds `actor.kind='legacy'`, `commit=null`, `revision=0`,
  `legacy=true`), so `recover()` naturally skips pre-kernel history and the runtime never has to decide "is this event new or old";
- Rollback is that v1 directory, which the tool never writes;
- When v2 is empty and v1 exists, `store.js` **throws immediately** and tells you to run the migration, avoiding the silent failure "projects vanished".

**This correction overturns the original plan's P1.10** (original approach: `mv` out of the domain → create new → copy → read-only period → rollback drill),
and also overturns this file's original S4 conclusion. The work package went from "a whole migration + compatible reads" to "one tool + one run".

## S3 · Retention policy for DSH session files

**Q**: Does DSH delete session files automatically? Will "one session per activation" fill up the disk?

**A**: No retention/deletion policy for session files was found in the `dsh-session*` packages (only `TextRetainer` truncation of session **content**,
no file-level GC).

**Measured**: this project's controller session is 4.0 MB compressed; each of the 82 nodes has at least one anchor + worker session.
Under D6 (one session per activation) at a 5,000-node scale, a single project is expected to reach hundreds of GB.

**Conclusion**: D6 itself is fine (not keeping sessions resident is right), but **session files must have a retention policy**,
otherwise this is a disk leak that doubles with every rerun. The plan didn't have this; a WP needs to be added
(P0.9: session retention + cold-storage archiving, with day/byte dual thresholds, registered in the event stream before deletion).

---

## Three corrections to the plan (summary)

| # | Plan as written | Measured conclusion | Change |
|---|---|---|---|
| 1 | D7: `mv` out of domain + create + copy + read-only period (all of P1.10) | Project decided against a compatibility layer | **P1.10 becomes an offline migration tool** (`scripts/migrate-domain.mjs`); v2 is a clean break with zero v1 compatibility code in the plugin |
| 2 | D9: recover must be zero-truncation + writeGuard | Holds: no multi-record transactions | Unchanged |
| 3 | Session-file retention not mentioned | DSH has no file-level GC; D6 amplifies disk use | **New P0.9 session retention** |
