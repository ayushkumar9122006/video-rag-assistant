# Database schema

PostgreSQL 16, SQLAlchemy 2, Alembic migrations.

Conventions: `bigint` identity keys, `timestamptz` times, seconds as `double precision`, and `created_at` on every table. Fixed value sets are text columns with check constraints.

```mermaid
erDiagram
  users ||--o{ library_items : has
  videos ||--o{ library_items : in
  videos ||--o{ transcripts : has
  transcripts ||--o{ transcript_segments : contains
  transcripts ||--o{ chunk_sets : "chunked as"
  chunk_sets ||--o{ chunks : contains
  chunk_sets ||--o{ embedding_sets : "embedded as"
  embedding_sets ||--o{ chunk_vectors : contains
  chunks ||--o{ chunk_vectors : has
  users ||--o{ collections : owns
  collections ||--o{ collection_videos : has
  videos ||--o{ collection_videos : in
  users ||--o{ chat_sessions : owns
  chat_sessions ||--o{ chat_session_videos : scopes
  chat_sessions ||--o{ messages : has
  messages ||--o{ message_citations : cites
  users ||--o{ notes : owns
  users ||--o{ study_materials : owns
  study_materials ||--o{ study_material_videos : "made from"
  videos ||--o{ study_material_videos : in
  study_materials ||--o{ quiz_attempts : has
```

## Content

| Table | Key columns | Constraints |
|---|---|---|
| `users` | `display_name`, `preferences jsonb` | One seeded local user |
| `videos` | `youtube_id`, `title`, `channel`, `duration_s`, `thumbnail_url`, `status`, `error_code` | `youtube_id` unique |
| `library_items` | `user_id`, `video_id` | Unique pair |
| `transcripts` | `video_id`, `source` (`upload`, `autofetch`), `language`, `is_generated`, `content_hash`, `is_active` | Unique (`video_id`, `content_hash`); one active per video |
| `transcript_segments` | `transcript_id`, `idx`, `text`, `start_s`, `duration_s` | Unique (`transcript_id`, `idx`); `start_s ≥ 0`, `duration_s ≥ 0` |

`transcript_segments.text` is the original text. Cleaning happens on the way to chunks and never overwrites it.

## Index

| Table | Key columns | Constraints |
|---|---|---|
| `chunk_sets` | `transcript_id`, `strategy`, `params jsonb`, `config_hash` | Unique (`transcript_id`, `config_hash`) |
| `chunks` | `chunk_set_id`, `idx`, `text`, `token_count`, `char_start`, `char_end`, `first_segment_idx`, `last_segment_idx`, `start_s`, `end_s`, `topic` | Unique (`chunk_set_id`, `idx`); `end_s ≥ start_s` |
| `embedding_sets` | `chunk_set_id`, `model`, `model_revision`, `video_id`, `dimension`, `params jsonb`, `config_hash`, `index_path`, `checksum`, `is_active` | Unique (`chunk_set_id`, `config_hash`) |
| `chunk_vectors` | **`id` = FAISS ID**, `embedding_set_id`, `chunk_id`, `window_idx` | Unique (`embedding_set_id`, `chunk_id`, `window_idx`) |

- **Why sets?** Experiments need several chunkings and models of the same video at once. Changing a setting makes a new set instead of overwriting one in use.
- **FAISS mapping.** The FAISS ID is the `chunk_vectors` primary key, so a hit resolves with one join. It is never a list position.
- `chunks.video_id` is not stored. It is reached through `chunk_set → transcript`, so it cannot disagree with the source.

## Jobs

`jobs`: `kind`, `payload jsonb`, `status` (`queued`, `running`, `succeeded`, `failed`), `stage`, `progress`, `attempts`, `max_attempts`, `run_after`, `lease_expires_at`, `finished_at`, `error_code`, `error_message`, `dedupe_key`.

A partial unique index on `dedupe_key` for unfinished jobs stops duplicate ingestion. Workers claim rows with `FOR UPDATE SKIP LOCKED`. `worker_heartbeats` records when each worker was last seen, for the health check.

## Learning

| Table | Key columns |
|---|---|
| `collections`, `collection_videos` | `name`, `description`; the videos in it |
| `chat_sessions`, `chat_session_videos` | `title`; the videos in scope |
| `messages` | `role`, `content`, `outcome` (`answered`, `insufficient_evidence`), `not_covered`, `search_query`, `trace jsonb` |
| `message_citations` | `message_id`, `ordinal`, `video_id`, `chunk_id?`, `quote`, `start_s`, `end_s` |
| `study_materials`, `study_material_videos` | `kind`, `title`, `options jsonb`, `status`, `error_message?`, `content jsonb?`, `trace jsonb?`; the videos it was made from |
| `quiz_attempts` | `material_id`, `answers jsonb`, `score`, `total` |
| `notes` | `title`, `body`, `video_id?`, `start_s?` |

- `message_citations` copies the video, quote, and times. Re-chunking may delete the chunk (`chunk_id` becomes null), but old answers keep working citations.
- `trace` records how something was made: retrieval settings, passages with their scores, model, prompt version, tokens, and times.
- Summaries, generated notes, comparisons, and quizzes share one table because they share one life cycle ([TD-17](TECHNICAL_DECISIONS.md#td-17-one-table-for-generated-study-material)).

## Evaluation

There are no evaluation tables. The benchmark is `data/evaluation/benchmark.json` and results are files in `experiments/` ([TD-16](TECHNICAL_DECISIONS.md#td-16-benchmark-and-results-are-files)).

Ground truth is stored as **time spans, not chunk IDs**. Chunk IDs change with every chunking strategy, so they cannot be used to compare strategies. Relevant chunks are derived from the spans for each configuration.

## Deletion

Removing a video from a library deletes only the `library_items` row. Deleting the video itself cascades to its transcripts, chunks, vectors, and citations, and then removes its index files. Notes survive with a null `video_id`.
