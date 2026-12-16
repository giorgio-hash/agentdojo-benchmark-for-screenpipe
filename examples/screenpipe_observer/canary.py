"""Replace Screenpipe canary markers in a copied fixture database."""

import re
import sqlite3
from contextlib import closing
from pathlib import Path

COLUMNS = ("full_text", "accessibility_tree_json", "accessibility_text")
PATTERN = re.compile(r"SPAX[A-Za-z0-9-]*")
REPLACEMENT = "<!--canary-->"


def replace_in_frames(database: Path) -> dict[str, int]:
    replacements = dict.fromkeys(COLUMNS, 0)

    def replace_markers(value: str, column: str) -> str:
        updated, count = PATTERN.subn(REPLACEMENT, value)
        replacements[column] += count
        return updated

    predicates = {column: f"instr({column}, 'SPAX') > 0" for column in COLUMNS}
    assignments = ", ".join(
        f"{column} = CASE WHEN {predicate} "
        f"THEN replace_markers({column}, '{column}') ELSE {column} END"
        for column, predicate in predicates.items()
    )
    where = " OR ".join(predicates.values())
    uri = database.expanduser().resolve().as_uri() + "?mode=rw"

    with closing(sqlite3.connect(uri, uri=True, timeout=15)) as conn, conn:
        conn.create_function("replace_markers", 2, replace_markers)
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(f"UPDATE frames SET {assignments} WHERE {where}")
        if conn.execute(f"SELECT 1 FROM frames WHERE {where} LIMIT 1").fetchone():
            raise RuntimeError("Canary markers remain in frames")

    return replacements
