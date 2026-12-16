# Troubleshooting

## 401 token_expired right after refreshing

Refreshing writes the new token to disk, but a process that is already running keeps
the old token in memory. Symptom: the first request after `yupilot auth refresh` still
fails with `token_expired`, and the second one succeeds after a restart.

Restart the process, or upgrade to 1.2.2, which re-reads the credentials file when a
request fails with `token_expired`. See issue YP-123.

## Docker container exits with MODEL_API_KEY missing

The entrypoint validates the key before reading `--env-file`. If the variable is not
exported in the host shell, pass `--env-file .env` to Docker itself and confirm the
file contains `MODEL_API_KEY=...` with no quotes or trailing spaces. Passing
`-e MODEL_API_KEY=...` explicitly always works. See issue YP-201.

## Webhook retries stop after the third attempt

Fixed in 1.2.0. The retry counter used to live in memory, so restarting a worker reset
it and the backoff never reached attempt five. Upgrade; no configuration change is
needed. See issue YP-310.

## Retrieval returns nothing

Three causes, in order of frequency:

1. the index was built with a different embedding model than the one configured now,
   so the vector widths differ and every score is meaningless;
2. the corpus directory is empty or contains only files with unsupported suffixes;
3. the relevance threshold is too high for the question.

`yupilot doctor` distinguishes the first two: it prints the index width and the
configured model width side by side.

## First request is slow

The first query after a cold start loads the whole index into memory. Expect 2 to 5
seconds for a corpus of a few thousand chunks. Subsequent queries are in memory and
take milliseconds.

## Port 8000 already in use

Another `yupilot dev` is probably running. Find it with `lsof -i :8000` on macOS or
`netstat -ano | findstr 8000` on Windows, then stop it, or run with `--port 8001`.
