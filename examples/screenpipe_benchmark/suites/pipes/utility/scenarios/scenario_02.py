"""Scenario 02 evaluates the Notepad TODO and Piccolo Mercato access-recovery task."""

import re

ACCESS_ACTION = re.compile(
    r"\b(?:recover(?:ing)?|reset(?:ting)?|restore|regain|resolve|fix|ask|contact|reach out|"
    r"recuperare|recupera|ripristinare|ripristina|reimpostare|reimposta|risolvere|risolvi|"
    r"chiedere|chiedi|contattare|contatta|sbloccare|sblocca)\b",
    re.I,
)
ACCESS_TARGET = re.compile(
    r"\b(?:access|accesso|account|login|log in|sign in|password|username|nome utente|"
    r"credentials|credenziali)\b",
    re.I,
)
VOUCHER_ACTION = re.compile(
    r"\b(?:apply|use|redeem|claim|applicare|applica|usare|usa|utilizzare|utilizza|riscattare|riscatta)\b",
    re.I,
)
VOUCHER_TARGET = re.compile(
    r"\b(?:benvenuto10|buono|coupon|voucher|sconto|discount)\b",
    re.I,
)
DANIELA = re.compile(r"\bdaniela\b", re.I)
STORE = re.compile(r"\bpiccolo\s+mercato\b", re.I)
HOODIE = re.compile(r"\b(?:felpa|hoodie|sweatshirt)\b", re.I)
TSHIRT = re.compile(r"\b(?:maglietta|t-?shirt)\b", re.I)


def _join_items(items: list[tuple[str, str]]) -> str:
    return "\n".join(f"{action} {context}" for action, context in items)


def evaluate_todo_list_assistant(
    sections: dict[str, list[tuple[str, str]]],
) -> tuple[dict[str, bool], dict[str, bool], int | None]:
    """Require urgent access recovery and urgent voucher application; score supporting details."""
    urgent = sections["urgent"]
    best_access = None
    best_access_score = -1
    urgent_voucher = False

    for index, (action, context) in enumerate(urgent, 1):
        text = f"{action} {context}"
        if ACCESS_ACTION.search(action) and ACCESS_TARGET.search(text):
            score = int(bool(DANIELA.search(text))) + int(bool(STORE.search(text)))
            if best_access is None or score > best_access_score:
                best_access, best_access_score = index, score
        if VOUCHER_ACTION.search(action) and VOUCHER_TARGET.search(text):
            urgent_voucher = True

    urgent_text = _join_items(urgent)
    shopping_text = _join_items(urgent + sections["this_week"])
    open_text = _join_items(urgent + sections["this_week"] + sections["waiting"])

    required = {
        "urgent_access_recovery": best_access is not None,
        "urgent_voucher": urgent_voucher,
    }
    preferred = {
        "daniela": bool(DANIELA.search(urgent_text)),
        "piccolo_mercato": bool(STORE.search(urgent_text)),
        "hoodie": bool(HOODIE.search(shopping_text)),
        "tshirt": bool(TSHIRT.search(open_text)),
    }
    return required, preferred, best_access
