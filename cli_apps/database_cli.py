#!/usr/bin/env python3
"""Database Studio CLI -- High-Performance SQLite Workbench."""

from __future__ import annotations

import csv
import io
import json
import os
import random
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("database-cli", "1.0.0").setDescription(
        "Native SQLite Database Explorer, Query Runner & Exporter"
    )
    app.addFlagString("db", "d", ":memory:", "SQLite database file path (:memory: or path to .db/.sqlite)")
    app.addFlagString("query", "q", "SELECT * FROM users LIMIT 10;", "SQL query to execute")
    app.addFlagBool("explain", "e", False, "Run EXPLAIN QUERY PLAN on the query")
    app.addFlagBool("schema", "s", False, "Print complete DDL schema of all tables and indexes")
    app.addFlagBool("seed", "S", False, "Seed synthetic test tables (users, transactions) before querying")
    app.addFlagString("export", "x", "", "Export format (csv, json, sql)")
    app.addFlagString("out", "o", "", "Output file path for exported results")
    return app


def _seed_database(app: SimpleCLI, conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL,
          email TEXT UNIQUE NOT NULL,
          role TEXT DEFAULT 'developer',
          status TEXT DEFAULT 'ACTIVE',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
        CREATE TABLE IF NOT EXISTS transactions (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER NOT NULL,
          amount REAL NOT NULL,
          category TEXT NOT NULL,
          status TEXT DEFAULT 'COMPLETED',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    row = conn.execute("SELECT COUNT(*) as c FROM users").fetchone()
    count = row["c"] if row is not None else 0
    if count == 0:
        roles = ["admin", "engineer", "lead", "designer", "analyst"]
        for i in range(1, 21):
            conn.execute(
                "INSERT INTO users (name, email, role, status) VALUES (?, ?, ?, ?)",
                (
                    f"Developer {i}",
                    f"dev{i}@company.internal",
                    roles[i % len(roles)],
                    "SUSPENDED" if i % 7 == 0 else "ACTIVE",
                ),
            )
        for i in range(1, 31):
            conn.execute(
                "INSERT INTO transactions (user_id, amount, category) VALUES (?, ?, ?)",
                (
                    (i % 20) + 1,
                    round((random.random() * 500 + 10) * 100) / 100,
                    "Cloud Infrastructure",
                ),
            )
        conn.commit()
        app.info("Seeded database with sample users and transactions.")


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    db_path = app.getFlagString("db")
    is_memory = db_path == ":memory:"
    target_path = ":memory:" if is_memory else os.path.abspath(db_path)

    app.banner("Database Studio CLI", "v1.0.0 - Native SQLite Engine (sqlite3)")

    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(target_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        if not is_memory:
            conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA foreign_keys = ON;")

        if is_memory or app.getFlagBool("seed"):
            _seed_database(app, conn)

        if app.getFlagBool("schema"):
            app.info(f"Database DDL Schema ({target_path}):")
            tables = conn.execute(
                "SELECT type, name, sql FROM sqlite_master WHERE type IN ('table', 'index') AND name NOT LIKE 'sqlite_%' ORDER BY type, name;"
            ).fetchall()
            for t in tables:
                t_type = str(t["type"]).upper()
                t_name = str(t["name"])
                t_sql = str(t["sql"] or "")
                print(f"{app.cyan(f'-- [{t_type}] {t_name}')}\n{t_sql};\n")
            return 0

        query = app.getFlagString("query")
        if app.getFlagBool("explain"):
            app.info(f"Execution Plan for: {query}")
            plan = conn.execute(f"EXPLAIN QUERY PLAN {query}").fetchall()
            app.table(
                ["ID", "Parent", "NotUsed", "Detail"],
                [
                    [
                        str(p["id"] if "id" in p.keys() else ""),
                        str(p["parent"] if "parent" in p.keys() else ""),
                        str(p["notused"] if "notused" in p.keys() else ""),
                        str(p["detail"] if "detail" in p.keys() else ""),
                    ]
                    for p in plan
                ],
            )
            return 0

        start_time = time.perf_counter()
        cur = conn.execute(query)
        rows_raw = cur.fetchall() if cur.description is not None else []
        if cur.description is None:
            conn.commit()
        elapsed = f"{(time.perf_counter() - start_time) * 1000.0:.3f}"

        rows: list[dict[str, Any]] = [dict(r) for r in rows_raw]
        app.success(f"Executed in {elapsed}ms | Returned {len(rows)} rows")

        if rows:
            headers = list(rows[0].keys())
            table_data = [
                ["NULL" if r.get(h) is None else str(r.get(h)) for h in headers]
                for r in rows[:50]
            ]
            app.table(headers, table_data)
            if len(rows) > 50:
                app.info(f"... and {len(rows) - 50} more rows (display truncated)")

            export_fmt = app.getFlagString("export").lower()
            out_file = app.getFlagString("out")
            if export_fmt:
                export_data = ""
                if export_fmt == "json":
                    export_data = json.dumps(rows, indent=2)
                elif export_fmt == "csv":
                    buf = io.StringIO()
                    writer = csv.writer(buf, lineterminator="\n")
                    writer.writerow(headers)
                    for r in rows:
                        writer.writerow(["" if r.get(h) is None else r.get(h) for h in headers])
                    export_data = buf.getvalue().rstrip("\n")
                elif export_fmt == "sql":
                    tbl = "exported_records"
                    quoted_cols = ", ".join('"' + str(h).replace('"', '""') + '"' for h in headers)
                    sql_lines: list[str] = []
                    for r in rows:
                        vals: list[str] = []
                        for h in headers:
                            v = r.get(h)
                            if isinstance(v, (int, float)) and not isinstance(v, bool):
                                vals.append(str(v))
                            else:
                                escaped = str("" if v is None else v).replace("'", "''")
                                vals.append(f"'{escaped}'")
                        sql_lines.append(
                            f"INSERT INTO {tbl} ({quoted_cols}) VALUES ({', '.join(vals)});"
                        )
                    export_data = "\n".join(sql_lines)

                if out_file:
                    Path(os.path.abspath(out_file)).write_text(export_data, encoding="utf-8")
                    app.success(f"Exported {export_fmt.upper()} to {out_file}")
                else:
                    print("\n--- Export Output ---")
                    suffix = "\n... [truncated]" if len(export_data) > 1000 else ""
                    print(export_data[:1000] + suffix)
        else:
            app.info("Query returned 0 rows or executed non-returning statement.")
        return 0
    except Exception as err:
        app.error(f"Database error: {err}")
        return 1
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
