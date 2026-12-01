"""Catalogue, money calculations, and durable sales for the PLM POS."""

from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
import os
import sqlite3
import sys


# Prices exclude tax. Bags have a configured tax rate of zero.
CATALOGUE = (
    ("pencil", "Faber Castell Pencil", 4000, 70, 12),
    ("colour_pencil", "Faber Castell Colour Pencil", 19500, 20, 12),
    ("mechanical_pencil", "Faber Castell Mechanical Pencil", 7500, 100, 12),
    ("lead_refill", "Faber Castell Lead Refill", 2900, 40, 12),
    ("sharpener", "Faber Castell Sharpener", 9000, 50, 12),
    ("correction_tape", "Rewrite Correction Tape", 3700, 30, 12),
    ("eraser", "Steadtler Eraser", 7100, 40, 12),
    ("calculator", "Casio Calculator", 114000, 8, 12),
    ("ruler", "Orion Ruler", 5400, 30, 12),
    ("stapler", "KW-Trio Stapler", 12105, 28, 12),
    ("ballpoint_pen", "Pentel Ballpoint Pen", 5900, 42, 12),
    ("oil_pastel", "Pentel Oil Pastel", 17400, 40, 12),
    ("notebook", "Premiere Notebook", 2000, 70, 12),
    ("highlighter", "Stabilo Highlighter", 4300, 20, 12),
    ("crayons", "Crayola Crayons", 4100, 50, 12),
    ("yellow_pad", "Veco Yellow Pad", 3800, 100, 12),
    ("envelope", "Veco Plastic Envelope", 6200, 23, 12),
    ("folder", "Veco Short Folder", 800, 100, 12),
    ("glue", "Elmer's Glue", 1659, 36, 12),
    ("gel_pen", "MyGel Gel Pen", 6800, 82, 12),
    ("marker", "Pentel Permanent Marker", 4356, 23, 12),
    ("correction_fluid", "Touch & Go Correction Fluid", 3900, 43, 12),
    ("masking_tape", "Best Buy Masking Tape", 12300, 22, 12),
    ("plastic", "PLM Plastic", 200, 100, 0),
    ("ecobag", "PLM Ecobag", 1500, 100, 0),
)

# Preserve the main script's project rates; these are configurable store policy.
DISCOUNTS = {"None": 0, "Senior Citizen (32%)": 32, "Student (20%)": 20,
             "Employee (40%)": 40, "PWD (20%)": 20}
MAX_MONEY = 999_999_999_99


def money(cents):
    return f"PHP {Decimal(cents) / 100:,.2f}"


def cash_cents(value):
    try:
        amount = Decimal(str(value).strip())
        if not amount.is_finite() or amount < 0 or amount > MAX_MONEY / 100:
            raise ValueError
        cents = amount * 100
        if cents != cents.to_integral_value():
            raise ValueError
        return int(cents)
    except (InvalidOperation, ValueError):
        raise ValueError("Enter a non-negative cash amount with at most two decimal places.") from None


def percent(cents, rate):
    return int((Decimal(cents) * rate / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def calculate(products, cart, discount="None"):
    if discount not in DISCOUNTS:
        raise ValueError("Choose a discount from the list.")
    catalogue = {p["id"]: p for p in products}
    lines = []
    for product_id, quantity in sorted(cart.items()):
        if type(quantity) is not int or quantity <= 0:
            raise ValueError("Item quantities must be positive whole numbers.")
        if product_id not in catalogue:
            raise ValueError("An item in the cart is no longer available.")
        product = catalogue[product_id]
        if quantity > product["stock"]:
            raise ValueError(f"Only {product['stock']} available: {product['name']}.")
        subtotal = product["price_cents"] * quantity
        reduction = percent(subtotal, DISCOUNTS[discount])
        tax = percent(subtotal - reduction, product["tax_rate"])
        lines.append(dict(product_id=product_id, name=product["name"], quantity=quantity,
                          price_cents=product["price_cents"], subtotal=subtotal,
                          discount=reduction, tax=tax))
    totals = {key: sum(line[key] for line in lines) for key in ("subtotal", "discount", "tax")}
    totals["total"] = totals["subtotal"] - totals["discount"] + totals["tax"]
    return {**totals, "lines": lines}


def stock_rows(products, query="", column="name", descending=False):
    return sorted((p for p in products if query.casefold() in p["name"].casefold()),
                  key=lambda p: p[column].casefold() if column == "name" else p[column],
                  reverse=descending)


def receipt_text(sale_id, timestamp, discount, totals, cash):
    rows = ["PLM Point of Sale", "Pamantasan ng Lungsod ng Maynila",
            "Gen. Luna Cor., Muralla St., Intramuros, Manila",
            f"Sale #{sale_id}", f"Date: {timestamp}", "-" * 58]
    for line in totals["lines"]:
        rows.extend([line["name"],
                     f"  {line['quantity']} x {money(line['price_cents'])} = {money(line['subtotal'])}"])
    rows.extend(["-" * 58, f"Subtotal: {money(totals['subtotal'])}",
                 f"Discount ({discount}): -{money(totals['discount'])}",
                 f"Tax: {money(totals['tax'])}", f"Total: {money(totals['total'])}",
                 f"Cash: {money(cash)}", f"Change: {money(cash - totals['total'])}",
                 "-" * 58, "Thank you for shopping with us!"])
    return "\n".join(rows) + "\n"


def default_database_path():
    if getattr(sys, "frozen", False):
        # A one-file executable unpacks into a temporary folder on every run.
        directory = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "PLM Point of Sale"
        directory.mkdir(parents=True, exist_ok=True)
        return directory / "pos.sqlite3"
    return Path(__file__).with_name("pos.sqlite3")


class Store:
    def __init__(self, path=None):
        path = path if path is not None else default_database_path()
        self.db = sqlite3.connect(str(path), timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        with self.db:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS products (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL,
                    price_cents INTEGER NOT NULL CHECK(price_cents >= 0),
                    stock INTEGER NOT NULL CHECK(stock >= 0),
                    tax_rate INTEGER NOT NULL CHECK(tax_rate BETWEEN 0 AND 100)
                );
                CREATE TABLE IF NOT EXISTS sales (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
                    discount_name TEXT NOT NULL, subtotal INTEGER NOT NULL,
                    discount INTEGER NOT NULL, tax INTEGER NOT NULL, total INTEGER NOT NULL,
                    cash INTEGER NOT NULL, change INTEGER NOT NULL, receipt TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sale_items (
                    sale_id INTEGER NOT NULL REFERENCES sales(id),
                    product_id TEXT NOT NULL REFERENCES products(id), name TEXT NOT NULL,
                    quantity INTEGER NOT NULL CHECK(quantity > 0), price_cents INTEGER NOT NULL,
                    subtotal INTEGER NOT NULL, discount INTEGER NOT NULL, tax INTEGER NOT NULL,
                    PRIMARY KEY(sale_id, product_id)
                );
            """)
            self.db.executemany("INSERT OR IGNORE INTO products VALUES (?, ?, ?, ?, ?)", CATALOGUE)

    def products(self):
        return [dict(row) for row in self.db.execute("SELECT * FROM products ORDER BY name")]

    def checkout(self, cart, discount, cash):
        if not cart:
            raise ValueError("Add an item before paying.")
        cash = cash_cents(cash)
        # Lock before reading stock so two open tills cannot sell the last item twice.
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            totals = calculate(self.products(), cart, discount)
            if cash < totals["total"]:
                raise ValueError(f"Insufficient cash. Amount due: {money(totals['total'])}.")
            timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
            cursor = self.db.execute(
                "INSERT INTO sales (created_at, discount_name, subtotal, discount, tax, total, cash, change, receipt) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, '')",
                (timestamp, discount, totals["subtotal"], totals["discount"], totals["tax"],
                 totals["total"], cash, cash - totals["total"]))
            sale_id = cursor.lastrowid
            for line in totals["lines"]:
                self.db.execute("UPDATE products SET stock = stock - ? WHERE id = ?",
                                (line["quantity"], line["product_id"]))
                self.db.execute("INSERT INTO sale_items VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                (sale_id, line["product_id"], line["name"], line["quantity"],
                                 line["price_cents"], line["subtotal"], line["discount"], line["tax"]))
            text = receipt_text(sale_id, timestamp, discount, totals, cash)
            self.db.execute("UPDATE sales SET receipt = ? WHERE id = ?", (text, sale_id))
        return {"id": sale_id, "receipt": text, "cash": cash,
                "change": cash - totals["total"], **totals}

    def receipt(self, sale_id=None):
        if sale_id is None:
            row = self.db.execute("SELECT receipt FROM sales ORDER BY id DESC LIMIT 1").fetchone()
        else:
            row = self.db.execute("SELECT receipt FROM sales WHERE id = ?", (sale_id,)).fetchone()
        if row is None:
            raise ValueError("Complete a payment before opening a receipt.")
        return row["receipt"]

    def close(self):
        self.db.close()
