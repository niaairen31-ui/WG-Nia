# DESK JOURNAL — Schema

Current journal schema version: j1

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
| `desk_comment` | one comment of the creator | `id`, `world_ref`, `world_name`, `character_ref`, `character_name`, `batch_ref`, `day_number`, `passage_number` (NULL: the whole day), `passage_text`, `body`, `status` (thinking, question, ready, failed), `error`, `created_at` |
| `desk_decision` | one step decided for a comment; UNIQUE (`comment_id`, `step`) | `id`, `comment_id` -> `desk_comment`, `step`, `question`, `key` (NULL: the creator is asked), `value`, `label`, `confidence`, `decided_by` (modele, nia), `model`, `created_at` |
| `desk_option` | one answer offered to the creator; UNIQUE (`decision_id`, `rank`) | `id`, `decision_id` -> `desk_decision`, `rank`, `key`, `value`, `label` |
| `desk_proposal` | one correction proposed | `id`, `comment_id` -> `desk_comment` (NULL: from a person of the day), `world_ref`, `batch_ref`, `kind` (the closed list), `title`, `before_text`, `after_text`, `note`, `passage_number`, `payload` (JSON, what « Accepter » runs, never displayed), `status` (proposed, applying, accepted, refused), `error`, `result_ref`, `created_at`, `decided_at` |
| `desk_card` | one request outside the list | `id`, `comment_id` -> `desk_comment`, `nature` (nouvelle_sorte, regle_manquante), `world_name`, `character_name`, `day_number`, `passage_text`, `request`, `understood`, `reason`, `imagined_kind`, `status` (ouverte, acceptee, refusee), `ticket_text`, `created_at`, `decided_at` |

`regle_manquante` is written from TICKET-0134 on.

## Changelog

- **j1** (TICKET-0133): the six tables above.
