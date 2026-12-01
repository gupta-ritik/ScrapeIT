import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from flask import Flask, render_template, request

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / "backend" / "fixtures"
app = Flask(__name__, template_folder="Templates")


@dataclass(frozen=True)
class LegacyProduct:
    name: str
    variant: str
    price: Decimal | None


def search_demo(query: str) -> dict[str, list[LegacyProduct]]:
    words = query.casefold().split()
    result: dict[str, list[LegacyProduct]] = {}
    for name, file in (("Demo Market", "market.json"), ("Demo Direct", "direct.json")):
        rows = json.loads((FIXTURES / file).read_text(encoding="utf-8"))
        result[name] = [
            LegacyProduct(
                row["name"],
                row["variant"],
                Decimal(row["item_minor"]) / 100 if row["item_minor"] is not None else None,
            )
            for row in rows
            if row.get("currency", "INR") == "INR"
            and all(word in f'{row["name"]} {row["variant"]}'.casefold() for word in words)
        ]
    return result


@app.get("/")
def home():
    return render_template("index.html")


@app.post("/")
def my_form_post():
    query = " ".join(request.form.get("u", "").split())
    if not 2 <= len(query) <= 120:
        return render_template("index.html", error="Enter a search term of 2 to 120 characters."), 400
    return render_template("result.html", query=query, stores=search_demo(query))


if __name__ == "__main__":
    app.run()
