# Database schema

Status: **proposed, Stage 0**. PostgreSQL 16, SQLAlchemy 2, Alembic migrations.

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
  users ||--o{ quizzes : owns
  quizzes ||--o{ quiz_questions : has
  quizzes ||--o{ quiz_attempts : has
  quiz_attempts ||--o{ quiz_answers : has
  eval_datasets ||--o{ eval_questions : has
  eval_questions ||--o{ eval_evidence_spans : has
  eval_datasets ||--o{ eval_runs : used_by
  eval_runs ||--o{ eval_results : has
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
| `chunks` | `chunk_set_id`, `idx`, `text`, `token_count`, `first_segment_idx`, `last_segment_idx`, `start_s`, `end_s`, `topic` | Unique (`chunk_set_id`, `idx`); `end_s ≥ start_s` |
| `embedding_sets` | `chunk_set_id`, `model`, `model_revision`, `dimension`, `window_params jsonb`, `config_hash`, `index_path`, `checksum`, `status`, `is_active` | Unique (`chunk_set_id`, `config_hash`) |
| `chunk_vectors` | **`id` = FAISS ID**, `embedding_set_id`, `chunk_id`, `window_idx` | Unique (`embedding_set_id`, `chunk_id`, `window_idx`) |

- **Why sets?** Experiments need several chunkings and models of the same video at once. Changing a setting makes a new set instead of overwriting one in use.
- **FAISS mapping.** The FAISS ID is the `chunk_vectors` primary key, so a hit resolves with one join. It is never a list position.
- `chunks.video_id` is not stored. It is reached through `chunk_set → transcript`, so it cannot disagree with the source.

## Jobs

`jobs`: `kind`, `payload jsonb`, `status` (`queued`, `running`, `succeeded`, `failed`), `stage`, `progress`, `attempts`, `max_attempts`, `run_after`, `lease_expires_at`, `error_code`, `error_message`, `dedupe_key`.

A partial unique index on `dedupe_key` for unfinished jobs stops duplicate ingestion. Workers claim rows with `FOR UPDATE SKIP LOCKED`.

## Learning

| Table | Key columns |
|---|---|
| `collections`, `collection_videos` | `name`; unique (`collection_id`, `video_id`), `position` |
| `chat_sessions`, `chat_session_videos` | `title`, `collection_id?`; the videos in scope |
| `messages` | `role`, `content`, `outcome` (`answered`, `insufficient_evidence`, `error`), `rewritten_query`, `retrieval_config jsonb`, `llm_model`, `prompt_version`, token counts, latencies |
| `message_citations` | `message_id`, `ordinal`, `video_id`, `chunk_id?`, `quote`, `start_s`, `end_s` |
| `generated_contents` | Summaries and explanations: `scope`, `kind`, `level`, `content jsonb`, `config_hash` (cache key) |
| `notes` | `title`, `body_markdown`, `video_id?`, `collection_id?`, `origin`, `sources jsonb` |
| `quizzes`, `quiz_questions` | `difficulty`; `prompt`, `options jsonb`, `correct_index`, `explanation`, `sources jsonb` |
| `quiz_attempts`, `quiz_answers` | `score`, `submitted_at`; `selected_index`, `is_correct` |

`message_citations` copies the video, quote, and times. Re-chunking may delete the chunk (`chunk_id` becomes null), but old answers keep working citations.

## Evaluation

| Table | Key columns |
|---|---|
| `eval_datasets` | `name`, `version`, `content_hash` |
| `eval_questions` | `question`, `expected_answer`, `category`, `answerable`, `split` (`dev`, `test`), `review_status`, `reviewed_by` |
| `eval_evidence_spans` | `question_id`, `video_id`, `start_s`, `end_s`, `relevance` |
| `eval_runs` | `dataset_id`, `config jsonb`, `git_commit`, `model_versions jsonb`, `status`, `summary jsonb` |
| `eval_results` | `run_id`, `question_id`, `retrieved jsonb`, `metrics jsonb`, `answer`, latencies, token counts |

Ground truth is stored as **time spans, not chunk IDs**. Chunk IDs change with every chunking strategy, so they cannot be used to compare strategies. Relevant chunks are derived from the spans for each chunk set.

## Deletion

Removing a video from a library deletes only the `library_items` row. Deleting the video itself cascades to its transcripts, chunks, and vectors, and then removes its index files. Notes survive with a null `video_id`.
