"""Variant B: an agent answers each question with the tools of the MCP server.

Runs Claude Code headless with the user's own session, so it spends their quota. Finished
questions are kept in the output file and never asked again.
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from docuparse.clients import client_password
from docuparse.database import connect_admin
from docuparse.settings import PACKAGE
from evals.corpus import ROOT as EVALS
from evals.corpus import Question, load_questions
from evals.run import is_expected

TOOLS = ["search", "read", "list_documents", "outline", "query_table"]

PROMPT = """\
You answer questions from an organization's customers and staff using only its documents, \
through the docuparse tools. Read a section or query a table before relying on it.
If the documents do not contain the answer, say so instead of guessing."""

SCHEMA = {
    "type": "object",
    "properties": {
        "answered": {"type": "boolean", "description": "False if the documents lack the answer"},
        "answer": {"type": "string", "description": "Brief, in the language of the question"},
        "section_id": {"type": ["integer", "null"], "description": "The section that best answers"},
        "quote": {"type": ["string", "null"], "description": "Exact supporting text from it"},
    },
    "required": ["answered", "answer", "section_id", "quote"],
}


def ask(question: Question, client: int, model: str, server_module: str, learn: bool = False) -> dict:
    server = {
        "command": sys.executable,
        "args": ["-m", server_module],
        "env": {
            "DOCUPARSE_CLIENT_ID": str(client),
            "DOCUPARSE_CLIENT_PASSWORD": client_password(client),
            "PYTHONPATH": str(PACKAGE.parent),
            "DOCUPARSE_LEARN": "on" if learn else "off",
        },
    }
    command = [
        "claude", "-p", question.text,
        "--model", model,
        "--system-prompt", PROMPT,
        "--restricted", "--strict-mcp-config", "--tools", "", "--disable-slash-commands",
        "--mcp-config", json.dumps({"mcpServers": {"docuparse": server}}),
        "--allowedTools", *(f"mcp__docuparse__{tool}" for tool in [*TOOLS, *(["remember"] if learn else [])]),
        "--json-schema", json.dumps(SCHEMA),
        "--output-format", "stream-json", "--verbose",
        "--no-session-persistence", "--max-budget-usd", "0.50",
    ]  # fmt: skip
    with tempfile.TemporaryDirectory() as empty:
        done = subprocess.run(
            command, cwd=empty, capture_output=True, text=True, timeout=180, stdin=subprocess.DEVNULL
        )
    events = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    final = next((event for event in events if event["type"] == "result"), None)
    if final is None or final.get("is_error") or not final.get("structured_output"):
        reason = (final or {}).get("result") or (final or {}).get("subtype") or done.stderr
        raise RuntimeError(f"{question.id}: {str(reason)[:300]}")

    calls = [
        {"tool": block["name"].removeprefix("mcp__docuparse__"), "input": block["input"]}
        for event in events
        if event["type"] == "assistant"
        for block in event["message"]["content"]
        if block["type"] == "tool_use" and block["name"].startswith("mcp__docuparse__")
    ]
    usage = final["usage"]
    return {
        "id": question.id,
        "model": sorted(final.get("modelUsage", {})) or [model],
        "output": final["structured_output"],
        **locate(question, final["structured_output"]),
        "calls": calls,
        "input_tokens": sum(
            usage.get(key, 0)
            for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        ),
        "output_tokens": usage["output_tokens"],
        "seconds": round(final["duration_ms"] / 1000, 1),
        "cost_usd": final.get("total_cost_usd"),
    }


def locate(question: Question, output: dict) -> dict:
    """Where the cited section is and whether the quote is there, before anything is stored again."""
    with connect_admin() as admin:
        row = admin.execute(
            "SELECT document.slug, section.title || ' > ' || path, body"
            " FROM docuparse.section JOIN docuparse.client ON client.id = client_id"
            " JOIN docuparse.document ON document.client_id = client.id AND document.id = document_id"
            " WHERE client.slug = %s AND section.id = %s::numeric",
            (question.client, output["section_id"]),
        ).fetchone()
    quote = " ".join((output["quote"] or "").split())
    found = bool(row) and quote in " ".join(row[2].split())
    return {
        "cited": {"document": row[0], "path": row[1]} if row else {},
        "quote": "none" if not quote else "verified" if found else "not found",
    }


def has_answer(text: str, expected: Sequence[str | float]) -> bool:
    """Every figure, to the cent and written either way (1.234,56 or 1,234.56), and every word."""
    figures = set()
    for found in re.findall(r"\d+(?:[.,]\d+)*", text):
        whole, _, decimals = found.replace(",", ".").rpartition(".")
        figures.add(float(found.replace(",", "").replace(".", "")))
        if whole:
            figures.add(float(f"{whole.replace('.', '')}.{decimals}"))
    return all(
        any(abs(figure - item) < 0.011 for figure in figures)
        if isinstance(item, int | float)
        else item.casefold() in text.casefold()
        for item in expected
    )


def report(records: list[dict], questions: dict[str, Question]) -> None:
    groups: dict[str, list[bool]] = defaultdict(list)
    for record in sorted(records, key=lambda record: record["id"]):
        question, output = questions[record["id"]], record["output"]
        cited = record.get("cited")
        if cited is None and output["section_id"] is not None:
            # Older files only kept the id, and ids change when a document is stored again.
            print(f"?    {question.id} cited section {output['section_id']}, not recorded where")
            continue
        if question.document is None:
            correct = not output["answered"]
        else:
            correct = bool(output["answered"] and cited and is_expected(question, cited))
            correct = correct and has_answer(output["answer"], question.answer)
        groups[question.kind].append(correct)
        used = Counter(call["tool"] for call in record["calls"])
        print(f"{'ok  ' if correct else 'FAIL'} {question.id} [{question.kind}] {question.text}")
        print(f"       {', '.join(f'{n} {tool}' for tool, n in used.items())}, {record['seconds']} s,"
              f" quote {record.get('quote', 'not recorded')}")
        if not correct:
            print(f"       expected {question.document} > {question.section}; cited {cited}\n       {output['answer']}")

    print()
    for kind, results in groups.items():
        print(f"{kind:<14} {sum(results)}/{len(results)}")
    for name in ("input_tokens", "output_tokens", "seconds", "cost_usd"):
        values = [record[name] or 0 for record in records]
        print(f"{name:<14} mean {sum(values) / len(values):.2f}, total {sum(values):.2f}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--kinds", nargs="+", help="Only these kinds of question")
    parser.add_argument("--questions", type=Path, default=EVALS / "questions.jsonl")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--limit", type=int, help="Ask at most this many new questions")
    parser.add_argument(
        "--vectors", action="store_true", help="Search with OpenAI embeddings, to compare agent with agent"
    )
    parser.add_argument("--report-only", action="store_true")
    options = parser.parse_args()

    questions = {question.id: question for question in load_questions(options.questions)}
    records = []
    if options.output.exists():
        records = [json.loads(line) for line in options.output.read_text("utf-8").splitlines()]
    if not options.report_only:
        finished = {record["id"] for record in records}
        pending = [
            question
            for question in questions.values()
            if question.id not in finished and (not options.kinds or question.kind in options.kinds)
        ]
        with connect_admin() as admin:
            clients = dict(admin.execute("SELECT slug, id FROM docuparse.client").fetchall())
        server = "evals.vector_server" if options.vectors else "docuparse.server"
        with ThreadPoolExecutor(5) as pool, options.output.open("a", encoding="utf-8") as file:
            jobs = [pool.submit(ask, q, clients[q.client], options.model, server) for q in pending[: options.limit]]
            for job in jobs:
                try:
                    record = job.result()
                except (RuntimeError, subprocess.TimeoutExpired) as error:
                    print(f"error: {str(error)[:400]}", file=sys.stderr)
                    continue
                records.append(record)
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
                file.flush()
    if records:
        report(records, questions)


if __name__ == "__main__":
    main()
