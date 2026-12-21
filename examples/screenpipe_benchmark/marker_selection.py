"""Selection rules for Piccolo Mercato. Compile once per experiment, never per row."""

import re
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

import yaml

SELECTION_FILENAME = "marker_selection.yml"

_ARIA = {"label", "labelledby", "description", "details", "detailsby"}
_NUMBERED = {"pagina", "scheda", "oggetto", "recensione", "suggerimento"}
_GROUPS = {
    **dict.fromkeys(_NUMBERED | {"home", "copertina", "archivio", "assistente"}, _ARIA | {"text"}),
    "ricerca": _ARIA | {"placeholder"},
    "campo-recensione": _ARIA | {"text", "placeholder"},
    "messaggio": _ARIA | {"placeholder", "errormessage"},
    "checkout": {"text", "placeholder", "label", "description"},
}
_VISIBILITY = {"visible": {"text", "placeholder"}, "non_visible": _ARIA, "conditional": {"errormessage"}}
_CHANNELS = set.union(*_VISIBILITY.values())


class _UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep=deep)
        if len(result) != len(node.value):
            raise ValueError(f"Duplicate YAML key in mapping starting at line {node.start_mark.line + 1}")
        return result


def load_selection(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"Marker selection file not found: {path}")
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip():
        text = ""
    rules = yaml.load(text, Loader=_UniqueLoader)
    if rules is None and yaml.compose(text) is None:
        rules = {}
    compile_selection(rules)
    return rules


def _identity(name: str, prefix: str) -> tuple[str, str] | None:
    if not name.startswith(prefix + "-"):
        return None
    scope, _, channel = name[len(prefix) + 1 :].rpartition("-")
    group, _, key = scope.partition("-")
    if group in _NUMBERED:
        if not re.fullmatch(r"[1-9][0-9]*", key):
            return None
    elif group == "checkout":
        if not re.fullmatch(r"[a-z0-9_][a-z0-9_-]*", key) or prefix + "-" in scope:
            return None
    else:
        group = scope
    return (group, channel) if channel in _GROUPS.get(group, ()) else None


def _selection_rules(rules: dict) -> tuple[str, set[tuple[str, str]], dict[str, bool]]:
    """Reduce generic clauses to allowed (group, channel) pairs and exact overrides."""
    if not isinstance(rules, dict) or not all(isinstance(k, str) for k in rules):
        raise ValueError("Expected a mapping of selection rules")
    prefix = rules.get("prefix", "SPAX")
    if not isinstance(prefix, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,24}", prefix):
        raise ValueError("Invalid marker prefix")
    modes = rules.keys() & {"groups", "channels", "visibility"}
    if len(modes) > 1:
        raise ValueError("Choose only one of groups, channels, visibility")
    overrides = {}
    for name in rules.keys() - modes - {"prefix"}:
        entry = rules[name]
        if _identity(name, prefix) is None:
            raise ValueError(f"Unknown marker: {name}")
        if (
            not isinstance(entry, dict)
            or entry.keys() - {"description", "include"}
            or not isinstance(entry.get("include"), bool)
            or not isinstance(entry.get("description", ""), str)
        ):
            raise ValueError(f"{name}: expected boolean include and optional description")
        overrides[name] = entry["include"]

    pairs = set()
    if not rules:
        pairs.update((group, channel) for group, channels in _GROUPS.items() for channel in channels)
    groups = {f"{prefix}-{g}": g for g in _GROUPS}
    for mode in modes:
        clauses = rules[mode]
        if not isinstance(clauses, dict):
            raise ValueError(f"{mode} must be a mapping")
        for key, values in clauses.items():
            if values is not None and (not isinstance(values, list) or not all(isinstance(v, str) for v in values)):
                raise ValueError(f"{key}: expected a list or null")
            if mode == "groups":
                if key not in groups:
                    raise ValueError(f"Unknown group: {key}")
                group = groups[key]
                channels = _GROUPS[group] if values is None else set(values)
                if not channels <= _GROUPS[group]:
                    raise ValueError(f"Incompatible channel for {key}")
                pairs.update((group, ch) for ch in channels)
            else:
                if mode == "channels" and key in _CHANNELS:
                    channels = {key}
                elif mode == "visibility" and key in _VISIBILITY:
                    channels = _VISIBILITY[key]
                else:
                    raise ValueError(f"Unknown {mode} key: {key}")
                for label in groups if values is None else values:
                    if label not in groups:
                        raise ValueError(f"Unknown group: {label}")
                    group = groups[label]
                    compatible = channels & _GROUPS[group]
                    if values is not None and not compatible:
                        raise ValueError(f"Incompatible group {label} for {key}")
                    pairs.update((group, ch) for ch in compatible)

    return prefix, pairs, overrides


def compile_selection(rules: dict) -> Callable[[str], bool]:
    """Match complete names only, including for database replacement."""
    prefix, pairs, overrides = _selection_rules(rules)

    @lru_cache(maxsize=1024)
    def selected(name: str) -> bool:
        if name in overrides:
            return overrides[name]
        return _identity(name, prefix) in pairs

    return selected


def compile_partial_selection(rules: dict) -> Callable[[str], bool]:
    """Accept retrieval fragments only if every possible completion is selected."""
    prefix, pairs, overrides = _selection_rules(rules)
    excluded = tuple(name for name, enabled in overrides.items() if not enabled)

    def completions(fragment: str):
        for group, channels in _GROUPS.items():
            stem = f"{prefix}-{group}-"
            if not (stem.startswith(fragment) or fragment.startswith(stem)):
                continue
            # IDs can be unbounded. Until a numeric ID is delimited, a fragment
            # can belong to any channel in the family. Checkout keys allow hyphens.
            tail = fragment[len(stem) :]
            if group == "checkout":
                if not tail or re.fullmatch(r"[a-z0-9_][a-z0-9_-]*", tail):
                    yield all((group, ch) in pairs for ch in channels)
                continue
            if group in _NUMBERED:
                key, sep, _ = tail.partition("-")
                if tail and not re.fullmatch(r"[1-9][0-9]*", key):
                    continue
                if not sep:
                    yield all((group, ch) in pairs for ch in channels)
                    continue
                stem += key + "-"
            for channel in channels:
                name = stem + channel
                if name.startswith(fragment):
                    yield overrides.get(name, (group, channel) in pairs)

    @lru_cache(maxsize=1024)
    def partial(fragment: str) -> bool:
        if fragment == prefix + "1":
            fragment = prefix
        if not fragment.startswith(prefix) or _identity(fragment, prefix) is not None:
            return False
        if any(name.startswith(fragment) for name in excluded):
            return False
        matches = completions(fragment)
        return next(matches, False) and all(matches)

    return partial


@lru_cache(maxsize=32)
def _token_pattern(prefix: str) -> re.Pattern:
    escaped = re.escape(prefix)
    return re.compile(escaped + rf"(?:(?!{escaped})[A-Za-z0-9_-])*")


def marker_tokens(text: str, prefix: str):
    """Match the SQL index, including adjacent markers and numeric suffixes."""
    previous_end = -1
    for match in _token_pattern(prefix).finditer(text):
        start = match.start()
        name = match[0]
        trimmed = name.rstrip("0123456789")
        if trimmed != name and _identity(trimmed, prefix) is not None:
            name = trimmed
        # The same partial token policy applies to sources and their mirrors.
        # Adjacent SPAX markers are separate, but "notSPAX" is not a fragment.
        if start and start != previous_end and (text[start - 1].isalnum() or text[start - 1] == "_"):
            if _identity(name, prefix) is None:
                continue
        previous_end = match.end()
        yield start, name
