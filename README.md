# YouTube Intelligence

[![CI](https://github.com/ayushkumar9122006/video-rag-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/ayushkumar9122006/video-rag-assistant/actions/workflows/ci.yml)

Turn a video into a transcript, then ask it questions. Every answer shows you the exact moments it comes from.

Long lectures are hard to search. You remember that something was explained, but not where. General chatbots answer from memory, sometimes wrongly, and cannot point to the lecture. This app answers only from the transcripts you give it. Every claim links to the moment it was said, and when the video does not cover a question, the app says so.

![A lecture beside its chat. The answer cites moments in the video.](docs/screenshots/workspace.png)

**What it does**

- Writes a transcript from a YouTube link, a file link, or an uploaded video, audio file, or photo, including text on screen
- Chats with one video or several, at beginner, intermediate, or advanced level
- Cites moments you can click to play
- Makes summaries, study notes, quizzes, and comparisons, all with citations
- Keeps a library, collections, and your own notes
- Compares four search strategies on a benchmark, with the results shown in the app

**Contents:** [Screenshots](#screenshots) · [Quick start](#quick-start) · [Workflows](#workflows) · [How answers work](#how-answers-work) · [Results](#results) · [Limitations](#limitations) · [Contributing](#contributing)

It runs on your computer for one user. **It has no login, so do not put it on the public internet** ([TD-14](TECHNICAL_DECISIONS.md#td-14-single-local-user)).

## Screenshots

### Add a video
![Form with a link field, a file field, and a choice of transcript language](docs/screenshots/add-video.png)

### AI transcript and cited answers
A short test video made for this project. The transcript holds both the speech and the slide's text.

![An uploaded video, its AI transcript with download and copy buttons, and a cited answer](docs/screenshots/ai-transcript.png)

### Study tools and evaluation
| Compare videos | Take a quiz | See the experiments |
|---|---|---|
| ![Comparison of two lectures](docs/screenshots/multi-video.png) | ![A marked quiz with cited explanations](docs/screenshots/quiz.png) | ![Chart of an experiment with confidence intervals](docs/screenshots/evaluation.png) |

## Quick start

You need Docker and, for answers, a [Gemini API key](https://aistudio.google.com/apikey). Without a key, adding videos and searching still work.

```bash
cp .env.example .env        # then put your key after LLM_API_KEY=
```
```bash
docker compose up --build
```

Open http://localhost:8080. The first start downloads about 200 MB of models.

To add a video, paste a YouTube link or a direct link to a video, audio, or image file, or upload the file. Google's Gemini then writes the transcript, in the spoken language or in English, including text shown on screen. You can download or copy the full transcript. For a YouTube video you can upload your own SRT, VTT, or JSON captions instead.

**About AI transcripts** ([TD-18](TECHNICAL_DECISIONS.md#td-18-transcripts-written-by-gemini)):

- The times are approximate, and the words can contain mistakes. In [one trial](EXPERIMENTS.md#ai-transcript-trial) on one Hindi video, the default model put all six chapters within 5 seconds of where the video lists them. A lighter model drifted by almost 20 minutes, so think twice before changing `MEDIA_MODEL`.
- The video or file is sent to Google, and may use up quota or cost money. The default model has a lower limit than the light one: if the app says the limit was reached, wait, or set `MEDIA_MODEL=gemini-3.5-flash-lite` and accept weaker times on long videos.
- YouTube videos must be public. Web pages with a player, other than YouTube, are not supported.
- YouTube links use a Gemini feature that Google does not document. If it changes, transcripts from links may stop working.
- Tried for real: a YouTube link, and a short video, sound file, and photo (the last three also inside Docker). **Not tried:** files over 14 MB, and downloading from another website.

<details>
<summary>Run without Docker</summary>

You need Python 3.12 or later with [uv](https://docs.astral.sh/uv/), Node 22, and PostgreSQL 16 with a role and database named `yti` (password `yti`).

```bash
cd backend && uv sync && uv run alembic upgrade head
```
```bash
cd backend && uv run uvicorn app.main:app --reload
```
```bash
cd backend && uv run python -m app.worker
```
```bash
cd frontend && npm ci && npm run dev
```

Open http://localhost:5173.
</details>

## Configuration

Settings are environment variables, or lines in `.env`, which Git ignores.

| Variable | Default | Meaning |
|---|---|---|
| `LLM_API_KEY` | – | Key for the language model. Stays on the server |
| `LLM_MODEL` | `gemini-3.5-flash-lite` | Model name |
| `LLM_BASE_URL` | Gemini | Any OpenAI-compatible endpoint |
| `DATABASE_URL` | local `yti` | PostgreSQL connection |
| `GEMINI_API_KEY` | – | Key for AI transcripts. Empty: `LLM_API_KEY`, if that is a Gemini key |
| `MEDIA_MODEL` | `gemini-3.5-flash` | Gemini model that writes transcripts |
| `MAX_MEDIA_BYTES` | 1 GB | Largest uploaded or downloaded file |
| `TRANSCRIPT_AUTOFETCH_ENABLED` | `false` | Fetch YouTube captions, unofficially ([TD-03](TECHNICAL_DECISIONS.md#td-03-transcript-sources)) |

Search and chunking options are on the Settings page. On Google's free tier, prompts may be used to improve Google's products.

## Workflows

### From a video to a transcript

```mermaid
flowchart TD
  A{"What did you give?"} -->|"YouTube link"| Y["Gemini reads the link"]
  A -->|"File or direct file link"| S{"Over 14 MB?"}
  S -->|no| I["Sent with the request"]
  S -->|yes| U["Uploaded to Google, then deleted"]
  A -->|"Your own captions"| C["SRT, VTT, or JSON: exact times"]
  Y & I & U --> T["Timed lines of speech and screen text"]
  T & C --> X["Background job builds the search index"] --> R["Ready"]
```

### From a question to an answer

```mermaid
flowchart LR
  T["Transcript"] --> C["Chunks<br/>400 tokens"] --> E["MiniLM vectors"] --> F[["FAISS"]]
  C --> B["BM25"]
  Q["Question"] --> F & B --> R["Rank fusion"] --> P["Best passages"] --> L["Language model"]
  L --> V{"Quotes found<br/>in transcript?"} -->|yes| A["Answer with timestamps"]
  V -->|no, twice| X["Not enough evidence"]
```

## How answers work

1. **Prepare.** Captions become sentences, then overlapping chunks. Every character stays linked to its transcript line, so an answer's time is looked up, not produced by the model that answers. In AI transcripts the stored times are themselves estimates.
2. **Embed.** MiniLM reads at most 254 tokens, so longer chunks are embedded as overlapping windows. Without this, a third of each chunk would silently be ignored.
3. **Search.** Dense vectors find similar meaning and BM25 finds exact terms. Reciprocal Rank Fusion merges the two rankings. A cross-encoder can rerank the result.
4. **Answer.** The model receives numbered passages and must return claims, each with a source number and an exact quote.
5. **Check.** The server looks for each quote in the passage it names and takes the time from there. The model never supplies a timestamp. A failed check gets one retry, and then the answer is withheld.

These checks prove that a quote is real, not that the claim follows from it. That is measured separately.

**Built with** FastAPI, SQLAlchemy, PostgreSQL, FAISS, Sentence Transformers, React, TypeScript, and Tailwind. There is no LangChain. Details are in [ARCHITECTURE.md](ARCHITECTURE.md).

### The maths

| | |
|---|---|
| Similarity | $\cos(q,d)=\dfrac{q\cdot d}{\lVert q\rVert\,\lVert d\rVert}$, equal to the inner product because vectors are normalised. A chunk scores as its best window |
| BM25 | $\sum_{t\in q}\mathrm{IDF}(t)\,\dfrac{f(t,d)\,(k_1+1)}{f(t,d)+k_1\left(1-b+b\,\lvert d\rvert/\overline{\lvert d\rvert}\right)}$ with $k_1=1.5$, $b=0.75$ |
| Rank fusion | $\mathrm{RRF}(d)=\sum_j \dfrac{1}{60+\mathrm{rank}_j(d)}$ |
| Ranking quality | $\mathrm{NDCG@}K=\dfrac{1}{\mathrm{IDCG}}\sum_{i=1}^{K}\dfrac{\mathrm{rel}_i}{\log_2(i+1)}$, $\quad\mathrm{MRR}=\dfrac{1}{\lvert Q\rvert}\sum_q\dfrac{1}{\mathrm{rank}_q}$ |

## Results

An AI model wrote the 212 benchmark questions after reading the transcripts. The project owner reviewed them all and marked each one correct. Settings were chosen on 6 lectures. The numbers below come from 14 others, searched together, with 139 answerable questions.

| Search | Labelled moments found | MRR | Mean time |
|---|---|---|---|
| Vector | 88% | 0.70 | 14 ms |
| BM25 | 92% | 0.80 | under 1 ms |
| **Hybrid** (default) | **96%** | **0.81** | 14 ms |
| Hybrid, reranked | 93% | 0.76 | 1,014 ms |

The gain of hybrid over vector search is conclusive: 8 points, with a 95% interval of 4 to 12. Embedding long chunks in windows instead of cutting them off gains 6 points. The questions share wording with the lectures, which favours BM25 and hybrid search.

On a sample of 48 questions, the app answered 28 of the 30 answerable ones and declined all 18 that the lectures do not cover. A language model judge found every claim supported by its passage. Simpler prompts did equally well, so this sample does not show that the checks improve answers. A question took 1.7 seconds on average and cost about $0.001 at list prices.

The method, every experiment, and the known biases are in [EXPERIMENTS.md](EXPERIMENTS.md), and the app shows the results on its Evaluation page.

## API

The backend serves a REST API under `/api/v1`. Interactive documentation is at http://localhost:8080/api/v1/docs, and the contract is in [docs/openapi.json](docs/openapi.json).

| Path | Purpose |
|---|---|
| `/videos`, `/videos/{id}/transcript` | Library and transcripts |
| `/videos/upload`, `/videos/link`, `/videos/{id}/transcribe` | AI transcripts |
| `/search` | Passages without an answer |
| `/sessions`, `/sessions/{id}/messages` | Chat |
| `/materials`, `/materials/{id}/attempts` | Summaries, notes, comparisons, quizzes |
| `/collections`, `/notes`, `/settings` | Organising and preferences |
| `/evaluation/experiments` | Recorded results |
| `/health/ready` | Status of the database, worker, and storage |

## Limitations

- The benchmark questions were written by an AI model and checked by one person. They share wording with the lectures, which favours keyword search.
- AI transcripts have approximate times and can be wrong. Uploaded captions are exact.
- Uploaded captions hold speech only. AI transcripts add on-screen text, but not diagrams or actions.
- Answers and quizzes can still misread a passage. Check the linked moment for anything important.
- Search quality was tested with English captions only.

**Possible next steps:** trying large files and other websites, official captions for videos you own, descriptions of diagrams, and accounts.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for setup, checks, and project rules.

### Checks

```bash
cd backend && uv run ruff check . && uv run mypy app && uv run pytest -n 3
```
```bash
cd frontend && npm test && npm run build
```

`RUN_MODEL_TESTS=1` adds tests with the real models. `RUN_LIVE_TESTS=1 LIVE_LLM_API_KEY=…` adds one call to the language model. Run `git config core.hooksPath .githooks` once, so that commits and pushes are scanned for secrets.

With the app running and Playwright installed, `node scripts/e2e.mjs` tries the main features in a browser, and `node scripts/a11y.mjs` audits accessibility.

| Document | Contents |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md), [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) | How it is built |
| [TECHNICAL_DECISIONS.md](TECHNICAL_DECISIONS.md) | Choices and rejected alternatives |
| [EXPERIMENTS.md](EXPERIMENTS.md) | Method and all results |
| [REFERENCE_ANALYSIS.md](REFERENCE_ANALYSIS.md) | Study of three similar projects |
| [PLAN.md](PLAN.md), [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md), [TASKS.md](TASKS.md), [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md) | Requirements and progress |

## Credits

Transcripts used in the benchmark come from [3b1b/captions](https://github.com/3b1b/captions) and are not included, because that repository has no licence. The lectures shown in the screenshots are by 3Blue1Brown; the binary search video was made for this project.
