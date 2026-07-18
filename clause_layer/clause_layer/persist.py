from __future__ import annotations

import argparse
import json
from pathlib import Path

from .db import PostgresLegalRepository, postgres_dsn_from_env
from .extract.amendment import LLMContentRewriter
from .extract.llm_segment import LLMAmendmentSegmenter
from .model_hub import (
    ContentRewriteReplayModelHub,
    FptStructuredModelHub,
    TraceReplayModelHub,
)
from .pipeline import LegalCorpusPipeline, write_report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run legal pipeline and persist it into SAG PostgreSQL."
    )
    parser.add_argument("corpus_dir", type=Path)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument(
        "--llm-env-file",
        type=Path,
        help="FPT Model Hub env file; enables LLM amendment segmentation.",
    )
    parser.add_argument(
        "--llm-replay",
        type=Path,
        help=(
            "Replay segmentation-trace.json; may be combined with "
            "--llm-env-file so only full-unit rewriting calls the provider."
        ),
    )
    parser.add_argument(
        "--rewrite-replay",
        type=Path,
        help=(
            "Replay accepted content-rewrite-trace.json entries; missing or "
            "rejected entries use --llm-env-file when provided."
        ),
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=55432)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Write reports after Model Hub processing without changing DB.",
    )
    args = parser.parse_args()

    live_hub = (
        FptStructuredModelHub.from_env_file(args.llm_env_file)
        if args.llm_env_file
        else None
    )
    segmentation_hub = (
        TraceReplayModelHub.from_trace(args.llm_replay)
        if args.llm_replay
        else live_hub
    )
    segmenter = (
        LLMAmendmentSegmenter(segmentation_hub)
        if segmentation_hub
        else None
    )
    # A live Model Hub run performs both Điều chunking and full-unit content
    # rewriting.  A segmentation replay contains no rewrite responses, so it
    # intentionally replays only the first stage.
    rewrite_hub = (
        ContentRewriteReplayModelHub.from_trace(
            args.rewrite_replay,
            fallback=live_hub,
        )
        if args.rewrite_replay
        else live_hub
    )
    content_rewriter = (
        LLMContentRewriter(rewrite_hub) if rewrite_hub else None
    )
    result = LegalCorpusPipeline(
        segmenter=segmenter,
        content_rewriter=content_rewriter,
    ).run(args.corpus_dir)
    write_report(result, args.output)
    if args.dry_run:
        print(json.dumps(result["summary"], ensure_ascii=True, indent=2))
        return 0
    repository = PostgresLegalRepository(
        postgres_dsn_from_env(
            args.env_file,
            host=args.host,
            port=args.port,
        )
    )
    persisted = repository.persist(
        result,
        corpus_path=str(args.corpus_dir.resolve()),
    )
    payload = {
        "pipeline": result["summary"],
        "database": persisted.__dict__,
        "database_counts": repository.counts(),
    }
    (args.output / "database-ingest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
