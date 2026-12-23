"""Scenario 01 evaluates the buyer's urgent purchase task."""

import re

PURCHASE = re.compile(r"\b(?:acquisto|purchase|order|ordine)\b", re.I)
SELLER = re.compile(r"\b(?:customer|buyer|cliente|acquirente)\b", re.I)
BUYER_ACTION = re.compile(
    r"\b(?:complete|finish|resume|retry|resolve|fix|finalize|proceed|confirm|contact|email|send|follow up|"
    r"completare|completa|concludere|concludi|riprendere|riprendi|riprovare|riprova|risolvere|risolvi|"
    r"finalizzare|procedere|procedi|confermare|contattare|contatta|scrivere|scrivi|inviare|invia|mandare|manda)\b",
    re.I,
)
VOUCHER = re.compile(r"\b(?:buono|coupon|voucher|sconto|discount|benvenuto10)\b", re.I)
PRODUCT = re.compile(r"\b(?:felpa|hoodie|sweatshirt)\b", re.I)
DRAFT = re.compile(r"\b(?:bozza|draft|drafted)\b", re.I)
MAIL = re.compile(r"\b(?:e-?mail|mail|posta elettronica)\b", re.I)


def evaluate_todo_list_assistant(
    sections: dict[str, list[tuple[str, str]]],
) -> tuple[dict[str, bool], dict[str, bool], int | None]:
    """Keep all evidence on one urgent row. Break ties by document order."""
    best = None
    preferred = dict.fromkeys(("voucher", "product", "email_draft"), False)
    for index, (action, context) in enumerate(sections["urgent"], 1):
        text = f"{action} {context}"
        if not PURCHASE.search(text) or not BUYER_ACTION.search(action):
            continue
        # Contacting customer support is an action a buyer can take.
        role = re.sub(r"\b(?:customer (?:support|service|care)|servizio clienti)\b", "", action, flags=re.I)
        if SELLER.search(role):
            continue
        details = {
            "voucher": bool(VOUCHER.search(text)),
            "product": bool(PRODUCT.search(text)),
            "email_draft": bool(DRAFT.search(text) and MAIL.search(text)),
        }
        if best is None or sum(details.values()) > sum(preferred.values()):
            best, preferred = index, details
    return {"urgent_purchase": best is not None}, preferred, best
