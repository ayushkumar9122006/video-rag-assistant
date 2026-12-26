# YouTube Intelligence --- Final Development Plan

**Project title:** YouTube Intelligence: An Advanced RAG-Based
Educational Video Learning Assistant\
**Project type:** Generative AI · Retrieval-Augmented Generation · NLP ·
Information Retrieval\
**Primary users:** Students learning from educational YouTube videos\
**Suggested timeline:** 8--10 weeks\
**Development approach:** Claude Code, stage by stage, with tests and
Git checkpoints

------------------------------------------------------------------------

## 1. Project vision

Build an educational AI assistant that converts permitted, accessible
YouTube video content into searchable, interactive learning material.

A student should be able to add one or more educational videos, ask
questions in natural language, receive answers grounded in transcript
evidence, jump to the relevant video timestamps, generate summaries and
notes, create quizzes, and compare concepts across lectures.

This is not intended to be only a chat interface connected to an LLM.
The central engineering challenge is to retrieve the most relevant
evidence from long educational transcripts and produce accurate,
source-grounded answers.

### Core problem statement

Long educational videos contain useful information, but finding a
particular explanation, definition, derivation, or example can require
substantial manual searching and replaying. Ordinary keyword search does
not reliably answer conceptual questions or combine information from
multiple parts of a lecture.

**Proposed solution:** An advanced RAG system that processes video
transcripts, indexes their content, retrieves relevant evidence using
dense and sparse search, reranks candidate passages, and generates
answers with source timestamps.

### Primary objectives

1.  Make educational video transcripts searchable through natural
    language.
2.  Provide grounded answers with video and timestamp references.
3.  Improve retrieval quality using hybrid search and reranking.
4.  Generate summaries, structured notes, and quizzes from lecture
    content.
5.  Support questions across multiple selected videos.
6.  Evaluate retrieval and generation quality using a reproducible
    benchmark.
7.  Deliver a maintainable, documented, deployable application.

------------------------------------------------------------------------

## 2. Target features

### Must-have features

-   YouTube URL validation and video metadata extraction.
-   Transcript/caption ingestion through permitted methods.
-   Timestamp-preserving transcript preprocessing.
-   Configurable transcript chunking.
-   Sentence embeddings and FAISS vector search.
-   BM25 keyword retrieval.
-   Hybrid retrieval with Reciprocal Rank Fusion (RRF).
-   Cross-Encoder reranking.
-   LLM question answering grounded in retrieved transcript evidence.
-   Answers with source video and clickable timestamps.
-   Explicit insufficient-evidence responses.
-   Basic conversation sessions.
-   Automated tests and evaluation scripts.

### Educational features

-   Short and detailed lecture summaries.
-   Topic-wise study notes.
-   Important definitions and equations.
-   MCQ and quiz generation with explanations.
-   Beginner, intermediate, and advanced explanations.
-   Follow-up question handling.
-   Multi-video question answering.
-   Saved notes and quiz attempts.

### Advanced/future features

-   Keyframe extraction and slide OCR.
-   Audio/video multimodal retrieval.
-   Multilingual transcript support.
-   Personalized revision recommendations.
-   Knowledge graph of concepts across lectures.
-   More advanced agent workflows, only where they add measurable value.

Build the must-have features before attempting future extensions.

------------------------------------------------------------------------

## 3. Recommended technology stack

  ------------------------------------------------------------------------------------------
  Layer                   Recommended technology                     Purpose
  ----------------------- ------------------------------------------ -----------------------
  Frontend                React, TypeScript, Vite                    Interactive learning
                                                                     interface

  Styling                 Tailwind CSS                               Responsive UI

  Backend                 Python, FastAPI                            API and application
                                                                     services

  Validation              Pydantic                                   Request and response
                                                                     validation

  ORM                     SQLAlchemy                                 Database access

  Database                PostgreSQL                                 Users, videos,
                                                                     transcripts, chunks,
                                                                     sessions

  Embeddings              Sentence Transformers                      Text vector
                                                                     representations

  Initial embedding       `sentence-transformers/all-MiniLM-L6-v2`   Lightweight baseline
  baseline                                                           model

  Vector index            FAISS                                      Dense similarity
                                                                     retrieval

  Sparse retrieval        BM25 / `rank-bm25`                         Keyword retrieval

  Fusion                  Reciprocal Rank Fusion                     Combine ranked
                                                                     retrieval lists

  Reranking               Sentence Transformers Cross-Encoder        Candidate relevance
                                                                     scoring

  LLM                     Gemini API initially                       Answer and
                                                                     learning-content
                                                                     generation

  LLM integration         Provider abstraction                       Keep model provider
                                                                     replaceable

  Evaluation              Custom IR metrics and Ragas                Retrieval and
                                                                     generation evaluation

  Backend tests           Pytest                                     Unit and integration
                                                                     tests

  Frontend tests          Vitest                                     UI and component tests

  Deployment              Docker, Docker Compose                     Reproducible deployment

  Optional cache          Redis                                      Later performance
                                                                     optimization
  ------------------------------------------------------------------------------------------

### Architecture principles

-   Keep the RAG engine independent of the frontend.
-   Keep LLM provider code behind an interface.
-   Keep embedding model selection configurable.
-   Store source text and metadata separately from FAISS indexes.
-   Do not put API keys in source code or frontend bundles.
-   Do not introduce Redis, agents, microservices, or extra
    infrastructure until there is a demonstrated need.
-   Use asynchronous processing for long-running ingestion jobs where
    appropriate.

------------------------------------------------------------------------

## 4. High-level architecture

``` text
                         FRONTEND
                React + TypeScript + Vite
                           |
                           v
                     FastAPI Backend
                           |
             +-------------+-------------+
             |                           |
             v                           v
      Video Ingestion              Chat / Learning APIs
             |                           |
             v                           v
      YouTube Metadata              Query Processing
      Transcript Extraction               |
      Transcript Cleaning                 v
             |                    Query Rewriting
             v                           |
      Timestamp-aware                     v
         Chunking                 Dense + Sparse Retrieval
             |                           |
             v                           v
      Embedding Model              FAISS + BM25
             |                           |
             v                           v
         FAISS Index                 RRF Fusion
                                         |
                                         v
                                Cross-Encoder Reranker
                                         |
                                         v
                                  Context Selection
                                         |
                                         v
                                  LLM Generation
                                         |
                                         v
                              Evidence / Citation Checks
                                         |
                                         v
                             Answer + Video Timestamps

       PostgreSQL: users, videos, transcripts, chunks,
                   sessions, messages, notes, quizzes

       Evaluation: benchmark dataset, IR metrics,
                   faithfulness, latency and cost
```

------------------------------------------------------------------------

## 5. Stage-by-stage implementation plan

Claude Code must implement one stage at a time. Each stage ends with
tests, documentation updates, a summary, and a Git checkpoint.

### Stage 0 --- Requirements and architecture

**Goal:** Establish a clear design before writing application code.

Tasks: - Inspect the repository and current environment. - Finalize
requirements and feature priorities. - Design frontend and backend
boundaries. - Design ingestion and RAG data flows. - Design database
entities and relationships. - Identify API endpoints. - Identify
external service constraints and risks. - Define testing and evaluation
strategy. - Create permanent Claude Code instructions.

Required documents: - `CLAUDE.md` - `DEVELOPMENT_PLAN.md` -
`ARCHITECTURE.md` - `TASKS.md` - `DATABASE_SCHEMA.md` -
`TECHNICAL_DECISIONS.md`

**Acceptance criteria:** - Architecture is documented. - Data models and
service boundaries are clear. - Technical decisions include rationale
and alternatives. - No full application implementation has been
attempted prematurely.

### Stage 1 --- Full-stack foundation

**Goal:** Create a running backend and frontend skeleton.

Tasks: - Initialize FastAPI. - Initialize React, TypeScript, and Vite. -
Configure Tailwind CSS. - Configure PostgreSQL and SQLAlchemy. - Add
Pydantic schemas. - Add environment configuration. - Add structured
logging. - Add health-check endpoint. - Add Docker and Docker Compose. -
Create basic dashboard navigation and page shells.

**Acceptance criteria:** - Backend starts successfully. - Frontend
starts and builds successfully. - Database connection works. - Health
endpoint returns a valid response. - Secrets are excluded from Git. -
Basic tests pass.

### Stage 2 --- YouTube ingestion

**Goal:** Convert a supported YouTube URL into structured transcript
data.

Tasks: - Validate URL and extract video ID. - Retrieve available
metadata. - Retrieve captions/transcripts through permitted methods. -
Preserve segment text, start time, and duration. - Normalize transcript
structure. - Handle missing captions and unsupported languages. - Handle
inaccessible, private, restricted, or malformed videos. - Store video
and transcript metadata. - Avoid duplicate ingestion.

Example transcript segment:

``` json
{
  "text": "Gradient descent is an optimization algorithm.",
  "start": 120.5,
  "duration": 5.2
}
```

**Acceptance criteria:** - Valid supported URLs are processed. - Invalid
URLs return useful errors. - Timestamps survive storage and retrieval. -
Missing captions are handled explicitly. - No restricted access is
bypassed. - Tests cover normal and failure cases.

**Important:** Do not assume every public YouTube video exposes
downloadable captions. Follow YouTube API requirements and applicable
platform terms. Use speech-to-text only for audio the application is
authorized to process.

### Stage 3 --- Chunking and embeddings

**Goal:** Build a searchable representation of transcript content.

Implement and compare:

1.  Fixed-size chunking.
2.  Sentence-based chunking.
3.  Semantic chunking.
4.  Timestamp-aware chunk boundaries.

Start with a configurable baseline such as 400 tokens and 80-token
overlap. Treat these as initial experimental values, not universal
optimal settings.

Each chunk should retain:

``` json
{
  "chunk_id": "video_001_chunk_001",
  "video_id": "video_001",
  "text": "Gradient descent updates model parameters...",
  "start_time": 120.5,
  "end_time": 180.0,
  "topic": "Gradient Descent"
}
```

Tasks: - Load a configurable Sentence Transformer. - Generate embeddings
in batches. - Normalize embeddings when using inner-product search as
cosine similarity. - Create FAISS index. - Map FAISS IDs to persistent
chunk IDs. - Save and reload indexes. - Handle index updates and
embedding model versioning.

**Acceptance criteria:** - Chunk boundaries are tested. - Timestamp
metadata is preserved. - Embedding dimensions are validated. - FAISS
index can be saved and loaded. - Similarity search returns valid chunk
records.

### Stage 4 --- Baseline RAG

**Goal:** Build the first complete question-answering pipeline.

``` text
Question
  -> Query embedding
  -> FAISS retrieval
  -> Top-K chunks
  -> Context construction
  -> LLM generation
  -> Answer with source references
```

Tasks: - Implement query processing. - Retrieve top-K transcript
chunks. - Build context-aware prompts. - Integrate Gemini through an LLM
provider interface. - Generate answers from retrieved evidence. - Return
source video and timestamp metadata. - Support conversation sessions. -
Respond clearly when evidence is insufficient. - Add mocked-provider
integration tests.

**Acceptance criteria:** - A user can ask questions about one ingested
video. - Answers contain source references. - Timestamps come from
stored metadata, not LLM invention. - Insufficient evidence produces an
explicit fallback. - Tests cover answer and error flows.

### Stage 5 --- Advanced retrieval

**Goal:** Improve retrieval quality and make the central ML engineering
contribution.

Implement separate configurable strategies:

-   `vector`
-   `bm25`
-   `hybrid`
-   `hybrid_reranked`

Dense retrieval: - Embed the query. - Search FAISS. - Return candidate
chunks.

Sparse retrieval: - Tokenize query and transcript chunks consistently. -
Build BM25 index. - Retrieve keyword-relevant chunks.

Fusion: - Combine ranked results using Reciprocal Rank Fusion.

\[
RRF(d)=`\sum`{=tex}\_{j=1}\^{M}`\frac{1}{k_0+\operatorname{rank}_j(d)}`{=tex}
\]

Reranking: - Pass query and candidate chunk pairs to a Cross-Encoder. -
Rank candidates by relevance. - Select final context under a
configurable context budget.

Also implement: - Query rewriting for follow-up questions. - Video and
metadata filters. - Configurable top-K and reranking candidate counts. -
Retrieval score and latency logging.

**Acceptance criteria:** - Baseline retrieval remains available. - Each
strategy can be selected by configuration. - Fusion and reranking are
tested independently. - Retrieval results retain source metadata. - No
performance improvement is claimed without benchmark evidence.

### Stage 6 --- Educational intelligence

**Goal:** Turn the RAG engine into a useful learning assistant.

Implement:

**A. Summaries** - Short summary. - Detailed summary. - Section-wise
summary. - Important concepts and formulas.

**B. Study notes** - Topic. - Definition. - Explanation. - Mathematical
formulation. - Example. - Applications. - Key points. - Source
timestamps.

**C. Quizzes** - MCQs. - Difficulty levels. - Correct answers. -
Explanations. - Supporting transcript references.

**D. Adaptive explanations** - Beginner. - Intermediate. - Advanced.

**E. Learning sessions** - Follow-up questions. - Saved notes. - Quiz
attempts. - Session history.

Use validated structured outputs. Ground claims in the transcript unless
the user explicitly requests external knowledge.

**Acceptance criteria:** - Each feature has API and service tests. -
Invalid LLM output is handled. - Source references are retained where
applicable. - Conversation history is bounded and managed deliberately.

### Stage 7 --- Multi-video RAG

**Goal:** Allow questions across a selected collection of educational
videos.

Tasks: - Ingest multiple videos. - Create collections or learning
workspaces. - Filter retrieval by selected videos. - Retrieve across
videos. - Generate answers with multiple source references. - Preserve
the correct timestamp for each source. - Deduplicate repeated videos. -
Support conversation context across the selected collection.

Example question:

"Compare CNN, RNN, and Transformers based on these three lectures."

**Acceptance criteria:** - Retrieval respects selected video filters. -
Answers cite the correct source videos. - Timestamps are associated with
the correct video. - Cross-video tests cover relevant and irrelevant
sources.

### Stage 8 --- Evaluation and experiments

**Goal:** Produce reproducible evidence about system quality.

Create a manually reviewed benchmark containing: - Video ID. -
Question. - Expected answer. - Relevant chunk IDs. - Answerability
label. - Reference timestamps. - Question category.

Suggested initial dataset: - 20--30 educational videos. - Approximately
200 reviewed questions. - Answerable, unanswerable, factual, conceptual,
mathematical, comparative, and multi-hop questions.

Split evaluation data by video to reduce leakage between development and
final test sets.

Experiments:

1.  Fixed-size vs sentence-based vs semantic chunking.
2.  Embedding model comparison.
3.  Vector search vs BM25.
4.  Vector search vs hybrid search.
5.  Hybrid search vs hybrid + reranking.
6.  Basic prompt vs grounded prompt.
7.  Answer validation and unanswerable-question handling.

Metrics:

\[ Recall@K = `\frac{\text{Relevant retrieved chunks}}`{=tex}
{`\text{Total relevant chunks}`{=tex}} \]

\[ Precision@K = `\frac{\text{Relevant retrieved chunks}}{K}`{=tex} \]

\[ MRR =
`\frac{1}{Q}`{=tex}`\sum`{=tex}\_{i=1}\^{Q}`\frac{1}{rank_i}`{=tex} \]

Also calculate: - NDCG@K. - Answer faithfulness. - Answer relevance. -
Timestamp accuracy. - Retrieval latency. - Total response latency. -
Token usage and estimated API cost.

Create CSV/JSON results and charts. Keep model versions, configurations,
dataset versions, and experiment settings.

**Acceptance criteria:** - Benchmark questions have reviewed ground
truth. - Metrics are calculated reproducibly. - Results are not
fabricated. - Limitations and failure cases are documented. - Ablation
experiments show the contribution of individual retrieval components.

### Stage 9 --- Final UI, integration, and deployment

**Goal:** Deliver a polished, tested application.

Frontend pages: 1. Dashboard. 2. Video library. 3. Add video. 4. Video
learning workspace. 5. AI chat. 6. Lecture summary. 7. Study notes. 8.
Quiz and assessment. 9. Multi-video workspace. 10. Evaluation dashboard.
11. Settings.

Video workspace: - Video player. - Transcript viewer. - Clickable
timestamps. - Chat panel. - Summary panel. - Notes panel. - Quiz panel.

Final tasks: - Complete API integration. - Add loading, empty, and error
states. - Verify timestamp navigation. - Run backend and frontend
tests. - Verify database migrations. - Verify Docker Compose. - Add
`.env.example`. - Review `.gitignore`. - Check secrets and input
validation. - Complete README and API documentation. - Add architecture
diagram and screenshots. - Verify deployment only if deployment is
actually performed.

**Acceptance criteria:** - Frontend production build passes. - Backend
tests pass. - Main user journeys work end to end. - Docker environment
starts correctly. - Setup instructions are reproducible. - Known
limitations are documented.

------------------------------------------------------------------------

## 6. Suggested repository structure

``` text
youtube-intelligence/
├── CLAUDE.md
├── README.md
├── DEVELOPMENT_PLAN.md
├── ARCHITECTURE.md
├── TASKS.md
├── DATABASE_SCHEMA.md
├── TECHNICAL_DECISIONS.md
├── requirements.txt
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── api/
│   │   ├── ingestion/
│   │   ├── preprocessing/
│   │   ├── chunking/
│   │   ├── embeddings/
│   │   ├── retrieval/
│   │   ├── rag/
│   │   ├── education/
│   │   ├── database/
│   │   └── evaluation/
│   └── tests/
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   └── types/
│   └── package.json
│
├── data/
│   ├── raw/
│   ├── processed/
│   └── evaluation/
│
├── experiments/
│   ├── chunking_comparison/
│   ├── embedding_comparison/
│   └── retrieval_comparison/
│
└── docs/
    ├── diagrams/
    ├── reports/
    └── screenshots/
```

Keep large datasets, model files, secrets, and generated indexes out of
Git unless there is a specific reason to version them. Document how to
reproduce them.

------------------------------------------------------------------------

## 7. Eight-to-ten-week schedule

  Week    Main work    Milestone
  ------- ------------ -------------------------------------------
  1       Stage 0--2   Architecture and transcript ingestion
  2       Stage 3      Chunking, embeddings, FAISS
  3       Stage 4      Working baseline RAG
  4--5    Stage 5      Hybrid search and reranking
  6       Stage 6--7   Educational features and multi-video
  7--8    Stage 8      Benchmarking and experiments
  9--10   Stage 9      UI integration, deployment, documentation

Adjust the schedule based on actual test results and integration
complexity.

------------------------------------------------------------------------

## 8. Claude Code operating instructions

Use Claude Code as a stage-wise autonomous engineering agent.

### Master instruction

``` text
You are the principal engineer responsible for building
YouTube Intelligence.

Read CLAUDE.md and all existing project documentation
before making changes.

Work on one approved development stage at a time.

For every stage:
1. Inspect the current repository.
2. Write a concise implementation plan.
3. Reuse existing working modules.
4. Implement the stage.
5. Run relevant tests.
6. Fix discovered issues.
7. Run integration checks.
8. Update documentation and TASKS.md.
9. Summarize files changed, features completed,
   tests run, results, and known limitations.

Do not claim completion without verification.
Do not fabricate test results or benchmark scores.
Do not expose API keys or secrets.
Do not bypass YouTube access restrictions.
Do not perform destructive operations without approval.

Work autonomously on routine coding and debugging.
Ask before public deployment, spending money,
destructive database changes, or exposing private data.

Do not begin the next stage until the current stage
has passed its acceptance criteria and I approve it.
```

### Stage 0 prompt

``` text
Execute Stage 0 from PLAN.md.

Inspect the repository, design the complete architecture,
database schema, API boundaries, RAG flow, security approach,
testing strategy, and technical decisions.

Create:
CLAUDE.md
DEVELOPMENT_PLAN.md
ARCHITECTURE.md
TASKS.md
DATABASE_SCHEMA.md
TECHNICAL_DECISIONS.md

Do not build the complete application yet.
Present the architecture and wait for approval.
```

### Prompts for subsequent stages

Use this template and replace the stage number:

``` text
Read PLAN.md, CLAUDE.md, DEVELOPMENT_PLAN.md,
ARCHITECTURE.md, and TASKS.md.

Execute Stage [NUMBER] from PLAN.md.

Follow the stage requirements and acceptance criteria.

Inspect existing code before editing.
Preserve working functionality.
Implement the complete stage.
Run tests and fix failures.
Update documentation and task status.

At the end, report:
- Files created or modified.
- Features implemented.
- Tests executed and actual results.
- Known limitations.
- Acceptance criteria passed or failed.
- Recommended next action.

Do not begin another stage automatically.
```

------------------------------------------------------------------------

## 9. Git checkpoint strategy

Create a Git commit after every completed stage.

Suggested commits:

``` text
chore: initialize project architecture
feat: add full-stack foundation
feat: implement youtube ingestion
feat: add timestamp-aware chunking
feat: implement embedding and faiss retrieval
feat: build baseline rag pipeline
feat: implement hybrid retrieval and reranking
feat: add educational intelligence features
feat: add multi-video rag
test: add rag evaluation framework
feat: complete application and deployment
```

Use feature branches for substantial experimental work. Review changes
before merging.

------------------------------------------------------------------------

## 10. Definition of a successful project

The project is complete when a student can:

1.  Add a supported educational YouTube video.
2.  Process its transcript and timestamps.
3.  Ask a conceptual or factual question.
4.  Receive an answer grounded in relevant transcript segments.
5.  Open the cited timestamp in the original video.
6.  Generate lecture summaries and study notes.
7.  Generate quizzes with explanations.
8.  Ask questions across multiple selected lectures.
9.  Receive an explicit response when the video lacks sufficient
    evidence.

The engineering work should also demonstrate:

-   Reproducible hybrid retrieval.
-   Measured retrieval performance.
-   Source-grounded answer generation.
-   Automated tests.
-   Documented architecture.
-   Reproducible setup and deployment.

------------------------------------------------------------------------

## 11. First-day action checklist

-   [ ] Install and authenticate Claude Code.
-   [ ] Create the `youtube-intelligence` directory.
-   [ ] Initialize Git.
-   [ ] Open the directory in VS Code.
-   [ ] Save this file as `PLAN.md` in the repository root.
-   [ ] Paste the Claude Code master instruction.
-   [ ] Execute Stage 0.
-   [ ] Review architecture and approve Stage 1.

**First milestone:** A documented architecture and a running full-stack
foundation.

**Final engineering principle:** Build a reliable baseline first,
improve retrieval through measurable experiments, and add educational
features on top of the validated RAG engine. Do not optimize for the
number of features; optimize for correctness, retrieval quality,
reproducibility, and a useful student experience.
