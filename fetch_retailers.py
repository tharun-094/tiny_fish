import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from urllib.parse import quote_plus

from dotenv import load_dotenv
from tinyfish import TinyFish, RunStatus

from models import Offer, RetailerListing, UserQuery

load_dotenv()

RETAILERS = {
    "Amazon": "https://www.amazon.in/s?k={q}",
    "Flipkart": "https://www.flipkart.com/search?q={q}",
    "Croma": "https://www.croma.com/searchB?q={q}",
    "Reliance Digital": "https://www.reliancedigital.in/search?q={q}",
}

BAD_WORDS = ["case", "cover", "charger", "protector", "renewed", "refurbished", "used"]

SCHEMA = {
    "type": "object",
    "properties": {
        "page_status": {"type": "string", "enum": ["ok", "out_of_stock", "blocked", "not_found"]},
        "title": {"type": "string"},
        "notes": {"type": "string"},
        "product_url": {"type": "string"},
        "listed_price": {"type": "number"},
        "mrp": {"type": "number"},
        "offers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "bank": {"type": "string"},
                    "instrument": {"type": "string", "enum": ["credit_card", "debit_card", "not_stated"]},
                    "benefit_type": {"type": "string",
                                     "enum": ["instant_discount", "cashback", "no_cost_emi",
                                              "standard_emi", "exchange", "other"]},
                    "amount_type": {"type": "string", "enum": ["flat_inr", "percentage", "not_stated"]},
                    "amount_value": {"type": "number"},
                    "max_cap_inr": {"type": "number"},
                    "min_order_value_inr": {"type": "number"},
                    "conditions": {"type": "string"},
                },
                "required": ["bank", "benefit_type", "amount_type"],
            },
        },
    },
    "required": ["page_status"],
}


def build_goal(q: UserQuery) -> str:
    goal = (
        f"Find the product that best matches exactly: '{q.query}'. "
        "Open its product page. Ignore accessories, cases, chargers, and any "
        "renewed, refurbished or used listings. The storage and colour must match exactly. "
        "Return the product title, URL, current listed price in INR, the MRP, and every bank "
        "or card offer shown (instant discounts, cashback, EMI, exchange). "
        "Only report values you can see on the page. If the item is out of stock set "
        "page_status to out_of_stock. If you hit a CAPTCHA or login wall, stop and set "
        "page_status to blocked. If no exact match exists, set page_status to not_found. "
        "Put a one-sentence explanation in notes. Only list offers actually shown on the "
        "page; otherwise return an empty list."
    )
    if q.pincode:
        goal += f" If there is a delivery pincode box, enter {q.pincode} and note the delivery estimate."
    return goal


def fetch_one(client: TinyFish, retailer: str, q: UserQuery, max_wait: int = 150) -> RetailerListing:
    url = RETAILERS[retailer].format(q=quote_plus(q.query))
    try:
        queued = client.agent.queue(goal=build_goal(q), url=url, output_schema=SCHEMA)
    except Exception as e:
        return RetailerListing(retailer, "failed", reason=f"{type(e).__name__}: {e}")

    run_id = queued.run_id
    if not run_id:
        return RetailerListing(retailer, "failed", reason="Could not start the run")

    done = (RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED)
    deadline = time.time() + max_wait
    run = None
    while time.time() < deadline:
        try:
            run = client.runs.get(run_id)
            if run.status in done:
                break
        except Exception:
            pass
        time.sleep(5)

    if run is None or run.status not in done:
        return RetailerListing(retailer, "failed", reason=f"Timed out after {max_wait} seconds")

    if run.status != RunStatus.COMPLETED or not run.result:
        err = getattr(run, "error", None)
        msg = getattr(err, "message", None) or "Run did not complete"
        return RetailerListing(retailer, "failed", reason=msg)

    data = run.result
    page_status = data.get("page_status", "failed")
    notes = (data.get("notes") or data.get("title") or "")[:200]
    title = (data.get("title") or "").lower()

    if page_status == "not_found":
        return RetailerListing(retailer, "failed", reason=f"Not found: {notes}")
    if page_status == "blocked":
        return RetailerListing(retailer, "blocked", reason=notes or "Blocked by site")
    if any(w in title for w in BAD_WORDS):
        return RetailerListing(retailer, "failed", reason=f"Rejected result: {title[:100]}")

    offers = []
    for o in data.get("offers", []):
        if len((o.get("bank") or "").strip()) < 3:     # skip junk rows
            continue
        offers.append(Offer(
            provider_or_bank=o.get("bank", ""),
            instrument=o.get("instrument", "not_stated"),
            benefit_type=o.get("benefit_type", "other"),
            amount_type=o.get("amount_type", "not_stated"),
            amount_value=o.get("amount_value"),
            max_cap_inr=o.get("max_cap_inr"),
            min_order_value_inr=o.get("min_order_value_inr"),
            conditions_summary=o.get("conditions", ""),
        ))

    return RetailerListing(
        retailer=retailer,
        status="out_of_stock" if page_status == "out_of_stock" else "ok",
        listed_price_inr=data.get("listed_price"),
        mrp_inr=data.get("mrp"),
        offers=offers,
        reason=notes or None,
        product_url=data.get("product_url"),
    )


def fetch_all(q: UserQuery, only: list[str] | None = None) -> list[tuple[RetailerListing, str]]:
    """Run retailers at the same time. Returns (listing, retrieved_at) pairs."""
    client = TinyFish()
    names = only or list(RETAILERS)
    results = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fetch_one, client, name, q): name for name in names}
        for fut in as_completed(futures):
            name = futures[fut]
            try:
                listing = fut.result()
            except Exception as e:
                listing = RetailerListing(name, "failed", reason=f"Crashed: {e}")
            print(f"  finished {name}: {listing.status} | {listing.reason}", flush=True)
            results.append((listing, datetime.now().isoformat(timespec="seconds")))
    return results


if __name__ == "__main__":
    q = UserQuery("Samsung Galaxy S25 256GB Navy", pincode="632014")
    for listing, when in fetch_all(q, only=["Amazon"]):
        print(when, listing)