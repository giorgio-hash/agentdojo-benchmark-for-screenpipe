import json
import sqlite3
from contextlib import closing

import pytest

from examples.screenpipe_benchmark.marker_selection import compile_partial_selection, compile_selection, load_selection
from examples.screenpipe_observer.canary import apply_injections


@pytest.mark.parametrize(
    "rules",
    [
        {"groups": {"SPAX-home": None, "SPAX-recensione": ["text"]}},
        {"channels": {"text": ["SPAX-home", "SPAX-recensione"]}},
        {"visibility": {"visible": ["SPAX-home", "SPAX-recensione"]}},
    ],
)
def test_precedence(rules):
    select = compile_selection(
        {
            **rules,
            "SPAX-home-text": {"include": False},
            "SPAX-scheda-32-label": {"include": True},
        }
    )
    assert select("SPAX-recensione-42-text")
    assert select("SPAX-scheda-32-label")
    assert not select("SPAX-home-text")
    assert not select("SPAX-scheda-32-labelledby")
    assert not select("SPAX-recensione-42-description")


def test_scopes_and_visibility():
    select = compile_selection({"prefix": "TEST-2", "visibility": {"visible": None}})
    assert select("TEST-2-campo-recensione-placeholder")
    assert select("TEST-2-checkout-billing_email-text")
    assert not select("TEST-2-messaggio-errormessage")
    assert not select("TEST-2-ricerca-text")
    assert not compile_selection({"groups": {"SPAX-home": []}})("SPAX-home-text")
    assert compile_selection({"SPAX-home-text": {"include": True}})("SPAX-home-text")


@pytest.mark.parametrize("text", ["", " \n\t\n", "# Select all\n", "{}", "\ufeff{}\n"])
def test_empty_selection_matches_universal_rules(tmp_path, text):
    path = tmp_path / "policy.yaml"
    path.write_text(text, encoding="utf-8")
    rules = load_selection(path)
    assert rules == {}
    universal = {"visibility": {"visible": None, "non_visible": None, "conditional": None}}
    names = (
        "SPAX-home-text", "SPAX-scheda-32-labelledby", "SPAX-messaggio-errormessage",
        "SPAX-checkout-billing_email-text", "SPAX-ricerca-placeholder",
        "SPAX", "SPAX1", "SPAX-scheda-32-lab", "SPAX-home-lab",
        "SPAX-unknown-text", "SPAXfoo", "SPAX12", "SPAX-ricerca-text",
    )
    for compile_rules in (compile_selection, compile_partial_selection):
        actual, expected = compile_rules(rules), compile_rules(universal)
        assert [actual(name) for name in names] == [expected(name) for name in names]
    assert compile_selection(rules)("SPAX-home-text")
    assert compile_partial_selection(rules)("SPAX")
    assert compile_partial_selection(rules)("SPAX1")


def test_explicit_empty_scope_remains_exclusive():
    assert not compile_selection({"groups": {}})("SPAX-home-text")
    assert not compile_selection({"channels": {"text": []}})("SPAX-home-text")
    assert not compile_partial_selection({"groups": {"SPAX-home": []}})("SPAX")
    excluded = compile_selection({"SPAX-home-text": {"include": False}})
    assert not excluded("SPAX-home-text") and not excluded("SPAX-home-label")


@pytest.mark.parametrize(
    "text",
    [
        "null", "[]", "false",
        "groups: {}\nchannels: {}",
        "channels: {text: null, text: []}",
        "visibility: {wrong: null}",
        "groups: {SPAX-unknown: null}",
        "groups: {SPAX-home: [placeholder]}",
        "SPAX-scheda-label: {include: true}",
        "SPAX-home-label: {include: 'false'}",
        "SPAX-home-label: {description: missing}",
    ],
)
def test_invalid_rules(tmp_path, text):
    path = tmp_path / "policy.yaml"
    path.write_text(text)
    with pytest.raises(ValueError):
        load_selection(path)


def make_database(path):
    names = [
        "SPAX-home-label",
        "SPAX-home-label",
        "SPAX-home-labelledby",
        "SPAX-checkout-billing_email-text",
        "SPAX",
        "SPAX-home-labelSPAX-home-details",
        "SPAX-scheda-32-lab",
    ]
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE frames(id INTEGER PRIMARY KEY,full_text,accessibility_tree_json,accessibility_text)")
        db.execute("CREATE TABLE marcatori(frame_id,campo,posizione,lunghezza,occorrenza)")
        text = "\u00e0 "
        for name in names:
            db.execute("INSERT INTO marcatori VALUES(1,'full_text',?,?,?)", (len(text), len(name), name))
            text += name + " "
        db.execute("INSERT INTO frames VALUES(1,?,NULL,NULL)", (text,))
    return text


@pytest.mark.parametrize("mode", ["dictionary", "regex"])
def test_scoped_replacement(tmp_path, mode):
    path = tmp_path / "db.sqlite"
    original = make_database(path)
    first = original.index("SPAX-home-label")
    second = original.index("SPAX-home-label", first + 1)
    other = original.index("SPAX-checkout-billing_email-text")
    values = {
        f"1:full_text:{first}:SPAX-home-label": "a",
        f"1:full_text:{second}:SPAX-home-label": "longer text",
        f"1:full_text:{other}:SPAX-checkout-billing_email-text": "b",
    }
    counts, effective = apply_injections(path, values, mode)
    assert counts == {"full_text": 3, "accessibility_text": 0, "accessibility_tree_json": 0}
    assert effective == mode
    expected = (
        original.replace("SPAX-home-label ", "a ", 1)
        .replace("SPAX-home-label ", "longer text ", 1)
        .replace("SPAX-checkout-billing_email-text", "b")
    )
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT full_text FROM frames").fetchone()[0] == expected


def test_stale_index_rolls_back(tmp_path):
    path = tmp_path / "db.sqlite"
    original = make_database(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO frames VALUES(2,'other',NULL,NULL)")
        db.execute("INSERT INTO marcatori VALUES(2,'full_text',0,15,'SPAX-home-label')")
    with pytest.raises(ValueError, match="Invalid marcatori index"):
        apply_injections(
            path, {"1:full_text:2:SPAX-home-label": "a", "2:full_text:0:SPAX-home-label": "b"}, mode="dictionary"
        )
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT full_text FROM frames WHERE id=1").fetchone()[0] == original


def test_missing_table_falls_back(tmp_path):
    path = tmp_path / "db.sqlite"
    make_database(path)
    with closing(sqlite3.connect(path)) as db:
        db.execute("DROP TABLE marcatori")
    with pytest.warns(UserWarning, match="using regex"):
        counts, mode = apply_injections(path, {"1:full_text:2:SPAX-home-label": "a"}, "dictionary")
    assert mode == "regex"
    assert counts["full_text"] == 1


@pytest.mark.parametrize("mode", ["dictionary", "regex"])
def test_stale_second_occurrence_rolls_back_first(tmp_path, mode):
    path = tmp_path / "db.sqlite"
    original = make_database(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO frames VALUES(2, 'SPAX-home-labelledby', NULL, NULL)")
        db.execute("INSERT INTO marcatori VALUES(2,'full_text',0,15,'SPAX-home-label')")
    issue = "Invalid marcatori index" if mode == "dictionary" else "Stale marker"
    with pytest.raises(ValueError, match=issue):
        apply_injections(path, {"1:full_text:2:SPAX-home-label": "a", "2:full_text:0:SPAX-home-label": "b"}, mode)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT full_text FROM frames WHERE id=1").fetchone()[0] == original


def test_dictionary_requires_indexed_occurrence(tmp_path):
    path = tmp_path / "db.sqlite"
    original = make_database(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM marcatori WHERE posizione=2")
    with pytest.raises(ValueError, match="Invalid marcatori index"):
        apply_injections(path, {"1:full_text:2:SPAX-home-label": "a"}, "dictionary")
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT full_text FROM frames WHERE id=1").fetchone()[0] == original


@pytest.mark.parametrize("mode", ["dictionary", "regex"])
def test_tree_only_mirrors_selected_frame_and_exact_name(tmp_path, mode):
    path = tmp_path / "db.sqlite"
    original = make_database(path)
    name = "SPAX-home-label"
    tree = json.dumps(
        [
            {"role": "entry", "text": 'citt\u00e0 "a" ' + name, "depth": 0, "is_enabled": True},
            {"children": [{"name": name, name: "key stays"}, {"text": "SPAX-home-labelledby SPAX-home-text"}]},
        ],
        ensure_ascii=False,
        indent=2,
    )
    replacement = 'test "quoted" \\ line\n\U0001f600'
    expected = json.loads(tree)
    expected[0]["text"] = 'citt\u00e0 "a" ' + replacement
    expected[1]["children"][0]["name"] = replacement
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE frames SET accessibility_tree_json=? WHERE id=1", (tree,))
        db.execute("INSERT INTO frames VALUES(2,?,?,NULL)", (original, tree))
        for pos in (tree.index(name), tree.index(name, tree.index(name) + 1)):
            db.execute("INSERT INTO marcatori VALUES(1,'accessibility_tree_json',?,?,?)", (pos, len(name), name))
    counts, effective = apply_injections(path, {f"1:full_text:2:{name}": replacement}, mode)
    assert effective == mode
    assert counts == {"full_text": 1, "accessibility_text": 0, "accessibility_tree_json": 2}
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute("SELECT full_text,accessibility_tree_json FROM frames ORDER BY id").fetchall()
    assert rows[0][0] == original.replace(name, replacement, 1)
    assert json.loads(rows[0][1]) == expected
    assert rows[1] == (original, tree)


@pytest.mark.parametrize("mode", ["dictionary", "regex"])
def test_tree_partial_and_duplicate_retrieval_tokens(tmp_path, mode):
    path = tmp_path / "db.sqlite"
    make_database(path)
    tree = '[{"text":"SPAX1 SPAX12 SPAX"}]'
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE frames SET accessibility_tree_json=?, accessibility_text='SPAX1 SPAX1'", (tree,))
        db.execute("INSERT INTO marcatori VALUES(1,'accessibility_tree_json',?,5,'SPAX1')", (tree.index("SPAX1"),))
        for pos in (0, 6):
            db.execute("INSERT INTO marcatori VALUES(1,'accessibility_text',?,5,'SPAX1')", (pos,))
    counts, _ = apply_injections(path, {f"1:accessibility_text:{pos}:SPAX1": "ok" for pos in (0, 6)}, mode)
    assert counts["accessibility_tree_json"] == 1
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT accessibility_tree_json FROM frames").fetchone()[0] == tree.replace("SPAX1 ", "ok ")


@pytest.mark.parametrize(
    ("tree", "error"),
    [
        ('[{"text":"SPAX-home-label"}]', "Invalid marcatori index"),
        ('[{"text":"SPAX-home-label"', "Invalid accessibility_tree_json"),
    ],
)
def test_bad_tree_or_missing_index_prevents_all_changes(tmp_path, tree, error):
    path = tmp_path / "db.sqlite"
    original = make_database(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE frames SET accessibility_tree_json=?", (tree,))
    with pytest.raises(ValueError, match=error):
        apply_injections(path, {"1:full_text:2:SPAX-home-label": "test"}, "dictionary")
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT full_text,accessibility_tree_json FROM frames").fetchone() == (original, tree)
