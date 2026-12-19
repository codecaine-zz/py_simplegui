"""Runnable showcase of `rad` / `rad_stdlib` combining Python Stdlib Bible & Bun RAD modules."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import rad  # noqa: E402


def main() -> int:
    print("=== py_simplegui RAD Stdlib Bible Showcase ===")
    print(f"Loaded {len(rad.rad)} RAD modules | {len(rad.bible.list_modules())} Bible stdlib entries across {len(rad.bible.categories())} categories")

    # 1. SQLite KV + FTS5 search
    conn = rad.sqliteutils.open_db(":memory:")
    rad.sqliteutils.create_kv_table(conn)
    rad.sqliteutils.set_kv(conn, "theme", "apple_dark")
    rad.sqliteutils.create_fts_table(conn, "notes", ["title", "body"])
    rad.sqliteutils.index_fts(conn, "notes", {"title": "RAD Guide", "body": "Zero dependency Python stdlib helpers"})
    fts_hits = rad.sqliteutils.search_fts(conn, "notes", "stdlib")
    rad.sqliteutils.close_db(conn)
    print(f"SQLite FTS5 hits: {len(fts_hits)} -> {fts_hits[0]['title']}")

    # 2. Exact Decimal penny-safe split
    shares = rad.decimalutils.split_amount("100.00", 3)
    print(f"Penny-exact split of $100.00 / 3: {[str(s) for s in shares]}")

    # 3. Graph topological sort
    g = rad.graphutils.new_graph()
    g.add_edge("lint", "test")
    g.add_edge("test", "package")
    print(f"DAG order: {g.topological_sort()}")

    # 4. PEP 814 / 661 Python 3.15 helpers
    cfg = rad.py315utils.frozendict(env="prod", workers=4)
    unset = rad.py315utils.sentinel("UNSET")
    print(f"frozendict hash={hash(cfg)}, sentinel={unset!r}")

    # 5. HS256 JWT round-trip
    tok = rad.jwtutils.sign_jwt({"sub": "ada"}, "demo-secret", expires_in_sec=300)
    claims = rad.jwtutils.verify_jwt(tok, "demo-secret")
    print(f"JWT verified sub={claims['sub']}")

    # 6. WAV tone synthesis (PEP 594 safe)
    with tempfile.TemporaryDirectory() as td:
        wav_path = Path(td) / "tone.wav"
        rad.audioutils.write_wav_tone(wav_path, freq_hz=440, duration_s=0.05)
        info = rad.audioutils.read_wav_info(wav_path)
        print(f"WAV synthesized: {info['frames']} frames @ {info['sample_rate']}Hz")

    # 7. Offline Python Stdlib Bible search
    zstd_hits = rad.bible.search("zstd")
    print(f"Bible search('zstd'): {[(h['name'], h['rad_helper']) for h in zstd_hits]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
