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
