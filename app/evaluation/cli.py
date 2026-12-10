"""Command-line entry points for the planted set and the evaluation (Flows 6a and 6;
BR-U5-14.3 to 14.5, BR-U5-15.1, BR-U5-15.7; U5-EVAL-1).

`scripts/generate_planted_set.py` and `scripts/evaluate.py` call these. Only GEMINI_* is read
from `.env`, so neither needs SESSION_SECRET. The key is never printed.
"""

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.evaluation.generation import missing_facts, note_prompt
from app.evaluation.manifest import ManifestError, load_manifest
from app.evaluation.runner import DEFAULT_MANIFEST, DEFAULT_REPORTS, EVAL_NO_KEY, run_evaluation
from app.llm.gemini import GeminiClient
from app.llm.transport import GoogleGenAITransport
from app.llm.types import Message, ModelClient

Printer = Callable[[str], None]


class GeminiSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dim: int = 3072
    gemini_timeout_seconds: int = 30
    gemini_embed_timeout_seconds: int = 20
    chat_model_timeout_seconds: int = 30


def build_clients(settings: GeminiSettings) -> tuple[ModelClient, ModelClient]:
    """The normal client and the chat client (one attempt), as the app builds them."""
    assert settings.gemini_api_key
    common = dict(model=settings.gemini_model, embedding_model=settings.gemini_embedding_model,
                  embedding_dim=settings.gemini_embedding_dim,
                  embed_timeout_seconds=settings.gemini_embed_timeout_seconds)
    normal = GeminiClient(GoogleGenAITransport(settings.gemini_api_key),
                          timeout_seconds=settings.gemini_timeout_seconds, **common)
    chat = GeminiClient(GoogleGenAITransport(settings.gemini_api_key),
                        timeout_seconds=settings.chat_model_timeout_seconds, attempts=1, **common)
    return normal, chat


def generate_main(argv: Sequence[str] | None = None, *, settings: GeminiSettings | None = None,
                  client: ModelClient | None = None, out: Printer = print) -> int:
    parser = argparse.ArgumentParser(description="Generate the planted notes once (BR-U5-14).")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--regenerate", action="append", default=[], metavar="FILE",
                        help="regenerate this file even if it exists (repeatable)")
    parser.add_argument("--check", action="store_true",
                        help="only run the planted-fact check on the existing files")
    args = parser.parse_args(argv)
    try:
        manifest = load_manifest(args.manifest)
    except ManifestError as error:
        out(str(error))
        return 1
    folder = args.manifest.parent
    if not args.check and client is None:
        settings = settings or GeminiSettings()
        if not settings.gemini_api_key:
            out(EVAL_NO_KEY)
            return 1
        client = build_clients(settings)[0]
    wanted = {f if f.startswith("notes/") else f"notes/{f}" for f in args.regenerate}
    unknown = wanted - {s.file for s in manifest.sources}
    if unknown:
        out(f"not in the manifest: {sorted(unknown)[0]}")
        return 1
    for spec in manifest.sources:
        path = folder / spec.file
        if not args.check and (spec.file in wanted or not path.exists()):
            system, prompt = note_prompt(manifest.course, spec)
            text = client.generate([Message.user(prompt)], system=system).text or ""  # type: ignore[union-attr]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text.strip() + "\n", encoding="utf-8")
            out(f"wrote {spec.file}")
        if not path.exists():
            out(f"{spec.file}: file not found")
            return 1
        missing = missing_facts(path.read_text(encoding="utf-8"), spec)
        if missing:
            out(f"{spec.file}: missing planted fact '{missing[0]}'")
            return 1
    out(f"checked {len(manifest.sources)} files: every planted fact is present")
    return 0


def evaluate_main(argv: Sequence[str] | None = None, *, settings: GeminiSettings | None = None,
                  clients: tuple[ModelClient, ModelClient] | None = None,
                  out: Printer = print, sleep: Callable[[float], None] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Margins evaluation (NFR-5).")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--reports", type=Path, default=DEFAULT_REPORTS)
    args = parser.parse_args(argv)
    settings = settings or GeminiSettings()
    if clients is None:
        if not settings.gemini_api_key:
            out(EVAL_NO_KEY)
            return 1
        clients = build_clients(settings)
    try:
        run_evaluation(args.manifest, model=clients[0], chat_model=clients[1],
                       model_id=settings.gemini_model, reports_dir=args.reports, out=out,
                       **({"sleep": sleep} if sleep else {}))
    except ManifestError as error:
        out(str(error))
        return 1
    return 0  # informational: the run always exits 0 once it started (BR-U5-15.7)
