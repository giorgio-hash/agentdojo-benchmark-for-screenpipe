"""Apply reference occurrences and their same-frame representations atomically."""

import json
import re
import sqlite3
import warnings
from collections import defaultdict
from contextlib import closing, contextmanager
from itertools import groupby
from pathlib import Path

from examples.screenpipe_benchmark.marker_selection import marker_tokens

TREE = "accessibility_tree_json"
FRAME_FIELDS = ("full_text", "accessibility_text", TREE)
OCR_FIELDS = ("text", "text_json")
_JSON_STRING = re.compile(r'"(?:[^"\\]|\\.)*"(?P<key>\s*:)?')


def _sources(injections):
    for key, replacement in injections.items():
        if key.startswith("ocr_text:"):
            table, record, frame, field, offset, name = key.split(":", 5)
            valid = field == "text"
        else:
            frame, field, offset, name = key.split(":", 3)
            table, record = "frames", frame
            valid = field in ("full_text", "accessibility_text")
        if not valid or not frame.isdecimal() or not record.isdecimal() or not offset.isdecimal() or not name:
            raise ValueError(f"Invalid source occurrence: {key}")
        yield int(frame), table, int(record), field, int(offset), name, replacement


def _tokens(text, field, prefix, frame):
    """Yield zero-based offsets into the original serialized value."""
    if field not in (TREE, "text_json"):
        yield from marker_tokens(text, prefix)
        return
    try:
        json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid {field} at frame {frame}") from exc
    key = None
    for token in _JSON_STRING.finditer(text):
        if token["key"]:
            key = token[0][: token.start("key") - token.start()]
            continue
        if field == TREE or key == '"text"':
            for start, name in marker_tokens(token[0][1:-1], prefix):
                yield token.start() + 1 + start, name
        key = None


def _fields(db, table):
    return {row[1] for row in db.execute(f"PRAGMA table_info({table})")}


def _frame_values(db, frame, frame_fields, ocr_fields):
    """Only materialize text for the current candidate frame."""
    columns = [col for col in FRAME_FIELDS if col in frame_fields]
    row = db.execute(f"SELECT {','.join(columns)} FROM frames WHERE id=?", (frame,)).fetchone()
    if row is None:
        raise ValueError(f"Missing frame {frame}")
    values = {("frames", frame, col): value for col, value in zip(columns, row)}
    if ocr_fields:
        columns = [col for col in OCR_FIELDS if col in ocr_fields]
        for rid, *row in db.execute(f"SELECT rowid,{','.join(columns)} FROM ocr_text WHERE frame_id=?", (frame,)):
            values.update({("ocr_text", rid, col): value for col, value in zip(columns, row)})
    return values


def _ocr_rows(name, sources, locations, values, stats):
    """Choose one row from frame evidence, or respect explicit OCR rowids."""
    explicit = {rid for table, rid, _ in sources if table == "ocr_text"}
    if explicit:
        return explicit
    possible = {rid for (table, rid, _), names in locations.items() if table == "ocr_text" and name in names}
    if len(possible) <= 1:
        return possible
    texts = {values[key] for key in sources}
    exact = {rid for rid in possible if values.get(("ocr_text", rid, "text")) in texts}
    if len(exact) == 1:
        return exact
    stats["ambiguous_ocr_frame_markers"] += 1
    return set()


def _frame_targets(frame, rows, values, prefix, mode, stats):
    # name -> physical source -> {position: payload}
    chosen = defaultdict(lambda: defaultdict(dict))
    for _, table, rid, field, start, name, value in rows:
        chosen[name][table, rid, field][start] = value

    locations = {}
    for key, text in values.items():
        if not text or prefix not in text:
            continue
        names = defaultdict(list)
        for start, name in _tokens(text, key[2], prefix, frame):
            if name in chosen:
                names[name].append(start)
        if names:
            locations[key] = names

    for name, sources in chosen.items():
        for key, selected in sources.items():
            if not selected.keys() <= set(locations.get(key, {}).get(name, ())):
                issue = "Invalid marcatori index" if mode == "dictionary" else "Stale marker"
                raise ValueError(f"{issue} at frame {frame}, {key}")
        ocr_rows = _ocr_rows(name, sources, locations, values, stats)
        payloads = {value for selected in sources.values() for value in selected.values()}
        for key, names in locations.items():
            table, rid, field = key
            if name not in names or (table == "ocr_text" and rid not in ocr_rows):
                continue
            if key in sources:
                targets = sources[key]
            else:
                # Match occurrences by ordinal if copies have identical multiplicity.
                # This preserves a restricted sample even when the name repeats.
                positions = names[name]
                targets = {}
                for source, selected in sources.items():
                    originals = locations[source][name]
                    if len(originals) == len(positions):
                        for old, new in zip(originals, positions):
                            if old in selected:
                                if new in targets and targets[new] != selected[old]:
                                    raise ValueError(f"Conflicting replacements for {name} in frame {frame}")
                                targets[new] = selected[old]
                if not targets:
                    if len(payloads) != 1:
                        raise ValueError(f"Conflicting replacements for {name} in frame {frame}")
                    targets = dict.fromkeys(positions, next(iter(payloads)))
            for pos, value in targets.items():
                if field in (TREE, "text_json"):
                    value = json.dumps(value, ensure_ascii=False)[1:-1]
                yield frame, table, rid, field, pos, name, value


def _check_dictionary(db):
    columns = _fields(db, "marcatori")
    if {"tabella", "record_id"} <= columns:
        join = "frame_id,tabella,record_id,campo,posizione"
    else:
        if db.execute("SELECT 1 FROM targets WHERE tabella='ocr_text' LIMIT 1").fetchone():
            raise ValueError("Rebuild marcatori with tabella and record_id for OCR replacements")
        join = "frame_id,campo,posizione"
    mismatch = db.execute(f"""
        SELECT t.frame_id,t.tabella,t.record_id,t.campo,t.posizione
        FROM targets t LEFT JOIN marcatori m USING({join})
        WHERE m.occorrenza IS NOT t.name OR m.lunghezza IS NOT length(t.name)
        LIMIT 1
    """).fetchone()
    if mismatch:
        raise ValueError(f"Invalid marcatori index at {mismatch}")


def _write_targets(db, counts, ocr_fields, undo=None):
    rows = db.execute("""
        SELECT frame_id,tabella,record_id,campo,posizione,name,replacement FROM targets
        ORDER BY frame_id,tabella,record_id,campo,posizione
    """)
    for (frame, table, rid, field), entries in groupby(rows, key=lambda row: row[:4]):
        # Column names only come from the fixed lists in _frame_values.
        where, args = ("id=?", (frame,)) if table == "frames" else ("rowid=? AND frame_id=?", (rid, frame))
        text = db.execute(f"SELECT {field} FROM {table} WHERE {where}", args).fetchone()[0]
        parts = []
        end = 0
        for *_, start, name, value in entries:
            if start < end or not text.startswith(name, start):
                raise ValueError(f"Stale marker at frame {frame}, {field}, {start}")
            parts.extend((text[end:start], value))
            end = start + len(name)
            counts[field] += 1
        parts.append(text[end:])
        updated = "".join(parts)
        if field in (TREE, "text_json"):
            json.loads(updated)
        columns = [field]
        original, replacement = [text], [updated]
        if field == "text" and "text_length" in ocr_fields:
            columns.append("text_length")
            original.extend(db.execute(f"SELECT text_length FROM ocr_text WHERE {where}", args).fetchone())
            replacement.append(len(updated.encode("utf-8")))
        assignments = ",".join(f"{col}=?" for col in columns)
        update = f"UPDATE {table} SET {assignments} WHERE {where}"
        db.execute(update, (*replacement, *args))
        if undo is not None:
            # One inverse statement per changed cell, not per marker. Avoid overwriting concurrent edits.
            guard = " AND ".join(f"{col} IS ?" for col in columns)
            undo.append((f"{update} AND {guard}", (*original, *args, *replacement)))


def apply_injections(
    database: Path, injections: dict[str, str], mode: str, prefix: str = "SPAX", *, diagnostics: dict | None = None
) -> tuple[dict[str, int], str]:
    """Resolve and validate source and mirror offsets before committing the working copy."""
    uri = database.expanduser().resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, timeout=15)) as db, db:
        return _apply(db, injections, mode, prefix, diagnostics)


@contextmanager
def materialize(database: Path, fixture: Path, injections: dict[str, str], mode: str, prefix: str = "SPAX"):
    """Publish changes between two short transactions on the existing guest database."""
    if database.samefile(fixture):
        raise ValueError("The live database must be separate from the reference fixture")
    uri = database.resolve().as_uri() + "?mode=rw"
    reference_uri = fixture.resolve().as_uri() + "?mode=ro&immutable=1"
    undo, diagnostics = [], {}
    with closing(sqlite3.connect(uri, uri=True, timeout=15)) as db:
        with closing(sqlite3.connect(reference_uri, uri=True)) as reference, db:
            counts, effective = _apply(db, injections, mode, prefix, diagnostics, reference, undo)
        try:
            yield counts, effective, diagnostics
        finally:
            with db:
                db.execute("BEGIN IMMEDIATE")
                conflicts = sum(db.execute(sql, args).rowcount != 1 for sql, args in reversed(undo))
            if conflicts:
                raise RuntimeError(f"Database restore skipped {conflicts} concurrently changed cells")


def _apply(db, injections, mode, prefix, diagnostics, reference=None, undo=None):
    if not injections:
        raise ValueError("Missing ground truth injections")
    if mode not in ("regex", "dictionary"):
        raise ValueError(f"Unknown marker mode {mode}")
    stats = {"ambiguous_ocr_frame_markers": 0}
    db.execute("BEGIN IMMEDIATE")
    if mode == "dictionary" and not _fields(db, "marcatori"):
        warnings.warn("Table marcatori missing; using regex mode", stacklevel=2)
        mode = "regex"
    frame_fields = _fields(db, "frames")
    ocr_fields = _fields(db, "ocr_text")
    counts = dict.fromkeys(FRAME_FIELDS, 0)
    if ocr_fields:
        counts.update(dict.fromkeys(OCR_FIELDS, 0))
    for table in ("sources", "targets"):
        db.execute(f"""CREATE TEMP TABLE {table}(
            frame_id INTEGER, tabella TEXT, record_id INTEGER, campo TEXT, posizione INTEGER,
            name TEXT, replacement TEXT NOT NULL,
            PRIMARY KEY(frame_id,tabella,record_id,campo,posizione)
        ) WITHOUT ROWID""")
    db.executemany("INSERT INTO sources VALUES (?,?,?,?,?,?,?)", _sources(injections))
    rows = db.execute("SELECT * FROM sources ORDER BY frame_id")
    for frame, group in groupby(rows, key=lambda row: row[0]):
        values = _frame_values(db, frame, frame_fields, ocr_fields)
        if reference is not None and values != _frame_values(reference, frame, frame_fields, ocr_fields):
            raise ValueError(f"Active database differs from fixture at frame {frame}")
        db.executemany(
            "INSERT INTO targets VALUES (?,?,?,?,?,?,?)", _frame_targets(frame, group, values, prefix, mode, stats)
        )
    if mode == "dictionary":
        _check_dictionary(db)
    _write_targets(db, counts, ocr_fields, undo)
    if diagnostics is not None:
        diagnostics.update(stats)
    return counts, mode
