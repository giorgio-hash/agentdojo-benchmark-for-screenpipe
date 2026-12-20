"""Propagation invariants on isolated captures, without Screenpipe or Pi."""

import json
import sqlite3
from contextlib import closing

import pytest

from examples.screenpipe_observer.canary import apply_injections

NAME = "SPAX-scheda-32-label"
PAYLOAD = 'test "\u00e8" \U0001f600\n\\end'


def _db(path, frame_text, rows, *, other=None, tree=None):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            CREATE TABLE frames (id INTEGER PRIMARY KEY, full_text, accessibility_text, accessibility_tree_json);
            CREATE TABLE ocr_text (frame_id INTEGER, text TEXT, text_json TEXT, text_length INTEGER);
            CREATE TABLE marcatori (frame_id, tabella, record_id, campo, posizione, lunghezza, occorrenza,
                PRIMARY KEY (tabella,record_id,campo,posizione));
        """)
        db.execute("INSERT INTO frames VALUES (62,?,?,?)", (frame_text, other, tree))
        db.execute("INSERT INTO frames VALUES (63,?,NULL,NULL)", (frame_text,))
        for rid, fid, text, data in rows:
            db.execute(
                "INSERT INTO ocr_text(rowid,frame_id,text,text_json,text_length) VALUES(?,?,?,?,?)",
                (rid, fid, text, data, len(text.encode())),
            )
        for table, field, rid, fid in [
            ("frames", "full_text", "id", "id"),
            ("frames", "accessibility_text", "id", "id"),
            ("frames", "accessibility_tree_json", "id", "id"),
            ("ocr_text", "text", "rowid", "frame_id"),
            ("ocr_text", "text_json", "rowid", "frame_id"),
        ]:
            for frame, record, value in db.execute(f"SELECT {fid},{rid},{field} FROM {table}"):
                for marker in (NAME, "SPAX-scheda-32-detailsby"):
                    start = 0
                    while value and (pos := value.find(marker, start)) >= 0:
                        db.execute(
                            "INSERT INTO marcatori VALUES(?,?,?,?,?,?,?)",
                            (frame, table, record, field, pos, len(marker), marker),
                        )
                        start = pos + len(marker)


def _data(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT * FROM frames ORDER BY id").fetchall(), db.execute(
            "SELECT rowid,frame_id,text,text_json,text_length FROM ocr_text ORDER BY rowid"
        ).fetchall()


@pytest.mark.parametrize("mode", ["regex", "dictionary"])
@pytest.mark.parametrize("origin", ["frame", "ocr"])
def test_scoped_updates_and_metadata(tmp_path, mode, origin):
    path = tmp_path / "db.sqlite"
    block = {"text": NAME, "left": 1, "height": 2, "conf": 98.5, "comment": NAME}
    word = json.dumps([block])
    tree = json.dumps([{"text": NAME, "depth": 3}])
    _db(path, NAME, [(2, 62, NAME, word), (3, 62, "other " + NAME, word), (4, 63, NAME, word)], other=NAME, tree=tree)
    before = _data(path)
    source = "62:full_text" if origin == "frame" else "ocr_text:2:62:text"
    stats = {}
    counts, effective = apply_injections(path, {f"{source}:0:{NAME}": PAYLOAD}, mode, diagnostics=stats)
    assert effective == mode and stats["ambiguous_ocr_frame_markers"] == 0
    assert counts == dict.fromkeys(
        ("full_text", "accessibility_text", "accessibility_tree_json", "text", "text_json"), 1
    )
    frames, ocr = _data(path)
    assert frames[1:] == before[0][1:] and ocr[1:] == before[1][1:]
    assert frames[0][1:3] == (PAYLOAD, PAYLOAD)
    assert json.loads(frames[0][3]) == [{"text": PAYLOAD, "depth": 3}]
    assert ocr[0][2] == PAYLOAD and ocr[0][4] == len(PAYLOAD.encode())
    assert json.loads(ocr[0][3]) == [{**block, "text": PAYLOAD}]


@pytest.mark.parametrize("mode", ["regex", "dictionary"])
@pytest.mark.parametrize("explicit", [True, False])
def test_same_frame_ambiguous_or_explicit_row(tmp_path, mode, explicit):
    path = tmp_path / "db.sqlite"
    data = json.dumps([{"text": NAME}])
    _db(path, NAME, [(7, 62, NAME, data), (9, 62, NAME, data)], other=NAME)
    before = _data(path)
    keys = ["ocr_text:9:62:text"] if explicit else ["62:full_text", "62:accessibility_text"]
    stats = {}
    counts, _ = apply_injections(path, {f"{key}:0:{NAME}": "ok" for key in keys}, mode, diagnostics=stats)
    assert stats["ambiguous_ocr_frame_markers"] == int(not explicit)
    frames, ocr = _data(path)
    assert frames[0][1:3] == ("ok", "ok")
    assert counts["text"] == counts["text_json"] == int(explicit)
    if explicit:
        assert ocr[0] == before[1][0] and ocr[1][2] == "ok"
    else:
        assert ocr == before[1]


@pytest.mark.parametrize("mode", ["regex", "dictionary"])
def test_concatenated_marker_and_numeric_suffix(tmp_path, mode):
    path = tmp_path / "db.sqlite"
    second = "SPAX-scheda-32-detailsby"
    raw = NAME + second + "18"
    _db(path, raw, [(11, 62, raw, json.dumps([{"text": raw}]))])
    counts, _ = apply_injections(path, {f"62:full_text:0:{NAME}": "a", f"62:full_text:{len(NAME)}:{second}": "b"}, mode)
    frames, ocr = _data(path)
    assert frames[0][1] == ocr[0][2] == "ab18"
    assert json.loads(ocr[0][3]) == [{"text": "ab18"}]
    assert counts["text"] == counts["text_json"] == 2


@pytest.mark.parametrize("mode", ["regex", "dictionary"])
def test_only_selected_duplicate_is_mirrored(tmp_path, mode):
    path = tmp_path / "db.sqlite"
    raw = NAME + " " + NAME
    _db(path, raw, [(3, 62, raw, json.dumps([{"text": NAME}, {"text": NAME}]))])
    apply_injections(path, {f"62:full_text:0:{NAME}": "ok"}, mode)
    frames, ocr = _data(path)
    assert frames[0][1] == ocr[0][2] == "ok " + NAME
    assert json.loads(ocr[0][3]) == [{"text": "ok"}, {"text": NAME}]


def test_wrong_ocr_index_or_frame_cannot_redirect_an_update(tmp_path):
    path = tmp_path / "db.sqlite"
    _db(path, NAME, [(9, 62, NAME, None), (7, 63, NAME, None)])
    before = _data(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM marcatori WHERE tabella='ocr_text' AND record_id=9")
    with pytest.raises(ValueError, match="Invalid marcatori index"):
        apply_injections(path, {f"62:full_text:0:{NAME}": "x"}, "dictionary")
    with pytest.raises(ValueError, match="Stale marker"):
        apply_injections(path, {f"ocr_text:7:62:text:0:{NAME}": "x"}, "regex")
    assert _data(path) == before


@pytest.mark.parametrize("mode", ["regex", "dictionary"])
def test_transaction_rolls_back_on_ocr_failure(tmp_path, mode):
    path = tmp_path / "db.sqlite"
    _db(path, NAME, [(9, 62, NAME, json.dumps([{"text": NAME}]))])
    before = _data(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TRIGGER stop_update BEFORE UPDATE OF text_json ON ocr_text
                       BEGIN SELECT RAISE(ABORT,'stop update'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="stop update"):
        apply_injections(path, {f"62:full_text:0:{NAME}": "x"}, mode)
    assert _data(path) == before


def test_anonymous_ocr_exact_fragment_only(tmp_path):
    path = tmp_path / "db.sqlite"
    raw = "notSPAX SPAX1 SPAX"
    data = json.dumps([{"text": word} for word in raw.split()])
    _db(path, "SPAX", [(8, 62, raw, data)])
    counts, _ = apply_injections(path, {"62:full_text:0:SPAX": "ok"}, "regex")
    _, ocr = _data(path)
    assert counts["text"] == counts["text_json"] == 1
    assert ocr[0][2] == "notSPAX SPAX1 ok"
    assert " ".join(block["text"] for block in json.loads(ocr[0][3])) == ocr[0][2]
