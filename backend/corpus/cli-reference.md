# CLI reference

## yupilot init

Creates `yupilot.toml` and an empty `corpus/` directory in the current folder. Refuses
to overwrite an existing configuration unless `--force` is passed.

## yupilot dev

Starts the local server on port 8000 and reloads on file changes. `--port` changes the
port. If the port is already in use the command fails with:

```
yupilot: address already in use (port 8000)
```

## yupilot index

```
yupilot index --corpus corpus --db index.db
```

Reads every markdown and text file under `--corpus`, splits it into chunks, embeds the
chunks and writes them to `--db`. Prints the number of documents, chunks and the vector
width. Exits with code 1 if the corpus is empty.

## yupilot ask

```
yupilot ask "question" --top-k 5 --show-sources
```

Retrieves the `--top-k` closest chunks, then asks the chat model to answer using only
those chunks. `--show-sources` prints every citation with its file and line number.
Exit codes:

| Code | Meaning |
|---|---|
| 0 | answered |
| 2 | no passage exceeded the relevance threshold |
| 3 | the model was not configured |

## yupilot auth

`yupilot auth refresh` renews the token, `yupilot auth rotate --project <id>` revokes
every token for a project, `yupilot auth whoami` prints the current scope and expiry.

## yupilot doctor

Checks the configuration, the embedding endpoint reachability and the index width
against the configured model. Prints one line per check and exits non-zero when any
check fails. This is the first command to run when retrieval silently returns nothing.
