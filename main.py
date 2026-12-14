import csv
import json

from rich.console import Console
from rich.table import Table

from fetch_retailers import fetch_all
from models import UserQuery, parse_cards, validate_query
from pricing import compute_effective_price

console = Console()


def inr(x):
    return f"₹{x:,.0f}" if x is not None else "-"


def ask_query() -> UserQuery:
    while True:
        query = input("Product (brand, model, storage, colour): ").strip()
        pincode = input("Pincode (6 digits, Enter to skip): ").strip() or None
        cards_text = input("Cards you hold, e.g. HDFC credit, ICICI debit (Enter to skip): ").strip()
        budget_text = input("Budget in INR (Enter to skip): ").strip()
        budget = int(budget_text) if budget_text.isdigit() else None

        q = UserQuery(query, pincode, parse_cards(cards_text), budget)
        problems = validate_query(q)
        if not problems:
            return q
        print("\nPlease fix these and try again:")
        for p in problems:
            print(" -", p)
        print()


def main():
    q = ask_query()
    print("\nChecking all four retailers. This can take a few minutes...\n")

    rows = []
    for listing, when in fetch_all(q):
        pr = compute_effective_price(listing, q.cards_held)
        eff = pr["effective_price"]
        rows.append({
            "retailer": listing.retailer,
            "status": listing.status,
            "mrp": pr["mrp"],
            "listed_price": pr["listed_price"],
            "applied_discount": pr["applied_discount"],
            "effective_price": eff,
            "over_budget": bool(q.budget and eff is not None and eff > q.budget),
            "basis": pr["basis"],
            "notes": listing.reason,
            "product_url": listing.product_url,
            "retrieved_at": when,
            "other_offers": pr["separate_offers"],
        })

    # Only in-stock results can be the best deal
    candidates = [r for r in rows if r["status"] == "ok" and r["effective_price"] is not None]
    best = min(candidates, key=lambda r: r["effective_price"]) if candidates else None

    rows.sort(key=lambda r: (r["effective_price"] is None, r["effective_price"] or 0))

    table = Table(title=f"Price comparison: {q.query}")
    for col in ["Retailer", "Status", "MRP", "Listed", "Discount", "Effective", "Retrieved"]:
        table.add_column(col)
    for r in rows:
        name = r["retailer"] + (" *" if best and r is best else "")
        table.add_row(name, r["status"], inr(r["mrp"]), inr(r["listed_price"]),
                      inr(r["applied_discount"]), inr(r["effective_price"]), r["retrieved_at"])
    console.print(table)

    console.print("\n[bold]Details[/bold]")
    for r in rows:
        console.print(f"\n[bold]{r['retailer']}[/bold] ({r['status']})")
        console.print(f"  Basis: {r['basis']}")
        if r["notes"]:
            console.print(f"  Notes: {r['notes']}")
        if r["product_url"]:
            console.print(f"  Link: {r['product_url']}")

    if best:
        msg = f"\n* Best deal: {best['retailer']} at {inr(best['effective_price'])}."
        if best["over_budget"]:
            msg += f" Note: this is over your budget of {inr(q.budget)}."
        console.print(f"[green]{msg}[/green]")
    else:
        console.print("\n[yellow]No in-stock result could be priced.[/yellow]")

    # Save files
    with open("output.json", "w", encoding="utf-8") as f:
        json.dump({"query": q.query, "pincode": q.pincode, "results": rows},
                  f, indent=2, ensure_ascii=False)

    with open("output.csv", "w", newline="", encoding="utf-8-sig") as f:
        fields = [k for k in rows[0].keys() if k != "other_offers"] + ["other_offers"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for r in rows:
            row = dict(r)
            row["other_offers"] = json.dumps(r["other_offers"], ensure_ascii=False)
            writer.writerow(row)

    print("\nSaved output.json and output.csv in this folder.")


if __name__ == "__main__":
    main()