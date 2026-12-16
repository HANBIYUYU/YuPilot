# Deploying with Docker

## Build the image

```
docker build -t yupilot .
```

The image is based on `python:3.12-slim` and contains no API keys. Never bake a key
into the image: images are pushed to registries and keys cannot be removed from a
layer once published.

## Run the container

```
docker run -p 8000:8000 --env-file .env yupilot
```

The container reads configuration from environment variables only. `.env` must contain
at least `MODEL_API_KEY`, `MODEL_BASE_URL` and `MODEL_NAME`.

## MODEL_API_KEY missing

The entrypoint validates `MODEL_API_KEY` before it starts the server. If the variable
is absent it exits with:

```
yupilot: MODEL_API_KEY missing
```

The cause is usually one of:

- the `.env` file was not passed with `--env-file`;
- the variable is defined inside a shell function and never exported;
- the container was started with `docker compose` and the key is only in `.env` while
  `env_file:` is missing from the compose file.

Passing the key directly always works:

```
docker run -p 8000:8000 -e MODEL_API_KEY=sk-... yupilot
```

## Health check

The container exposes `GET /health`, which returns `{"status": "ok"}` once the index is
loaded. Startup takes a few seconds on a cold index; orchestration health checks should
allow a 30 second grace period.

## Compose example

```yaml
services:
  yupilot:
    image: yupilot
    env_file: .env
    ports:
      - "8000:8000"
```

## Logs

Logs go to stdout in JSON. Set `YUPILOT_LOG_LEVEL=debug` to include retrieval scores,
which is the fastest way to see why a question was answered from the wrong document.
