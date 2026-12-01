"""Shared Tkinter application used by both original launch scripts."""

from pathlib import Path
import sqlite3
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from pos_core import DISCOUNTS, Store, calculate, money, stock_rows


class POS:
    def __init__(self, root, database=None):
        self.root = root
        self.store = Store(database)
        self.cart = {}
        self.sale = None
        self.stock_window = None
        self.products = self.store.products()
        self.product_buttons = {}
        self.discount = tk.StringVar(root, "None")
        self.cash = tk.StringVar(root, "0")
        self.change = tk.StringVar(root, "")
        self.status = tk.StringVar(root, "Choose products to start a sale.")
        self.amounts = {name: tk.StringVar(root, money(0))
                        for name in ("subtotal", "discount", "tax", "total")}

        root.title("PLM Point of Sale")
        root.geometry(f"{min(1350, root.winfo_screenwidth() - 40)}x"
                      f"{min(750, root.winfo_screenheight() - 80)}+0+0")
        root.minsize(1000, 640)
        root.configure(bg="#cbd4c2")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.option_add("*Font", ("Segoe UI", 10))

        shell = ttk.Frame(root, padding=12)
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(1, weight=3)
        shell.columnconfigure(2, weight=4)
        shell.rowconfigure(1, weight=1)
        tk.Label(shell, text="PLM Point of Sale", bg="#5b7f77", fg="white",
                 font=("Segoe UI", 18, "bold"), anchor="w", padx=12, pady=8).grid(
                     row=0, column=0, columnspan=3, sticky="ew", pady=(0, 12))

        actions = ttk.LabelFrame(shell, text="Sale", padding=10)
        actions.grid(row=1, column=0, sticky="ns", padx=(0, 10))
        ttk.Label(actions, text="Discount").pack(anchor="w", pady=(0, 5))
        self.discount_box = ttk.Combobox(actions, textvariable=self.discount,
                                        values=tuple(DISCOUNTS), state="readonly", width=21)
        self.discount_box.pack(fill="x")
        self.discount_box.bind("<<ComboboxSelected>>", lambda event: self.refresh_cart())
        self.remove_button = ttk.Button(actions, text="Remove selected item", command=self.remove_item)
        self.remove_button.pack(fill="x", pady=(20, 8))
        ttk.Button(actions, text="New sale / Reset", command=self.new_sale).pack(fill="x", pady=4)
        ttk.Button(actions, text="Browse stocks", command=self.browse_stocks).pack(fill="x", pady=(20, 4))
        ttk.Button(actions, text="Receipt", command=self.show_receipt).pack(fill="x", pady=4)
        ttk.Button(actions, text="Exit", command=self.close).pack(side="bottom", fill="x")

        cart_frame = ttk.LabelFrame(shell, text="Cart", padding=8)
        cart_frame.grid(row=1, column=1, sticky="nsew", padx=(0, 10))
        cart_frame.rowconfigure(0, weight=1)
        cart_frame.columnconfigure(0, weight=1)
        self.POS_records = ttk.Treeview(cart_frame, columns=("name", "qty", "amount"),
                                       show="headings", selectmode="browse")
        for name, title, width in (("name", "Item", 210), ("qty", "Qty", 45),
                                   ("amount", "Before discount / tax", 145)):
            self.POS_records.heading(name, text=title)
            self.POS_records.column(name, width=width, minwidth=width if name != "name" else 100,
                                    anchor="w" if name == "name" else "e")
        self.POS_records.grid(row=0, column=0, sticky="nsew")
        scroll_y = ttk.Scrollbar(cart_frame, orient="vertical", command=self.POS_records.yview)
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x = ttk.Scrollbar(cart_frame, orient="horizontal", command=self.POS_records.xview)
        scroll_x.grid(row=1, column=0, sticky="ew")
        self.POS_records.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)

        products_frame = ttk.LabelFrame(shell, text="Items - click to add one", padding=8)
        products_frame.grid(row=1, column=2, sticky="nsew")
        canvas = tk.Canvas(products_frame, highlightthickness=0, bg="#b3dec1", width=450)
        product_scroll = ttk.Scrollbar(products_frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=product_scroll.set)
        product_scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        grid = tk.Frame(canvas, bg="#b3dec1")
        grid_id = canvas.create_window((0, 0), window=grid, anchor="nw")
        grid.bind("<Configure>", lambda event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(grid_id, width=event.width))
        for column in range(3):
            grid.columnconfigure(column, weight=1, uniform="products")
        for index, product in enumerate(self.products):
            button = tk.Button(grid, text=f"{product['name']}\n{money(product['price_cents'])}",
                               command=lambda key=product["id"]: self.add_item(key),
                               wraplength=125, height=4, bg="white", fg="#18352e",
                               activebackground="#cbd4c2", relief="groove", bd=1)
            button.grid(row=index // 3, column=index % 3, sticky="nsew", padx=4, pady=4)
            self.product_buttons[product["id"]] = button

        footer = ttk.Frame(shell, padding=(0, 12, 0, 0))
        footer.grid(row=2, column=0, columnspan=3, sticky="ew")
        footer.columnconfigure(0, weight=1)
        footer.columnconfigure(1, weight=1)
        totals_frame = ttk.LabelFrame(footer, text="Totals", padding=10)
        totals_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        totals_frame.columnconfigure(1, weight=1)
        for row, name in enumerate(self.amounts):
            ttk.Label(totals_frame, text=name.title()).grid(row=row, column=0, sticky="w")
            ttk.Label(totals_frame, textvariable=self.amounts[name],
                      font=("Segoe UI", 12, "bold") if name == "total" else ("Segoe UI", 10)).grid(
                          row=row, column=1, sticky="e", padx=(25, 0))
        payment = ttk.LabelFrame(footer, text="Cash payment", padding=10)
        payment.grid(row=0, column=1, sticky="nsew")
        payment.columnconfigure(1, weight=1)
        ttk.Label(payment, text="Cash received (PHP)").grid(row=0, column=0, sticky="w", padx=(0, 10))
        self.cash_entry = ttk.Entry(payment, textvariable=self.cash, justify="right")
        self.cash_entry.grid(row=0, column=1, sticky="ew")
        self.cash_entry.bind("<Return>", lambda event: self.pay())
        self.cash.trace_add("write", lambda *args: self.change.set(""))
        ttk.Label(payment, text="Change").grid(row=1, column=0, sticky="w", pady=8)
        ttk.Label(payment, textvariable=self.change).grid(row=1, column=1, sticky="e")
        self.pay_button = ttk.Button(payment, text="Pay and save sale", command=self.pay)
        self.pay_button.grid(row=2, column=0, columnspan=2, sticky="ew")
        ttk.Label(shell, textvariable=self.status, wraplength=950).grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.refresh_cart()

    def error(self, error):
        messagebox.showerror("PLM Point of Sale", str(error), parent=self.root)

    def add_item(self, product_id):
        if self.sale is not None:
            return
        candidate = dict(self.cart)
        candidate[product_id] = candidate.get(product_id, 0) + 1
        try:
            products = self.store.products()
            calculate(products, candidate, self.discount.get())
        except (ValueError, sqlite3.Error) as error:
            self.error(error)
            return
        self.products = products
        self.cart = candidate
        self.status.set("Add more items, choose a discount, then enter cash and pay.")
        self.refresh_cart()

    def remove_item(self):
        if self.sale is not None:
            return
        selected = self.POS_records.selection()
        if not selected:
            self.error("Select an item in the cart to remove.")
            return
        self.cart.pop(selected[0], None)
        self.refresh_cart()

    def refresh_cart(self):
        totals = self.sale if self.sale is not None else calculate(self.products, self.cart, self.discount.get())
        children = self.POS_records.get_children()
        if children:
            self.POS_records.delete(*children)
        for line in totals["lines"]:
            self.POS_records.insert("", "end", iid=line["product_id"],
                                    values=(line["name"], line["quantity"], money(line["subtotal"])))
        for name, variable in self.amounts.items():
            variable.set(money(totals[name]))
        paid = self.sale is not None
        self.pay_button.configure(state="disabled" if paid or not self.cart else "normal")
        self.remove_button.configure(state="disabled" if paid or not self.cart else "normal")
        self.cash_entry.configure(state="disabled" if paid else "normal")
        self.discount_box.configure(state="disabled" if paid else "readonly")
        for product in self.products:
            unavailable = product["stock"] <= self.cart.get(product["id"], 0)
            self.product_buttons[product["id"]].configure(state="disabled" if paid or unavailable else "normal")
        self.change.set(money(self.sale["change"]) if paid else "")

    def pay(self):
        if self.sale is not None:
            return
        try:
            self.sale = self.store.checkout(self.cart, self.discount.get(), self.cash.get())
        except (ValueError, sqlite3.Error) as error:
            self.error(error)
            return
        self.status.set(f"Sale #{self.sale['id']} saved. Change: {money(self.sale['change'])}. "
                        "Open Receipt or start a New sale.")
        self.refresh_cart()
        if self.stock_window is not None and self.stock_window.winfo_exists():
            self.refresh_stocks()

    def new_sale(self):
        if self.cart and self.sale is None and not messagebox.askyesno(
                "New sale", "Discard the unpaid cart?", parent=self.root):
            return
        try:
            products = self.store.products()
        except sqlite3.Error as error:
            self.error(error)
            return
        self.products = products
        self.cart.clear()
        self.sale = None
        self.discount.set("None")
        self.cash.set("0")
        self.status.set("Choose products to start a sale.")
        self.refresh_cart()

    def browse_stocks(self):
        if self.stock_window is not None and self.stock_window.winfo_exists():
            self.refresh_stocks()
            self.stock_window.lift()
            return
        window = self.stock_window = tk.Toplevel(self.root)
        window.title("Available Stocks")
        window.geometry("800x450")
        window.minsize(600, 300)
        query = tk.StringVar(window)
        order = ["name", False]
        search_frame = ttk.Frame(window, padding=10)
        search_frame.pack(fill="x")
        ttk.Label(search_frame, text="Search items").pack(side="left", padx=(0, 10))
        ttk.Entry(search_frame, textvariable=query).pack(side="left", fill="x", expand=True)
        table_frame = ttk.Frame(window, padding=(10, 0, 10, 10))
        table_frame.pack(fill="both", expand=True)
        table = ttk.Treeview(table_frame, columns=("name", "price_cents", "stock"), show="headings")
        for column, title, width in (("name", "Item", 400), ("price_cents", "Price (PHP)", 130),
                                     ("stock", "Available stock", 130)):
            table.heading(column, text=title, command=lambda key=column: sort(key))
            table.column(column, width=width, anchor="w" if column == "name" else "e")
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=table.yview)
        scroll.pack(side="right", fill="y")
        table.configure(yscrollcommand=scroll.set)
        table.pack(fill="both", expand=True)

        def refresh():
            try:
                rows = stock_rows(self.store.products(), query.get(), *order)
            except sqlite3.Error as error:
                self.error(error)
                return
            children = table.get_children()
            if children:
                table.delete(*children)
            for product in rows:
                table.insert("", "end", values=(product["name"], money(product["price_cents"]), product["stock"]))

        def sort(column):
            order[:] = [column, not order[1] if order[0] == column else False]
            refresh()

        self.refresh_stocks = refresh
        query.trace_add("write", lambda *args: refresh())
        window.bind("<FocusIn>", lambda event: refresh() if event.widget == window else None)
        refresh()

    def show_receipt(self):
        if self.cart and self.sale is None:
            self.error("Complete payment for the current cart before opening its receipt.")
            return
        try:
            receipt = self.store.receipt(self.sale["id"] if self.sale else None)
        except (ValueError, sqlite3.Error) as error:
            self.error(error)
            return
        window = tk.Toplevel(self.root)
        window.title("PLM Point of Sale Receipt")
        window.geometry("680x600")
        buttons = ttk.Frame(window, padding=8)
        buttons.pack(side="bottom", fill="x")
        text = tk.Text(window, font=("Courier New", 11), wrap="none")
        vertical = ttk.Scrollbar(window, orient="vertical", command=text.yview)
        vertical.pack(side="right", fill="y")
        horizontal = ttk.Scrollbar(window, orient="horizontal", command=text.xview)
        horizontal.pack(side="bottom", fill="x")
        text.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        text.pack(fill="both", expand=True)
        text.insert("1.0", receipt)
        text.configure(state="disabled")

        def save():
            filename = filedialog.asksaveasfilename(parent=window, title="Save receipt",
                                                   initialfile="receipt.txt", defaultextension=".txt",
                                                   filetypes=(("Text receipt", "*.txt"),))
            if filename:
                try:
                    Path(filename).write_text(receipt, encoding="utf-8")
                except OSError as error:
                    messagebox.showerror("Save receipt", str(error), parent=window)

        ttk.Button(buttons, text="Save receipt...", command=save).pack(side="left")
        ttk.Button(buttons, text="Close", command=window.destroy).pack(side="right")

    def close(self):
        if self.cart and self.sale is None and not messagebox.askyesno(
                "Exit", "An unpaid cart is open. Discard it and exit?", parent=self.root):
            return
        self.store.close()
        self.root.destroy()


def main():
    root = tk.Tk()
    root.withdraw()
    try:
        POS(root)
    except (sqlite3.Error, OSError) as error:
        messagebox.showerror("Cannot open PLM Point of Sale",
                             f"Could not open the sales database.\n{error}", parent=root)
        root.destroy()
        return
    root.deiconify()
    root.mainloop()
