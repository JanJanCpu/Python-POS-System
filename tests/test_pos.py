from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import sqlite3
import unittest
from unittest.mock import patch

from pos_core import CATALOGUE, DISCOUNTS, Store, calculate, cash_cents, stock_rows


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)

    def test_money_validation(self):
        for text, expected in (("100", 10000), (" 16.59 ", 1659), ("0", 0),
                               ("0.10", 10), ("999999999.99", 99999999999)):
            with self.subTest(text=text):
                self.assertEqual(cash_cents(text), expected)
        for text in ("", "abc", "NaN", "sNaN", "Infinity", "-1", "1.001", "1e999", "1000000000"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                cash_cents(text)

    def test_catalogue_names_prices_and_crayons(self):
        products = {p["id"]: p for p in self.store.products()}
        self.assertEqual(len(products), 25)
        self.assertEqual(products["stapler"]["name"], "KW-Trio Stapler")
        self.assertEqual(products["stapler"]["price_cents"], 12105)
        self.assertEqual(products["correction_tape"]["price_cents"], 3700)
        totals = calculate(self.store.products(), {"crayons": 1})
        self.assertEqual((totals["subtotal"], totals["tax"], totals["total"]), (4100, 492, 4592))

    def test_discounts_payment_and_receipt_reconcile(self):
        for discount, rate in DISCOUNTS.items():
            with self.subTest(discount=discount):
                sale = self.store.checkout({"pencil": 1}, discount, "100")
                self.assertEqual(sale["discount"], 4000 * rate // 100)
                self.assertEqual(sale["total"] + sale["change"], 10000)
                self.assertEqual(sale["total"], sale["subtotal"] - sale["discount"] + sale["tax"])
                self.assertEqual(self.store.receipt(sale["id"]), sale["receipt"])
        student = calculate(self.store.products(), {"pencil": 1}, "Student (20%)")
        self.assertEqual((student["total"], student["tax"]), (3584, 384))

    def test_bag_tax_is_independent_of_insertion_order(self):
        first = calculate(self.store.products(), {"pencil": 1, "plastic": 1})
        second = calculate(self.store.products(), {"plastic": 1, "pencil": 1})
        self.assertEqual(first, second)
        self.assertEqual((first["subtotal"], first["tax"], first["total"]), (4200, 480, 4680))

    def test_cent_rounding_and_multiple_quantities(self):
        totals = calculate(self.store.products(), {"glue": 3}, "Student (20%)")
        self.assertEqual((totals["subtotal"], totals["discount"], totals["tax"], totals["total"]),
                         (4977, 995, 478, 4460))

    def test_rejected_checkout_does_not_change_stock_or_sales(self):
        original = self.store.products()
        cases = [({}, "None", "100"), ({"pencil": 1}, "None", "1"),
                 ({"pencil": 71}, "None", "100000"), ({"pencil": 0}, "None", "100"),
                 ({"pencil": -1}, "None", "100"), ({"pencil": 1.5}, "None", "100"),
                 ({"pencil": True}, "None", "100"), ({"unknown": 1}, "None", "100"),
                 ({"pencil": 1}, "Unknown", "100"), ({"pencil": 1}, "None", "abc")]
        for cart, discount, cash in cases:
            with self.subTest(cart=cart, discount=discount, cash=cash), self.assertRaises(ValueError):
                self.store.checkout(cart, discount, cash)
            self.assertEqual(self.store.products(), original)
            self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 0)

    def test_storage_failure_rolls_back_entire_sale(self):
        self.store.db.execute("""CREATE TRIGGER fail_items BEFORE INSERT ON sale_items
                                 BEGIN SELECT RAISE(ABORT, 'simulated disk write failure'); END""")
        original = self.store.products()
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.checkout({"pencil": 2, "plastic": 1}, "None", "100")
        self.assertEqual(self.store.products(), original)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 0)

    def test_persistence_and_current_receipt_date(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "test.sqlite3"
            store = Store(path)
            try:
                sale = store.checkout({"pencil": 2}, "None", "100")
            finally:
                store.close()
            reopened = Store(path)
            try:
                pencil = next(p for p in reopened.products() if p["id"] == "pencil")
                self.assertEqual(pencil["stock"], 68)
                self.assertEqual(reopened.receipt(), sale["receipt"])
                self.assertIn(datetime.now().astimezone().date().isoformat(), reopened.receipt())
                self.assertEqual(reopened.db.execute("SELECT SUM(quantity) FROM sale_items").fetchone()[0], 2)
            finally:
                reopened.close()

    def test_two_tills_cannot_sell_last_item_twice(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "shared.sqlite3"
            store = Store(path)
            with store.db:
                store.db.execute("UPDATE products SET stock = 1 WHERE id = 'calculator'")
            store.close()
            barrier = Barrier(2)

            def pay():
                connection = Store(path)
                try:
                    barrier.wait(timeout=5)
                    try:
                        connection.checkout({"calculator": 1}, "None", "2000")
                        return "sold"
                    except ValueError:
                        return "out of stock"
                finally:
                    connection.close()

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: pay(), range(2)))
            self.assertCountEqual(results, ["sold", "out of stock"])
            check = Store(path)
            try:
                self.assertEqual(check.db.execute("SELECT stock FROM products WHERE id='calculator'").fetchone()[0], 0)
                self.assertEqual(check.db.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 1)
            finally:
                check.close()

    def test_stock_filter_survives_sort_in_both_directions(self):
        for descending in (True, False):
            rows = stock_rows(self.store.products(), "pencil", "price_cents", descending)
            self.assertTrue(rows)
            self.assertTrue(all("pencil" in p["name"].lower() for p in rows))
            self.assertEqual([p["price_cents"] for p in rows],
                             sorted([p["price_cents"] for p in rows], reverse=descending))
        self.assertEqual(stock_rows(self.store.products(), "does not exist"), [])

    def test_receipt_requires_saved_sale(self):
        with self.assertRaises(ValueError):
            self.store.receipt()


class GuiTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from pos_app import POS
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = POS(self.root, ":memory:")
        self.error_patch = patch("pos_app.messagebox.showerror")
        self.error = self.error_patch.start()
        self.addCleanup(self.error_patch.stop)
        self.addCleanup(self.root.destroy)
        self.addCleanup(self.app.store.close)
        self.root.update_idletasks()

    def test_add_remove_and_validation(self):
        self.app.add_item("pencil")
        self.app.add_item("pencil")
        self.assertEqual(self.app.POS_records.item("pencil", "values")[1], "2")
        self.app.POS_records.selection_set("pencil")
        self.app.remove_item()
        self.assertEqual(self.app.cart, {})
        self.assertEqual(self.app.amounts["total"].get(), "PHP 0.00")
        self.app.remove_item()
        self.error.assert_called_once()

    def test_pay_once_lock_cart_and_reprint(self):
        self.app.add_item("pencil")
        self.app.discount.set("Student (20%)")
        self.app.refresh_cart()
        self.app.cash.set("100")
        self.app.pay_button.invoke()
        self.assertEqual(self.app.change.get(), "PHP 64.16")
        self.assertEqual(str(self.app.pay_button["state"]), "disabled")
        self.app.pay()
        self.app.add_item("pencil")
        self.assertEqual(self.app.store.db.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 1)
        self.assertEqual(self.app.cart, {"pencil": 1})
        self.app.show_receipt()
        self.app.new_sale()
        self.app.show_receipt()
        self.assertEqual(self.app.cart, {})
        self.assertEqual(self.app.amounts["total"].get(), "PHP 0.00")
        self.error.assert_not_called()

    def test_invalid_payment_keeps_unpaid_cart(self):
        self.app.add_item("crayons")
        for cash in ("abc", "1", "NaN"):
            self.app.cash.set(cash)
            self.app.pay()
            self.assertIsNone(self.app.sale)
            self.assertEqual(self.app.cart, {"crayons": 1})
        self.assertEqual(self.error.call_count, 3)
        self.app.show_receipt()
        self.assertEqual(self.error.call_count, 4)

    def test_cart_can_be_edited_after_stock_changes_elsewhere(self):
        self.app.add_item("pencil")
        with self.app.store.db:
            self.app.store.db.execute("UPDATE products SET stock = 0 WHERE id = 'pencil'")

        self.app.add_item("notebook")
        self.error.assert_called_once()
        self.assertEqual(self.app.cart, {"pencil": 1})

        self.app.discount.set("Student (20%)")
        self.app.refresh_cart()
        self.app.POS_records.selection_set("pencil")
        self.app.remove_item()
        self.app.add_item("notebook")
        self.assertEqual(self.app.cart, {"notebook": 1})
        self.assertEqual(self.app.amounts["total"].get(), "PHP 17.92")

    def test_stock_window_refresh_and_startup_without_images(self):
        self.assertEqual(len(self.app.product_buttons), len(CATALOGUE))
        self.app.browse_stocks()
        self.app.add_item("pencil")
        self.app.cash.set("100")
        self.app.pay()
        self.app.refresh_stocks()
        self.app.stock_window.destroy()
        self.app.browse_stocks()
        self.root.update_idletasks()
        self.error.assert_not_called()


if __name__ == "__main__":
    unittest.main()
