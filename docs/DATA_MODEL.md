# Data Model

Source of truth: `core/src/pick_tracker/database/models.py`.
DTOs returned over IPC: `core/src/pick_tracker/services/dto.py`.

## Principles

* **Never fabricate data.** Every nullable column exists because the value may
  genuinely be unknown at record time. Missing values are stored as `NULL` and
  rendered as `—`/zeros in the UI.
* **Domain independent from Riot formats.** ORM entities do not mirror Riot
  API payloads; mapping happens in the ingestion layer.
* **Timezone-aware UTC everywhere.** All timestamps are stored as UTC and read
  back as aware UTC datetimes (`database/types.py::UTCDateTime`).
* **One row per match.** `matches.riot_match_id` is unique; ingestion also
  checks before inserting.

## Tables

### `matches`

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER PK | no | surrogate key |
| `riot_match_id` | VARCHAR(64) | no | **UNIQUE** (`uq_matches_riot_match_id`) |
| `started_at` | UTCDateTime | yes | indexed |
| `ended_at` | UTCDateTime | yes | |
| `duration_seconds` | INTEGER | yes | |
| `game_mode` | VARCHAR(32) | yes | |
| `queue_id` | INTEGER | yes | indexed (via `ix_matches_player_win`/queries) |
| `player_win` | BOOLEAN | yes | `NULL` = result not known yet; indexed |
| `created_at` | UTCDateTime | no | default `now()` (UTC), SQL default `CURRENT_TIMESTAMP` |

### `match_draft_picks`

One row per completed champion pick, collected for both teams during champion
select. Picks are buffered until the game starts, so abandoned drafts are not
stored. `phase_order` is a 1-based pick sequence; picks share a phase only when
the LCU marks them simultaneous. Post-game participant data fills
`final_position` for lane-level pick-order comparisons.

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER PK | no | |
| `match_id` | INTEGER FK → `matches.id` | no | `ON DELETE CASCADE` |
| `action_key` | VARCHAR(64) | no | unique per match; deduplicates LCU actions |
| `team_side` | VARCHAR(8) | no | `ally` or `enemy`, relative to the tracked player |
| `phase_order` | INTEGER | no | 1-based pick order; tied for LCU-confirmed simultaneous picks |
| `slot_in_phase` | INTEGER | no | stable order within a simultaneous group; not temporal order |
| `cell_id` | INTEGER | no | temporary champion-select slot, no player identity |
| `champion_id` | INTEGER | no | completed champion pick |
| `position_at_pick` | VARCHAR(16) | yes | LCU position when observed |
| `final_position` | VARCHAR(16) | yes | authoritative post-game lane, when available |

### `swap_requests`

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER PK | no | |
| `match_id` | INTEGER FK → `matches.id` | no | `ON DELETE CASCADE`, indexed |
| `requester_position` | VARCHAR(16) | yes | e.g. `TOP`; indexed |
| `user_original_pick_order` | INTEGER | yes | pick order before the swap |
| `requester_original_pick_order` | INTEGER | yes | |
| `user_final_pick_order` | INTEGER | yes | after resolution |
| `requester_final_pick_order` | INTEGER | yes | |
| `accepted` | BOOLEAN | yes | `NULL` = outcome unknown ("pending") |
| `champion_id` | INTEGER | yes | champion involved for the user |
| `opponent_champion_id` | INTEGER | yes | |
| `lane_result` | VARCHAR(16) | yes | |
| `created_at` | UTCDateTime | no | |

Indexes: `ix_swap_requests_match_id`, `ix_swap_requests_accepted`,
`ix_swap_requests_requester_position`.

### `match_timeline_snapshots`

One row per finished match whose local LCU timeline was captured
(`GET /lol-match-history/v1/game-timelines/{gameId}`). Stored separately
from `match_review_snapshots` so existing databases gain timeline support by
creating a new table only (no in-place migration). `frames` is a JSON list of
normalised timeline frames (timestamp in milliseconds, per-participant
cumulative gold/XP/level/CS, and `CHAMPION_KILL`/`WARD_PLACED` events). Metric
progression is derived when read; only fields actually exposed by the timeline
are charted. Damage to champions, vision score and items are not in the LCU
timeline and stay unavailable rather than being inferred. Participant IDs are
joined to the post-game scoreboard through `match_review_snapshots` rows'
`participant_id` (or, for legacy/EOG snapshots without it, only when unique
final gold/CS totals resolve the mapping).

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `match_id` | INTEGER PK, FK → `matches.id` | no | `ON DELETE CASCADE` |
| `frames` | JSON | no | normalised LCU frames; default `[]` |
| `captured_at` | UTCDateTime | no | default now (UTC) |

### `players`

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER PK | no | |
| `match_id` | INTEGER FK → `matches.id` | no | `ON DELETE CASCADE`, indexed |
| `riot_puuid` | VARCHAR(78) | yes | indexed (identifies the tracked player) |
| `champion_id` | INTEGER | yes | |
| `team_id` | INTEGER | yes | 100/200 |
| `team_position` | VARCHAR(16) | yes | indexed, e.g. `TOP` |
| `win` | BOOLEAN | yes | per-participant result |

### `lane_performances`

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | INTEGER PK | no | |
| `match_id` | INTEGER FK → `matches.id` | no | `ON DELETE CASCADE`, indexed |
| `user_champion_id` | INTEGER | yes | composite index with opponent |
| `opponent_champion_id` | INTEGER | yes | |
| `result` | VARCHAR(16) | yes | |
| `gold_difference` | INTEGER | yes | signed, user − opponent |
| `cs_difference` | INTEGER | yes | |
| `kill_difference` | INTEGER | yes | |
| `created_at` | UTCDateTime | no | |

## Relationships

```
Match 1 ── * SwapRequest     (cascade delete-orphan, lazy="selectin")
Match 1 ── * MatchDraftPick  (cascade delete-orphan, lazy="selectin")
Match 1 ── * Player
Match 1 ── * LanePerformance
Match 1 ── 1 MatchReviewSnapshot
Match 1 ── 1 MatchTimelineSnapshot (cascade delete-orphan, lazy="selectin")
```

Deleting a match removes its children (ORM cascade + SQL `ON DELETE CASCADE`
as a second line of defence; foreign keys are enforced via `PRAGMA foreign_keys=ON`).

## Timestamp handling

`UTCDateTime` is a SQLAlchemy `TypeDecorator`:

* **bind**: naive values are interpreted as UTC; aware values are converted to
  UTC and stored without an offset suffix (SQLite comparison-friendly);
* **result**: always returned as timezone-aware UTC.

## Duplicate prevention

1. schema level: `UNIQUE(riot_match_id)`;
2. application level: `EventIngestor._match_discovered` checks for an existing
   row before inserting, so re-delivered events are no-ops;
3. tests: `tests/test_database.py` asserts both layers
   (`test_duplicate_riot_match_id_is_rejected`, …_across_sessions,
   `test_duplicate_match_discovered_is_ignored`).

## Win-rate definitions

Groups are **disjoint** so numbers can be compared directly:

| Group | Definition |
| --- | --- |
| accepted | matches with ≥ 1 `swap_requests.accepted = TRUE` |
| rejected only | ≥ 1 `accepted = FALSE` and none `TRUE` |
| no requests | no `swap_requests` rows at all |

Win rate = `player_win = TRUE` ÷ (`player_win IS NOT NULL`) within the group.
Matches with unknown results are excluded from the denominator (never counted
as losses). Empty groups return `0.0`, not `NaN`.

### Draft statistics (`stats.draft`)

Derived from stored review snapshots and `match_draft_picks`; matches whose
result is unknown or whose required data is absent are left out of the
denominator:

| Metric | Source |
| --- | --- |
| win rate by final lane | `match_review_snapshots.user_position` |
| win rate by champion | `match_review_snapshots.user_champion_id` |
| win rate by pick order | the user's pick matched by champion/final lane; ordinal among own-team picks. Picks sharing a phase are simultaneous and excluded from exact order |
| pick timing vs enemy same lane | user's pick `phase_order` compared with the enemy pick ending in the same `final_position`: `before`, `same_phase` or `after` |

## Initialisation & migration strategy

* **v0 initialisation**: `pick_tracker.database.init_database(engine)` runs
  `Base.metadata.create_all()` — idempotent, safe on every startup. The CLI and
  `Core.__init__` both call it.
* **v0 migrations**: none required; there is no released schema.
* **When the first existing table changes**: introduce **Alembic** before
  shipping:
  1. `alembic init core/migrations`;
  2. point `sqlalchemy.url` at `CoreConfig.resolved_db_url`;
  3. generate a baseline revision from this v0 schema
     (`alembic revision --autogenerate`) and mark it as `0001_baseline`
     without applying changes to existing databases;
  4. from then on, every schema change ships as a new revision, and
     `init_database()` is replaced by `alembic upgrade head` at startup;
  5. add a CI job that boots an empty DB, runs all migrations, then runs the
     test suite against it.
* Until that happens, **never edit an existing table in place** — add a new
  table or bump a version constant first.

## Data directory

Resolved by `pick_tracker/config.py` (no hardcoded machine paths):

1. `PICK_TRACKER_DATA_DIR` (if set);
2. Windows: `%APPDATA%\LoLPickTracker`;
3. Linux/macOS: `$XDG_DATA_HOME/lol-pick-tracker` or `~/.local/share/lol-pick-tracker`.

Contents: `pick_tracker.db` (+ `-wal`/`-shm`), `settings.json`.
