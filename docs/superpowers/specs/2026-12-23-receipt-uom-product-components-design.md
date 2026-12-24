# Receipt UOM Conversion & Product Stock Components Design

**Date:** 2026-12-23  
**Status:** Draft for Review  
**Supersedes:** `docs/superpowers/specs/2026-12-23-production-recipes-design.md`

---

## 1. Objective & Business Rationale

Remove the separate **Produksi** (`Setting Resep` and `Masak / Produksi`) subsystem entirely. FRC outlets should not need a separate recipe setup menu or batch production entry step: as soon as raw materials or goods are received via **Penerimaan Barang**, they must be immediately sellable at **Kasir** with automatic stock deduction and accurate COGS/HPP.

Real ERPNext (`Harga Outlet`) master data already defines `UOM Conversion Detail` between purchasing/sales UOM (`sales_uom`) and retail/stock UOM (`stock_uom`):
- `Dough Ropi Coklat / Butter / Keju`: `1 Pack = 12 Pcs` (`Croissant = 6 Pcs`, `Gempi = 3 Pcs`)
- `Air Mineral Outlet (600 ml)`: `1 ctn = 24 Botol`
- `Coffee Latte (500 g)`: `1 Pack = 500 g` (`Coffee Classic = 120 g`, `Jasmine Green Tea = 750 g`, `Dark Cocoa Drink = 1000 g`)
- `Gelas (14 oz) (50 pcs)`: `1 slop = 50 Pcs`

Combining automatic **Purchase-to-Stock UOM Conversion on Purchase Receipt** with an optional **Stock Components (`components`)** table directly inside **`Katalog → Produk`** handles all three operational cases cleanly with zero extra menus:
1. **Direct resale (0 components):** e.g., `Air Mineral Outlet (600 ml)` received as `1 ctn` (`+24 Botol`) → toggle `Tampil di Kasir = 1` + set price → selling `1 Botol` deducts `1 Botol` directly.
2. **Single-ingredient menu (1 component):** e.g., `Roti Ropi Coklat` deducts `1 Pcs` of `Dough Ropi Coklat` (optionally plus `1 Pcs` of `Plastik Seal Ropi`).
3. **Multi-ingredient drink menu (N components in grams/pcs):** e.g., `Es Coffee Latte` deducts `25 g` of `Coffee Latte (500 g)` + `1 Pcs` of `Gelas (14 oz)` + `1 Pcs` of `Sedotan`.

---

## 2. Scope

### 2.1 Remove Production & Recipes Subsystem
- **Delete DocTypes & DB tables/records on `erp.localhost`:**
  - `POS 2 Recipe`, `POS 2 Recipe Item`, `POS 2 Production`, `POS 2 Production Item`.
- **Delete backend & test files:**
  - `ropi_pos_2/api/production.py`
  - `ropi_pos_2/ropi_pos_2/tests/test_production_api.py`
- **Revert DocType option & registry additions:**
  - `POS 2 Stock Ledger.voucher_type`: remove `POS 2 Production`.
  - `POS 2 HPP History.source`: remove `Production`.
  - Remove `POS 2 Recipe` and `POS 2 Production` references from `hooks.py`, `security.py`, `api/common.py`, `api/admin.py`, and `api/catalog.py`.
- **Keep `POS 2 Order Item.recipe_deductions_json`:**
  - Retained as-is to persist exact ingredient deduction snapshots per order line for Void and partial Return restoration (zero unnecessary column churn).
- **Delete frontend files & revert navigation:**
  - Delete `POS/src/pages/ProductionRecipesPage.vue`, `POS/src/pages/ProductionRunsPage.vue`, `POS/src/__tests__/productionPages.test.js`.
  - Remove `Produksi` sidebar parent, `/production/recipes`, `/production/runs` from `POS/src/router/index.js`, `POS/src/components/layout/AppShell.vue`, `POS/src/pages/InventoryLedgerPage.vue`, `POS/src/utils/inventoryHelpers.js`, `POS/src/utils/i18n.js`, `POS/src/__tests__/router.test.js`, and `POS/src/__tests__/appShell.test.js`.
- **Remove superseded docs:**
  - Delete `docs/superpowers/specs/2026-12-23-production-recipes-design.md` and `docs/superpowers/plans/2026-12-23-production-recipes.md`.

### 2.2 Non-Goals
- No modifications to ERPNext core DocTypes, workflows, inventory, or accounting.
- No multi-level nested components (1-level flat components only).
- No separate UOM master table or batch cooking/production workflow.

---

## 3. Data Model Changes

### 3.1 `POS 2 Product` (Additive Fields + Child Table)
Add the following fields to `ropi_pos_2/ropi_pos_2/doctype/pos_2_product/pos_2_product.json`:
- `purchase_uom` (`Data`, optional, default `""`): Purchasing/PO UOM label (e.g., `Pack`, `ctn`, `slop`). When blank, purchasing uses `unit` (1:1).
- `purchase_conversion_factor` (`Float`, default `1`): Number of stock units (`unit`) contained in `1` purchase unit (`purchase_uom`). Must be `> 0`. When `purchase_uom` is blank or equals `unit`, normalized to `1`.
- `components` (`Table`, options `POS 2 Product Component`): Optional list of raw-material products deducted per `1` sold unit of this product.

### 3.2 `POS 2 Product Component` (New Child Table DocType)
Child table (`istable: 1`, module `Ropi POS 2`):
- `ingredient` (`Link` → `POS 2 Product`, `reqd: 1`, `in_list_view: 1`)
- `qty` (`Float`, `reqd: 1`, `in_list_view: 1`) — quantity of `ingredient` (in the ingredient's stock `unit`) deducted per `1` unit sold of the parent product.

### 3.3 `POS 2 Purchase Receipt Item` (Snapshot Fields)
Add snapshot fields to `ropi_pos_2/ropi_pos_2/doctype/pos_2_purchase_receipt_item/pos_2_purchase_receipt_item.json`:
- `purchase_uom` (`Data`, read-only): UOM used on the receipt line (e.g., `Pack`).
- `conversion_factor` (`Float`, default `1`, read-only): Conversion factor applied at receipt posting time.
- `stock_qty` (`Float`, read-only): Exact stock quantity posted to `POS 2 Stock Ledger` (`qty * conversion_factor`).

---

## 4. Backend Architecture & Flows

### 4.1 HQ Bridge (`ropi_pos_2/hq_bridge.py`)
1. **Always load `UOM Conversion Detail` when `target_uom != stock_uom`:**
   - Update `_items_needing_uom_conversion` so any item where `target_uom != stock_uom` (even if an `Item Price` already exists for `target_uom`) loads its `UOM Conversion Detail`.
2. **Expose stock UOM & conversion factor on normalized HQ catalog items:**
   - Keep existing keys unchanged (`hq_item_code`, `item_name`, `item_group`, `stock_uom` = purchasing/sales UOM `target_uom`, `hq_rate` = price per `target_uom`) for full backwards compatibility with `PoFormDialog` and existing callers.
   - Add two keys:
     - `base_stock_uom`: actual ERPNext `Item.stock_uom` (e.g., `Pcs`, `Botol`, `g`).
     - `conversion_factor`: positive float from `UOM Conversion Detail` for `target_uom` (defaults to `1.0` when `target_uom == base_stock_uom` or no positive conversion row exists).
3. **Preserve ERPNext Sales Order UOM on PO sync/revise:**
   - In `_resolve_po_items` (when building Sales Order items sent to ERPNext), read `purchase_uom` from `POS 2 Product` first and fall back to `unit` name (`product_meta.purchase_uom or unit_names_by_id.get(product_meta.unit, "")`).
   - Result: ERPNext Sales Orders continue receiving `qty = 2`, `uom = "Pack"`, `rate = 36000`.

### 4.2 Purchasing (`ropi_pos_2/api/purchasing.py`)
1. **Auto-create HQ product (`_ensure_hq_products`):**
   - `unit`: `ensure_outlet_unit(outlet, meta.get("base_stock_uom") or meta.get("stock_uom"))` (e.g., `Pcs`, `Botol`, `g`).
   - `purchase_uom`: `target_uom` if `target_uom.lower() != base_stock_uom.lower()` else `""`.
   - `purchase_conversion_factor`: `conversion_factor` (if `purchase_uom` is set and factor `> 0`, else `1.0`).
   - `hpp`: `initial_purchase_rate / conversion_factor` (unit cost per stock UOM).
   - `show_in_pos`: `0` (remains hidden until manager enables it and assigns a price in `Daftar Harga Jual`).
2. **PO serialization & display:**
   - PO items serialize `purchase_uom` (fallback `unit_name`), `unit_name` (stock UOM), and `conversion_factor` so `PoFormDialog` and `ReceiptCreateDialog` display the purchasing UOM (`Pack`, `ctn`, `slop`) alongside `Qty` and live stock conversion preview (`= +24 Pcs`).
3. **Purchase Receipt posting (`create_purchase_receipt`, `_build_po_receipt_items`, `_build_standalone_receipt_items`):**
   - Keep `qty`, `unit_cost`, `line_total`, `grand_total`, `outstanding_amount`, and PO `received_qty` strictly in **purchase UOM** (so PO progress & Accounts Payable remain 100% consistent with supplier invoices).
   - Resolve `conversion_factor` from the product's `purchase_conversion_factor` (`> 0`, default `1`, or `1` if `purchase_uom` is blank).
   - Compute:
     - `stock_qty = qty * conversion_factor` (quantized cleanly via `Decimal`)
     - `stock_unit_cost = line_total / stock_qty` (so `stock_qty * stock_unit_cost == line_total` within rounding, updating weighted-average HPP per stock UOM).
   - Persist `purchase_uom`, `conversion_factor`, and `stock_qty` on each `POS 2 Purchase Receipt Item`.
   - Pass `{"product": product, "qty_change": stock_qty, "unit_cost": stock_unit_cost}` into `inventory_engine.apply_stock_movements`.

### 4.3 Catalog API (`ropi_pos_2/api/catalog.py`)
1. **Extend `list_products` / `get_product` / `create_product` / `update_product`:**
   - Support `purchase_uom`, `purchase_conversion_factor`, and `components` (`[{ingredient, qty}]`).
   - Normalize `purchase_conversion_factor`: if `purchase_uom` is blank or case-insensitively equal to the product's `unit_name`, store `purchase_uom = ""` and `purchase_conversion_factor = 1`. Otherwise require `purchase_conversion_factor > 0`.
   - Validate `components`:
     - Every `ingredient` must exist, be active, belong to the same `outlet`, and not equal the product itself.
     - No duplicate `ingredient` entries in the same product.
     - Every `qty` must be strictly `> 0`.
     - **No chaining:** an `ingredient` cannot itself have `components`, and a product currently referenced as an `ingredient` by any active product in the outlet cannot have `components` saved on it.
   - Protect deletion/archiving (`delete_product`, or `update_product(..., is_active=0)`): block if the product is referenced as an `ingredient` in any active product's `components`.
   - Include enriched component metadata on product responses (`components`: `[{ingredient, ingredient_name, unit_name, qty, hpp, current_stock}]`, `has_components`, `estimated_component_hpp`, `available_from_components`).

### 4.4 Cashier & Orders (`ropi_pos_2/api/cashier.py`, `ropi_pos_2/api/orders.py`)
1. **Helper `load_product_components(outlet, product_names)`** (placed in `ropi_pos_2/api/catalog.py` or a tiny shared helper imported by `cashier.py`):
   - Bulk-loads `POS 2 Product Component` rows for active products in `outlet` in a single query.
2. **Cashier Catalog (`get_cashier_catalog`):**
   - For products with `components`:
     - Compute `current_stock = floor(min(ingredient.current_stock / comp.qty))` (clamped at `>= 0` when `allow_negative_stock == 0`, or signed floor if needed; matching existing virtual stock display logic).
     - Compute `hpp = sum(comp.qty * ingredient.hpp)`.
3. **Checkout (`create_order`):**
   - Works identically for standalone products and products inside **Packages (`POS 2 Package`)**.
   - If a sold product has `components` (triggered whenever `components` is non-empty, regardless of parent `track_stock`; each ingredient respects its own `track_stock` flag):
     - Do **not** deduct the parent product's own `current_stock`.
     - Deduct each `ingredient` by `sold_qty * comp.qty` via `inventory_engine.apply_stock_movements` (respecting `outlet.allow_negative_stock`), voucher type `POS 2 Order`.
     - Compute the line item's `hpp` from actual locked ingredient `hpp` values.
     - Save snapshot JSON into `POS 2 Order Item.recipe_deductions_json`: `[{"product": ing_name, "qty": total_deducted_qty}]`.
   - If a sold product has **no** `components`: existing direct stock deduction unchanged.
4. **Void & Return (`void_order`, `return_order`):**
   - Already reads `POS 2 Order Item.recipe_deductions_json` and restores exact snapshot-scaled ingredient quantities (`void`: full restore; `return`: proportional `return_qty / orig_qty`). Keep this logic intact with zero behavioral regression.

### 4.5 Inventory Stock List (`ropi_pos_2/api/inventory.py`)
- In `get_stock_list` (or stock overview API), include `has_components`, `available_from_components`, `purchase_uom`, and `purchase_conversion_factor` so **`Manajemen Stok → Stok Saat Ini`** displays a clear indicator (`Ikut stok bahan (X)`) for component-backed menu products instead of misleadingly showing `0`.
- Reject direct manual stock entries (`create_stock_entry`) on products that have `components` (direct the manager to adjust the underlying raw-material products instead).

---

## 5. Frontend UI/UX Changes

1. **`POS/src/pages/CatalogProductsPage.vue`:**
   - Inside `FormPageSheet`:
     - **Konversi Satuan Beli (Opsional):** compact 2-column row (`Satuan Beli` text input + `Isi per Satuan Beli` numeric input) with helper hint (`Contoh: 1 Pack = 12 Pcs` or `1 Pack = 500 g`, auto-populated for HQ items).
     - **Bahan Baku Dipotong Saat Terjual (Opsional):** dynamic list of rows with `SearchableSelect` (outlet active products excluding self & other component-backed products), numeric `Qty`, read-only ingredient `Satuan` badge (`Pcs`, `g`, etc.), remove button, `+ Tambah Bahan` button, and live **Estimasi HPP Bahan / Unit** summary. Short helper copy: *"Kosongkan jika produk memotong stoknya sendiri. Isi bahan baku (mis. 1 Pcs Dough atau 25 g Bubuk + 1 Pcs Gelas) agar stok bahan otomatis terpotong saat terjual di Kasir."*
   - In product list table: show subtle badge (e.g., `Potong X bahan`) when `has_components` is true.
2. **`POS/src/components/purchasing/PoFormDialog.vue`:**
   - `Satuan` column shows `purchase_uom || unit_name`.
3. **`POS/src/components/purchasing/ReceiptCreateDialog.vue`:**
   - `Satuan` column shows `purchase_uom || unit_name`.
   - When `conversion_factor > 1`, show live converted stock preview beneath/beside qty (e.g., `→ +24 Pcs` / `→ +500 g`) for both PO-linked and standalone receipts.
4. **`POS/src/pages/InventoryStockPage.vue`:**
   - For component-backed products (`has_components`), display `Ikut bahan (X)` badge instead of misleading `0` raw stock, and disable manual stock adjustment on them (adjust the underlying raw materials instead).
5. **Cleanup:**
   - Remove `Produksi` from `AppShell.vue`, `router/index.js`, `InventoryLedgerPage.vue`, `inventoryHelpers.js`, `i18n.js`, and delete `ProductionRecipesPage.vue` & `ProductionRunsPage.vue`.

---

## 6. Verification Plan

- **Database migration & cleanup:** `bench --site erp.localhost migrate` + drop removed `POS 2 Recipe*` / `POS 2 Production*` DocTypes & tables cleanly.
- **Backend Frappe tests:**
  - `test_hq_bridge.py`: verify `base_stock_uom` & `conversion_factor` extraction for `Pack -> 12 Pcs`, `Pack -> 500 g`, `ctn -> 24 Botol` even when `Item Price` already matches `sales_uom`; verify SO sync still sends `purchase_uom`.
  - `test_inventory_purchasing_doctypes.py` / `test_purchasing_api.py`: verify HQ PO auto-creates product with `unit = Pcs/g`, `purchase_uom = Pack`, `purchase_conversion_factor = 12/500`; verify PO-linked & standalone Purchase Receipt post `stock_qty = qty * conversion_factor` and `stock_unit_cost = line_total / stock_qty` while PO `received_qty` and AP `grand_total` remain in purchase UOM.
  - `test_catalog_api.py`: verify `purchase_uom`, `purchase_conversion_factor`, and `components` CRUD + validation (self-ref, duplicates, chaining, archive/delete protection).
  - `test_cashier_api.py` & `test_orders_api.py`: verify single-ingredient (`Roti` → `1 Pcs Dough`), multi-ingredient (`Es Coffee Latte` → `25 g Coffee + 1 Pcs Gelas`), Package containing component product, virtual Cashier stock & HPP calculation, `allow_negative_stock` enforcement, and exact Void & partial Return ingredient restoration.
- **Frontend tests & build:**
  - Update `router.test.js` (26 routes), `appShell.test.js` (no `Produksi`), `catalogPages.test.js` (purchase UOM + components form + live HPP), `purchasingPages.test.js` (Receipt conversion preview `→ +24 Pcs`), `inventoryPages.test.js` (component-backed stock display).
  - Run `npm.cmd run test:run -- --maxWorkers=4` and `npm.cmd run build`.
- **Live server check:** Restart Docker workers (`frappe16-backend-1`, `frappe16-queue-short-1`, `frappe16-queue-long-1`) + `clear-cache`, verify HTTP 200 on local & tunnel serving new bundle, and smoke-test live `list_hq_catalog` returning `base_stock_uom` & `conversion_factor` for `CUST-260161`.
