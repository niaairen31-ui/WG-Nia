# DESK JOURNAL — Schema

Current journal schema version: j3

The journal of the Atelier's desk (TICKET-0133, J1): one SQLite file,
`~/.world_engine/sandbox/journal.db`, beside the sandbox's database and
apart from it. It is not part of `world-engine-schema.md`: its tables live
on `JOURNAL_METADATA` (`src/world_engine/models/journal.py`), its version
in its own `journal_meta` row. `scripts/sandbox_copy.py` never touches it.

An id that names a row of the world's database is a plain `*_ref` TEXT with
no foreign key: that row may be gone after a copy. The words beside it
(world, character, passage, texts) keep the line readable without it.

| Table | One row is | Columns |
|---|---|---|
| `journal_meta` | the version (one row) | `id` = 1, `version`, `created_at` |
| `desk_comment` | one comment of the creator | `id`, `world_ref`, `world_name`, `character_ref`, `character_name`, `batch_ref`, `generation` (the version commented, 1 first), `day_number`, `passage_number` (NULL: the whole day), `passage_text`, `body`, `status` (thinking, question, ready, failed), `error`, `created_at` |
| `desk_decision` | one step decided for a comment; UNIQUE (`comment_id`, `step`) | `id`, `comment_id` -> `desk_comment`, `step`, `question`, `key` (NULL: the creator is asked), `value`, `label`, `confidence`, `decided_by` (modele, nia), `model`, `created_at` |
| `desk_option` | one answer offered to the creator; UNIQUE (`decision_id`, `rank`) | `id`, `decision_id` -> `desk_decision`, `rank`, `key`, `value`, `label`, `chosen` (ticked, for a step that takes several) |
| `desk_proposal` | one correction proposed | `id`, `comment_id` -> `desk_comment` (NULL: from a person of the day, or carried by a replay), `world_ref`, `batch_ref`, `generation`, `replay_of` -> `desk_proposal` (the one a replay carried over), `kind` (the closed list), `title`, `before_text`, `after_text`, `note`, `passage_number`, `payload` (JSON, what « Accepter » runs, never displayed), `status` (proposed, applying, accepted, refused), `error`, `result_ref`, `created_at`, `decided_at` |
| `desk_card` | one request outside the list | `id`, `comment_id` -> `desk_comment`, `nature` (nouvelle_sorte, regle_manquante), `world_name`, `character_name`, `day_number`, `passage_text`, `request`, `understood`, `reason`, `imagined_kind`, `status` (ouverte, acceptee, refusee), `ticket_text`, `created_at`, `decided_at` |
| `desk_run` | one version of a day; UNIQUE (`batch_ref`, `generation`); none until the first replay | `id`, `world_ref`, `batch_ref`, `generation`, `mode` (initiale, garder, refaire), `narrative` (NULL while current), `directives` (JSON, what the resolution obeys, never displayed), `created_at` |
| `desk_removal` | one effect of the day she withdrew | `id`, `batch_ref`, `generation`, `replay_of` -> `desk_removal`, `mutation_ref`, `mutation_type`, `label`, `detail`, `payload` (JSON, what recognises the effect again, never displayed), `created_at` |

A day's version is the highest `generation` of its `desk_run`, 1 without
one. What a version shows is what carries its number.

## Changelog

- **j3** (TICKET-0137): the kind `horaire`; `chosen` on `desk_option`.
  `scripts/migrate_journal_j3.py`.
- **j2** (TICKET-0134): `desk_run`, `desk_removal`; `generation` on
  `desk_comment` and `desk_proposal`, `replay_of` on `desk_proposal`; the
  kind `action_impossible`. `scripts/migrate_journal_j2.py`.
- **j1** (TICKET-0133): the six tables above.
