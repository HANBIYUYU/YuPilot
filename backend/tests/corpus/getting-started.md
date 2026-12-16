# Getting started

YuPilot is a command line tool that answers technical questions about your project by
retrieving documentation and known issues before it answers.

## Requirements

Python 3.11 or newer, and an API key for a chat model. The CLI has no third party
dependencies beyond the standard library.

## Install

```
pip install yupilot
yupilot --version
```

## Create a project

```
mkdir my-support && cd my-support
yupilot init
```

`init` writes a `yupilot.toml` file and an empty `corpus/` directory. Put your markdown
documentation inside `corpus/`; every `.md` and `.txt` file is loaded.

## Run the local server

```
yupilot dev
```

The server listens on port 8000. On the first run it creates `index.db` next to
`yupilot.toml`, which holds the chunked documentation and its vectors.

## Build the index

```
yupilot index --corpus corpus --db index.db
```

Re-run this command whenever the corpus or the embedding model changes. Changing the
embedding model changes the vector width, and an index built with a different width
cannot be queried.

## Ask a question

```
yupilot ask "why does the docker image fail with MODEL_API_KEY missing"
```

The answer includes the source files that were used. If nothing relevant is found the
CLI prints the retrieved passages and exits with code 2 instead of guessing.
