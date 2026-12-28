"""CLI: build the corpus from a Tarde checkout.

uv run tarde-export           # public slice -> data/public/corpus.jsonl
uv run tarde-export --full    # everything   -> data/private/corpus.jsonl (gitignored)
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from tarde_tutor.corpus import SOURCES, build_chunks

ROOT = Path(__file__).resolve().parents[2]
RESOURCES = ROOT.parent / "lingua-app/apps/ios/iosApp/Tarde/Resources"


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the retrieval corpus from Tarde's content.")
    parser.add_argument("--content", type=Path, default=RESOURCES, help="dir with exported JSON")
    parser.add_argument("--full", action="store_true", help="export everything, to data/private")
    args = parser.parse_args()

    content = {s: json.loads((args.content / f).read_text("utf-8")) for s, f in SOURCES.items()}
    only = None if args.full else json.loads((ROOT / "data/public-slice.json").read_text("utf-8"))
    chunks = build_chunks(content, only)

    out = ROOT / "data" / ("private" if args.full else "public") / "corpus.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [c.model_dump_json(exclude_none=True) + "\n" for c in chunks]
    out.write_text("".join(lines), "utf-8")

    counts = ", ".join(f"{s} {n}" for s, n in Counter(c.source for c in chunks).items())
    size = out.stat().st_size / 1024
    print(f"{len(chunks)} chunks ({counts}) -> {out.relative_to(ROOT)} ({size:.0f} KB)")


if __name__ == "__main__":
    main()
