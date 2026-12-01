# PLM Point of Sale

A Python and Tkinter point-of-sale demo for school supplies. It includes a
searchable inventory, cash checkout, and receipts saved in SQLite.

Extract the entire project folder. From that folder, run the app with Python
3.10 or later with Tkinter installed:

```powershell
python PLM-Point-of-Sale.py
```

`PLM-Point-of-Sale.py` is the main launcher. The older filename
`PLM-Point-of-Sale-added-functions-1.py` opens the same app. Keep
`pos_app.py` and `pos_core.py` beside the launchers. Product buttons display
names and prices, so the app runs without the original photos or third-party
packages.

Click products to add them; repeated clicks increase quantity. Remove selected
item removes that entire product row. Choose a discount, enter cash, and select
**Pay and save sale**. A successful payment saves the sale and reduces stock in
one database transaction. The paid cart is locked until **New sale / Reset**.
Resetting an unpaid cart requires confirmation and does not change stock.

**Receipt** opens the paid sale, or the most recent saved sale when the cart is
empty, including after restarting the app. **Save receipt...** exports a text
copy that can be printed from a text editor. The app does not send jobs directly
to a receipt printer.

## Prices and discount policy

The catalogue in `pos_core.py` keeps the original stock-list prices, including
the stapler at PHP 121.05 and crayons at PHP 41.00. Prices exclude configured tax.

| Discount | Rate |
| --- | ---: |
| None | 0% |
| Senior Citizen | 32% |
| Student | 20% |
| Employee | 40% |
| PWD | 20% |

These are the main script's project settings, not a claim about statutory
discount eligibility or tax compliance. Confirm the store's actual rules before
using it for real sales. Discounts apply to every product. Tax is calculated at
12% on each discounted product line, except PLM Plastic and PLM Ecobag (0%).
Discount and tax amounts round half-up to the nearest cent per product line.
All totals, payments, and receipts use this same calculation.

## Saved data

When running the Python scripts, the app creates `pos.sqlite3` next to the
scripts on first launch. The packaged EXE instead saves it at
`%LOCALAPPDATA%\PLM Point of Sale\pos.sqlite3`, outside the installation and
temporary extraction folders. It stores
products, remaining stock, completed sales, sale items, and receipt snapshots.
The initial catalogue is seeded once; restarting never replenishes sold stock.
Keep a backup of this database with the app closed. Unpaid carts are not saved.
The included inventory is sample data. Restocking and product editing do not
have a user interface in this version. Editing the initial catalogue does not
overwrite products already stored in an existing database.

## Checks

```powershell
python -m unittest discover -s tests -v
```

Tests use temporary databases and do not modify the app's inventory. The GUI
tests require Tkinter and a desktop session. They cover calculation consistency,
cash validation, stock limits, failed-write rollback, persistence, concurrent
checkout, cart actions, duplicate-payment prevention, and receipt previews.

## Build a Windows EXE and installer

1. Use a Windows computer with **64-bit Python 3.10 or later**, including Tkinter.
2. Install [Inno Setup](https://jrsoftware.org/isdl.php) if you want a setup wizard
   with Start-menu shortcuts and an uninstaller. Its normal installation location
   is detected automatically (versions 6 and 7).
3. Double-click `Build-POS.cmd` in this folder. Keep its window open until it
   reports success. The first build needs internet access to download PyInstaller
   and its build dependencies into `.build-venv`.

Alternatively, run `python build.py` from this folder. If Inno Setup is in a
custom location, add the directory containing `ISCC.exe` to PATH first.

| Output | Purpose |
| --- | --- |
| `dist\PLM-POS.exe` | Standalone app; runs without installing Python |
| `dist\PLM-POS-Setup-1.0.0.exe` | Installer to distribute; requires Inno Setup during the build |

The build runs the tests first and stops if they fail. Without Inno Setup, it
still creates the standalone EXE and explains how to create the installer.
The resulting app targets 64-bit Windows 10/11. The installer installs for the
current Windows user without requesting administrator privileges. It creates a
Start-menu shortcut and offers an optional desktop shortcut. Uninstalling removes
the app but preserves the user's sales database.

Existing sales are not bundled or automatically copied. To carry over a database
from the Python version, close both copies of the app, back up both databases,
and copy the source `pos.sqlite3` to the packaged app's data location before its
first use. Do not overwrite a database containing sales you need to retain.

These builds are unsigned. Windows may show an unknown-publisher warning when
someone downloads the installer. Code signing is a separate distribution step.
To release a new version, update `AppVersion` in `packaging\PLM-POS.iss` and the
version fields in `packaging\version_info.txt` before rebuilding.
