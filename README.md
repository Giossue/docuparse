# DocuParse

Document search for AI agents on PostgreSQL, **with no embedding APIs**. Built for documents in Spanish.

[Léelo en español](README.es.md)

You add your PDF, Word, Excel, PowerPoint, CSV, text and saved HTML files, and an agent such as Claude Code queries them through [MCP](https://modelcontextprotocol.io): it sees what there is, searches, reads only the sections it needs, calculates over tables, and cites document, section and page.

> **Status: first usable version (MVP).** Tested with real documents on health, law, retail and teaching, but only a few of each. Do not use it as the only source for legal, medical or financial decisions.

## Get started

You need Linux, Python 3.12 or later, [Podman](https://podman.io) or Docker, and [Bubblewrap](https://github.com/containers/bubblewrap) (the `bubblewrap` package in most distributions).

```sh
python3 -m venv ~/docuparse && . ~/docuparse/bin/activate
pip install git+https://github.com/Giossue/docuparse

docuparse start
docuparse add --client my-company my-documents/
docuparse connect my-company > .mcp.json
```

`start` prepares the database; the first time takes a few minutes. `add` takes files or folders and says what it could not read. `connect` prints the configuration for your agent: in Claude Code, save it as `.mcp.json` in the folder where you will use it, and approve the server the first time. It contains a password, so do not commit it.

Then ask as you normally would: *"How many days of notice do I need to end the contract?"*

Passwords are created in `~/.config/docuparse/env`. **Keep a copy of that file and of your original documents:** without it you cannot open your data, and DocuParse makes no backups. Run `docuparse --help` for the other commands.

## How it works

- **Documents are split by their own structure:** the articles of a law, the clauses of a contract, headings, slides or spreadsheets. This uses rules, not AI models.
- **Search is BM25 inside Postgres**, with [`pg_textsearch`](https://github.com/timescale/pg_textsearch), adapted to Spanish: accents, typos, product codes, and the plurals that Postgres gets wrong.
- **The agent provides the meaning.** It tries several ways of saying the same thing and rephrases with what it finds.
- **It can learn your own words.** Connected with `--learn`, the agent remembers that people here call the credit note "the pink sheet". Each word must be backed by the document, and you can review and delete it. Do not use it with agents that talk to the public.

## Results

Public documents in Spanish: laws, a medical guideline, contract templates, price tables and teaching material. The agent is Claude Sonnet 5.6, in a single pass.

| Questions | DocuParse: BM25 + agent |
|---|---|
| Published by consultancies in Ecuador (17) | 17 |
| Written by us (20) | 19 |
| Hard ones, on four similar laws (20) | 20 |
| On 10 real documents from four trades (24) | 23 by the key; 24 after checking by hand |
| On one spreadsheet (11) | 6 by the key; 10 after checking by hand |

These are few questions, and we wrote most of them. Without the agent, OpenAI embeddings find the right section more often than BM25, except in spreadsheets. We have not measured embeddings with the agent, nor our agent on large collections. The details, failures included, are in [`README.es.md`](README.es.md#resultados) and [`odd/tasks/`](odd/tasks) (in Spanish), and can be repeated with `evals/`.

## Known limits

- No scanned documents (OCR), and no old `.doc`, `.xls` or `.ppt` files.
- Only Excel and CSV tables can be calculated. Tables in other files are stored as text.
- Saved HTML is read locally from its markup. Scripts and stylesheets are skipped.
- Search is tuned for Spanish. Other languages work without its corrections.

## Security

- Each client has its own database user, which cannot see the others or change documents.
- Files are opened in an isolated process, without network or access to your folders and passwords.
- The database only listens on your computer.
- What the agent reads is sent to the provider of its model, as in any conversation.

## Contributing

Contributions are welcome, in English or Spanish: see [`CONTRIBUTING.md`](CONTRIBUTING.md).

## License

[Apache-2.0](LICENSE), except two files with dictionary data in `docuparse/migrations/`:

- `016_word_families.sql`, from [MorphyNet](https://github.com/kbatsuren/MorphyNet): CC BY-SA 3.0.
- `017_synonyms.sql`, from the Spanish WordNet ([MCR 3.0](http://adimen.si.ehu.es/web/MCR/)): CC BY 3.0.
