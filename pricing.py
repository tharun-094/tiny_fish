from typing import Optional

from models import Card, Offer, RetailerListing


def parse_inr(val: object) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    cleaned = (
        str(val).replace("₹", "").replace("INR", "").replace("/-", "").replace(",", "").strip()
    )
    try:
        return float(cleaned)
    except ValueError:
        return None


def _card_matches(offer: Offer, cards_held: Optional[list[Card]]) -> bool:
    if not cards_held:
        return False  # no cards declared -> no card discount applied
    offer_bank = offer.provider_or_bank.lower()
    offer_inst = offer.instrument.lower()
    for c in cards_held:
        bank_ok = c.bank.lower() in offer_bank
        inst_ok = (offer_inst == "not_stated") or (c.instrument.lower() == offer_inst)
        if bank_ok and inst_ok:
            return True
    return False


def _instant_discount_amount(offer: Offer, listed_price: float) -> Optional[float]:
    if offer.benefit_type != "instant_discount":
        return None
    if offer.min_order_value_inr is not None and listed_price < offer.min_order_value_inr:
        return None
    if offer.amount_value is None or offer.amount_type == "not_stated":
        return None

    if offer.amount_type == "flat_inr":
        amt = float(offer.amount_value)
    elif offer.amount_type == "percentage":
        amt = listed_price * (float(offer.amount_value) / 100.0)
    else:
        return None

    if offer.max_cap_inr is not None:
        amt = min(amt, float(offer.max_cap_inr))
    return max(0.0, amt)


def compute_effective_price(
    listing: RetailerListing,
    cards_held: Optional[list[Card]] = None,
) -> dict:
    listed = parse_inr(listing.listed_price_inr)
    mrp = parse_inr(listing.mrp_inr)

    if listing.status in ("blocked", "failed") or listed is None:
        return {
            "listed_price": listed,
            "mrp": mrp,
            "discount_pct": None,
            "effective_price": None,
            "applied_discount": 0.0,
            "basis": listing.reason or f"Unavailable ({listing.status})",
            "separate_offers": [o.__dict__ for o in listing.offers],
        }

    discount_pct = round(((mrp - listed) / mrp) * 100, 2) if (mrp and mrp > 0) else None

    eligible = []
    separate_offers: list[dict] = []
    for offer in listing.offers:
        amt = None
        if offer.benefit_type == "instant_discount" and _card_matches(offer, cards_held):
            amt = _instant_discount_amount(offer, listed)
        if amt is not None:
            eligible.append((amt, offer))
        else:
            separate_offers.append(offer.__dict__)

    best_amt, best_offer = 0.0, None
    if eligible:
        best_amt, best_offer = max(eligible, key=lambda x: x[0])
        separate_offers += [o.__dict__ for a, o in eligible if o is not best_offer]

    effective_price = round(max(0.0, listed - best_amt), 2)

    if best_offer:
        basis = (
            f"Listed ₹{listed:,.2f} minus largest eligible instant discount of ₹{best_amt:,.2f} "
            f"({best_offer.provider_or_bank} {best_offer.instrument}). "
            f"Cashback/EMI/exchange not subtracted."
        )
    else:
        basis = (
            f"Listed ₹{listed:,.2f} with ₹0.00 instant discount applied "
            f"(no cards declared or no matching eligible instant card offer). "
            f"Cashback/EMI/exchange not subtracted."
        )

    return {
        "listed_price": listed,
        "mrp": mrp,
        "discount_pct": discount_pct,
        "effective_price": effective_price,
        "applied_discount": round(best_amt, 2),
        "basis": basis,
        "separate_offers": separate_offers,
    }


if __name__ == "__main__":
    listing = RetailerListing(
        retailer="Amazon", status="ok", listed_price_inr=70000, mrp_inr=79900,
        offers=[
            Offer("ICICI Bank", "credit_card", "instant_discount", "flat_inr", 3000),
            Offer("HDFC Bank", "credit_card", "instant_discount", "percentage", 10, 5000, 30000),
            Offer("Axis Bank", "credit_card", "cashback", "percentage", 5),
        ],
    )
    cards = [Card("HDFC", "credit_card"), Card("ICICI", "credit_card")]
    print(compute_effective_price(listing, cards))