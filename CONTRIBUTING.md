# Contributing

Thank you for helping. Small, focused pull requests are easiest to review.

## Set up

Follow "Run without Docker" in the [README](README.md#quick-start), then turn on the secret scan once:

```bash
git config core.hooksPath .githooks
```

## Workflow

1. Open an issue first for a large change.
2. Fork, and branch from `main`.
3. Make the change, with a test for it.
4. Run the checks below.
5. Open a pull request. Say what you changed, why, and what you could not check.

## Checks

```bash
cd backend && uv run ruff check . && uv run mypy app && uv run pytest -n 3
```
```bash
cd frontend && npm test && npm run build
```

After changing the API:

```bash
backend/.venv/bin/python scripts/export_openapi.py
```
```bash
cd frontend && npm run gen:api
```

GitHub runs the tests, the build, and a secret scan on every pull request.

## Project rules

- Never commit API keys, `.env`, or transcripts you have no right to share.
- Answers take their times from stored transcript segments. The answering model never supplies one.
- Sources never mix between videos.
- No proxies, cookies, or other ways around a site's restrictions.
- Never invent results. A claim about quality needs a run recorded in [EXPERIMENTS.md](EXPERIMENTS.md).
- Do not delete or weaken tests to make them pass.

## Licence

The repository does not have a licence yet, so ask the owner before reusing the code.
