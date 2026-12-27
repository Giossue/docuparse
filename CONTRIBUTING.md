# Contributing

Thank you for helping. **Puedes escribir en español o en inglés**, en los issues, los PR y los comentarios.

## Before you start

- For a small fix, open a pull request directly.
- For anything larger, comment on its issue first, or open one. It avoids two people doing the same work.
- Questions and bug reports are contributions too. If a document reads badly, a public link to a similar one helps a lot.

Never attach private documents, passwords or personal data.

## Set up

You need Linux, Python 3.12 or later, Podman or Docker, and Bubblewrap.

```sh
git clone https://github.com/Giossue/docuparse && cd docuparse
python3 -m venv .venv
.venv/bin/pip install -e . "pytest>=8"
.venv/bin/docuparse start
.venv/bin/pytest
```

The tests use a database of their own, `docuparse_test`, which is created again on every run.

## Where things are

| Folder | What it has |
|---|---|
| `docuparse/parsers/` | One reader per kind of file. They run isolated and return sections |
| `docuparse/migrations/` | The database, and the search itself. Never edit a published migration: add another |
| `docuparse/tools.py`, `server.py` | What the agent can do |
| `evals/` | Questions with known answers, to measure changes |
| `odd/tasks/` | Why each part is the way it is, with what failed (in Spanish) |

`AGENTS.md` has the full rules, also for AI coding assistants. The most important ones:

- **No AI services outside the agent**, neither to store nor to search. Local tools to extract text, such as OCR, are fine.
- **No client can see or affect another.** Any table with their data needs row security and a test.
- **Say what could not be read.** Never store a document half empty in silence.
- **Measure before claiming an improvement.** For search, run `python -m evals.replay` before and after, and give both results.

## Pull requests

- One change per pull request, with a test that fails without it.
- Say what changes for the user and how you checked it.
- AI assistants are welcome, but you must understand and have run what you send.

By contributing you agree to license your work under [Apache-2.0](LICENSE).
