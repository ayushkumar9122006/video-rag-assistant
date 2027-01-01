# Development log

## 2026-12-25: Stage 0

**Done.** Read the plan and three reference repositories. Wrote the design documents. No application code.

**Environment.** Python 3.13, Node 22, PostgreSQL 16 binaries, 4 CPUs, 15 GB RAM, no GPU. PyPI, npm, and the Gemini API host respond.

**Limits found.**
- YouTube, Hugging Face, and the PyTorch index were blocked by the network policy at first. The owner allowed them during Stage 0. Hugging Face also needs its download host, `us.aws.cdn.hf.co`.
- The Docker daemon is not running by default. Starting `dockerd` by hand works; image pulls and builds are not yet tested.
- No Gemini key is set.

**Checks run.**
- Reproduced four reference defects by calling the original functions: unvalidated citations, destructive cleaning, loose URL parsing, and dropped short sentences.
- Reproduced a fifth with `react-markdown` 9.0.1: custom `seek:` links are stripped.
- Confirmed from the published model files: MiniLM `max_seq_length` is 256, and the cross-encoder limit is 512. Its default output is a raw score, not a probability.
- Confirmed that oEmbed returns a title and channel, and that the MiniLM weights download.
- Did not test automatic transcript fetching; it awaits the TD-03 decision.
- Did not run the reference applications or their test suites.

**Main findings.**
- MiniLM truncates at 256 word pieces, so the planned 400-token chunks need windowed embedding (TD-05).
- Chunk-ID labels cannot compare chunking strategies; time spans can (TD-12).
- Official APIs cannot supply captions for other people's videos (TD-03).

## 2026-12-25: Stage 1

**Done.** FastAPI app with one error format, JSON logs, and health checks. Migrations. A PostgreSQL job queue with leases, retries, and protection against stale workers. React shell with a live system status. Docker files, CI, and a secret scan on commit and push.

**Fixed.** The secret scanner matched a blank placeholder across a line break; its own test caught it.

## 2026-12-25: Stage 2

**Done.** URL parsing with a host allowlist, oEmbed metadata, SRT/VTT/JSON upload, optional automatic fetching (off by default), typed errors, duplicate handling. Library, Add Video, and workspace pages; clicking a transcript time seeks the player.

**Verified.** 83 backend and 13 frontend tests. oEmbed was checked live. **Not verified:** automatic transcript fetching against YouTube; its error handling is tested with the library's own exceptions.

## 2026-12-25: Stage 3

**Done.** Sentence building that works with and without punctuation; fixed, sentence, and semantic chunkers; windowed embedding that refuses to truncate; one exact FAISS index per video with atomic writes, checksums, and automatic repair. Re-indexing keeps earlier configurations.

**Fixed.** Property-based testing found that overlap could produce a chunk lying entirely inside the previous one when the next sentence did not fit. A regression test covers it.

**Verified.** 112 backend tests, including one with the real MiniLM model. Downloading models in the development environment needs `HF_HUB_DISABLE_XET=1`, because Hugging Face's Xet host is blocked there.

## 2026-12-25: Stage 4

**Done.** An LLM interface with an OpenAI-compatible adapter and a scripted fake for tests. The answer pipeline labels sources, asks for claims with quotes, finds each quote in the transcript, and takes the time from that segment. One repair attempt, then the answer is withheld with a reason. Chat sessions with clickable citations.

**Verified.** Answers were checked live against Gemini, including declining questions the lecture does not cover.

## 2026-12-25: Stage 5

**Done.** BM25, Reciprocal Rank Fusion, cross-encoder reranking, and four strategies behind one function. Follow-up questions are rewritten before searching. Every answer keeps a trace with each passage's rank and score per stage.

**Fixed.** `ON CONFLICT` with bound values fails once PostgreSQL switches to a generic query plan, so uploads would have returned 500 after a few requests. The index condition is now literal SQL, with a regression test.

## 2026-12-25: Stage 6

**Done.** Summaries at three lengths, generated notes, quizzes with hidden answers and shuffled options, three explanation levels, and personal notes. All study material is made from whole transcripts by background jobs.

**Fixed.** A slow model call could outlive the job's lease and be run twice; a background thread now renews the lease. Uploading 144 real caption files showed that 10 contain a cue that ends before it starts. Such cues keep their start time and get zero duration. One older test expected them to be rejected and was changed to match; negative durations in JSON uploads are still rejected.

## 2026-12-25: Stage 7

**Done.** Collections, chat and study material over several videos, and comparisons. Each selected video keeps a place in the results. A statement about one video may cite only that video.

**Fixed.** Source chips did not name their video when several were selected. The HTTP client treated a valid `null` response as an error.

**Verified.** 11 steps in a real browser against the running app, with real models: upload, indexing, chat, citation seek, summary, quiz, multi-video chat, and settings. Video playback itself is **not verified**, because the development environment blocks YouTube's media hosts.

## 2026-12-26: Stage 8

**Done.** 212 questions on 20 lectures, a runner, eight experiments, and a results page. Settings were chosen on 6 lectures and reported on 14 others. Results and biases are in [EXPERIMENTS.md](EXPERIMENTS.md).

**Changed.** The default search is now `hybrid` without reranking, and very weak matches are declined before the language model is called.

**Fixed.** The first trial of E7 looked perfect because the provider's rate limit had silently dropped a third of the answers. The runner now paces its requests, saves replies, and reports what it leaves out. The recorded run left out nothing.

**Not done.** No person has reviewed the questions, so all results are preliminary.

## 2026-12-26: Stage 9

**Verified.** Backend tests including the real models and one live model call, frontend tests, and an 11-step browser run against the app, with a check that no page overflows on a phone. Both Docker images build. In the full Compose stack, migrations, health checks, upload, indexing, search, the results page's API, a restart, and running as a non-root user all worked.

**Changed.** The `uv` image comes from Docker Hub instead of GitHub's registry, because the latter is blocked in the development environment.

**Not verified.** Video playback and thumbnails, automatic transcript fetching, and, inside Docker, model downloads and language model answers. The development network blocks or cannot route these.

## 2027-01-01: Accessibility audit

**Done.** `scripts/a11y.mjs` runs axe-core (WCAG 2.2 A and AA) on all pages and workspace tabs, in light and dark mode and at 1280, 375, and 320 px. It also checks keyboard focus, page titles, input borders, and sideways scrolling, which axe does not.

**Fixed.** Every page had the same title. Focus stayed behind when the page changed, and was lost after marking a quiz or saving a note. Screen readers were not told when an answer, a summary, or a search index was ready. Input borders had a contrast of 1.4 instead of 3. Wide tables and charts could not be scrolled by keyboard. Confidence intervals appeared only on mouse hover; they are now in the table. Timestamp labels did not match their visible text. The settings page said that reranking is usually more accurate, which our results do not support.

**Added.** `scripts/review_sheet.py` writes a page for reviewing the benchmark questions.

**Not verified.** Use with a real screen reader, and the accessibility of YouTube's own player.

## 2027-01-01: Benchmark review

**Done.** The owner reviewed the 212 questions and marked every one correct. All experiments were rerun. Every retrieval score is unchanged; timings differ, with reranked search at about 1 s on average against 0.7 s before. The answer-quality run reused saved model replies.

## 2027-01-01: AI transcripts

**Done.** At the owner's request, Gemini writes transcripts from YouTube links, direct file links, and uploaded video, audio, and photos (TD-18). The transcript can be downloaded or copied. Uploaded recordings play in the app. The unfinished local speech-to-text code was replaced.

**Checked.** Backend and frontend tests, with stand-in Gemini replies. In a real browser: the existing end-to-end run, the accessibility audit, and uploading a short sound file, whose playback, error message, and removal worked.

**Not verified.** Any real Gemini transcript: this environment's key was refused (401) by Gemini's own interface. The quality of transcripts and times, long videos, and the Docker images after this change.

**Later the same day.** One real video was transcribed through Gemini's chat interface. The text covered the whole video. Times drifted by almost 20 minutes and the last quarter stayed in Hindi-English (TD-18). Fixed: the time format in the prompt, and garbled answers now fail instead of losing lines.

**Time drift fixed.** Transcripts now use `gemini-3.5-flash` by default. Recorded in EXPERIMENTS.md, "AI transcript trial". One video only, through the chat interface; the app's own requests are still not verified.

## 2027-01-01: Closing work

**Done.** YouTube links and files up to 14 MB now use Gemini's chat interface. Busy replies are retried. New README with screenshots and workflow diagrams, and a contributing guide.

**Checked.** With real Gemini replies in the running app: a YouTube link, and a short video with upload, transcript, cited answer, summary, and download. A sound file and a photo through the same code. Docker images rebuilt; a 7 MB upload went through the stack. Tests pass.

**Not verified.** Files over 14 MB (Google's upload steps), downloading from another website, real Gemini calls from inside Docker, video playback from YouTube, and a screen reader.

**Docker with real Gemini.** In the backend image, a short video, sound file, and photo were transcribed correctly with `gemini-3.5-flash-lite`. With `gemini-3.5-flash` the same run was stopped by the provider's limit (429).
