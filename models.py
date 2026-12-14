import re
from dataclasses import dataclass, field
from typing import Literal, Optional


@dataclass
class Card:
    bank: str          # e.g., "HDFC", "ICICI", "SBI"
    instrument: str    # "credit_card" or "debit_card"


@dataclass
class Offer:
    provider_or_bank: str
    instrument: str
    benefit_type: Literal[
        "instant_discount", "cashback", "no_cost_emi", "standard_emi", "exchange", "other"
    ]
    amount_type: Literal["flat_inr", "percentage", "not_stated"]
    amount_value: Optional[float] = None
    max_cap_inr: Optional[float] = None
    min_order_value_inr: Optional[float] = None
    conditions_summary: str = ""
    terms_url: Optional[str] = None


@dataclass
class RetailerListing:
    retailer: str
    status: Literal["ok", "out_of_stock", "blocked", "failed"]
    listed_price_inr: Optional[float] = None
    mrp_inr: Optional[float] = None
    offers: list[Offer] = field(default_factory=list)
    reason: Optional[str] = None
    product_url: Optional[str] = None


@dataclass
class UserQuery:
    query: str
    pincode: Optional[str] = None
    cards_held: list[Card] = field(default_factory=list)
    budget: Optional[int] = None


COLOURS = [
    "black", "white", "blue", "red", "green", "silver", "grey", "gray",
    "gold", "pink", "purple", "yellow", "titanium", "graphite", "midnight",
]


def validate_query(q: UserQuery) -> list[str]:
    """Return a list of problems. An empty list means the query is fine."""
    problems = []
    text = q.query.lower().strip()

    if len(text.split()) < 2:
        problems.append("Give a brand and model, e.g. 'iPhone 15' or 'Dell Inspiron 15'.")
    if not re.search(r"\d+\s*(gb|tb)", text):
        problems.append("Add the storage, e.g. 128GB or 512GB.")
    if not any(c in text for c in COLOURS):
        problems.append("Add a colour, e.g. black or blue.")
    if q.pincode is not None and not re.fullmatch(r"\d{6}", q.pincode):
        problems.append("Pincode must be exactly 6 digits.")
    if q.budget is not None and q.budget <= 0:
        problems.append("Budget must be a positive number.")
    return problems


def parse_cards(text: str) -> list[Card]:
    """Turn 'HDFC credit, ICICI debit' into a list of Card objects."""
    cards = []
    for part in text.split(","):
        words = part.strip().split()
        if len(words) >= 2:
            instrument = "debit_card" if words[1].lower().startswith("debit") else "credit_card"
            cards.append(Card(bank=words[0], instrument=instrument))
    return cards