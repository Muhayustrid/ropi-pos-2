# Outlet Inventory Mode & Unified Batch Production — Design Spec

Date: 2026-12-23
Status: Draft (awaiting user review)

## 1. Purpose & Problem Statement

Franchise (FRC) outlets have different operational readiness levels:
- Some outlets want a **Simple POS ("FreeKasir"-style)** workflow: sell menus at Cashier, place Purchase Orders to HQ (ERPNext), track expenses/payables, and enter finished-product stock numbers manually without managing raw materials, Purchase Receipts, UOM conversions, or recipes.
- Other outlets want **Full Inventory** mode: receive goods with automatic purchase-to-stock UOM conversion, track raw-material stock & ledger movements, and deduct ingredients either **automatically on Cashier checkout** or via **batch production ("Masak / Produksi")**.

This feature introduces an Admin-controlled per-outlet switch (`enable_inventory`) that cleanly separates both operational modes without duplicating recipe tables, losing data when toggling modes, or risking double-deduction of raw materials.

## 2. Goals & Non-Goals

### Goals
1. Add per-outlet `enable_inventory` toggle (default `0` / OFF) managed by Global Admin in `Admin → Outlet, HQ & Training`.
2. **Simple Mode (`enable_inventory = 0`)**:
   - Hide all Inventory-only navigation items and guard direct route/API access.
   - Simplify `Katalog → Produk` to show only sellable menus (`show_in_pos = 1`) with direct manual stock editing (`Stok Saat Ini`), backed by `POS 2 Stock Entry (Adjustment)` so stock & ledger remain audit-consistent.
   - Keep `Belanja → Purchase Order` (including HQ ERPNext catalog selection & Sales Order sync), `Tagihan & Pembayaran`, and `Pengeluaran`, while hiding `Purchase Receipt` and the `"Terima Barang"` action on PO detail.
   - Treat all products as own-stock (`current_stock`) at Cashier, ignoring any previously saved `components` without deleting them.
3. **Full Inventory Mode (`enable_inventory = 1`)**:
   - Show all Inventory menus (`Manajemen Stok` including new `Masak / Produksi`, `Belanja → Purchase Receipt`, `Laporan → Prediksi Stok`) and the full `Katalog → Produk & HPP` interface.
   - Support **unified single-source components** on `POS 2 Product` with `component_mode` (`Auto` | `Batch`):
     - `Auto`: virtual stock from ingredients (`Ikut bahan (X)`), auto-deduct ingredients on Cashier checkout and restore on Void/Return; direct `Stock Entry` blocked.
     - `Batch`: ingredients are deducted during `Manajemen Stok → Masak / Produksi` to add finished product stock (`+qty`) and update moving-average HPP; Cashier checkout deducts finished product stock (`current_stock`) only (zero double-deduction); direct `Stock Entry` (e.g. spoilage/opname) allowed.
   - Implement `Manajemen Stok → Masak / Produksi` by extending `POS 2 Stock Entry` (`entry_type = "Production"`), avoiding redundant Recipe/Production DocTypes.

### Non-Goals
- No separate `POS 2 Recipe` DocType or standalone `Produksi` sidebar group.
- No multi-level nested recipes (components remain strictly flat 1-level).
- No changes to ERPNext core or JURI GROUP HQ inventory/accounting.
- No automatic conversion of existing stock balances when toggling `enable_inventory` ON/OFF.

## 3. Data Model Changes

### 3.1 `POS 2 Outlet`
- Add field `enable_inventory`:
  - `fieldtype`: `Check`, `default`: `"0"`, `label`: `"Enable Inventory"`
  - Placed in `policy_section` (`Kebijakan Operasional`), directly beside `allow_negative_stock`.
- Editable only by Global Admin (`GLOBAL_ONLY_OUTLET_FIELDS` / Admin outlet save in `ropi_pos_2/api/admin.py`).
- Included in:
  - `ropi_pos_2/api/auth.py` (`OUTLET_CONTEXT_FIELDS`) so `active_outlet.enable_inventory` and `outlets[].enable_inventory` are returned in `get_context`.
  - `ropi_pos_2/api/admin.py` (`OUTLET_FIELDS`, `OUTLET_FLAG_FIELDS`, `save_outlet`, `list_outlets`).
  - Newly provisioned outlets (manual or HQ FRC onboarding) inherit default `enable_inventory = 0`.

### 3.2 `POS 2 Product`
- Add field `component_mode`:
  - `fieldtype`: `Select`, `options`: `"Auto\nBatch"`, `default`: `"Auto"`, `label`: `"Component Mode"`
  - Placed directly before `components`.
  - Normalized in `POS2Product.validate()`: defaults to `"Auto"`, must be `"Auto"` or `"Batch"`.
  - Meaningful only when `len(components) > 0`. When `components` is empty, `component_mode` stays `"Auto"` (ignored).

### 3.3 `POS 2 Stock Entry`
- Extend `entry_type` options to `"Stock In\nStock Out\nAdjustment\nProduction"`.
- Update `VALID_STOCK_ENTRY_TYPES` in `pos_2_stock_entry.py` to `("Stock In", "Stock Out", "Adjustment", "Production")`.
- Add two optional metadata fields on `POS 2 Stock Entry`:
  - `output_product`: `Link` (`POS 2 Product`, label `"Output Product"`), validated via `validate_same_outlet` when set.
  - `output_qty`: `Float` (label `"Output Qty"`), validated non-negative when set.
- `POS 2 Stock Entry Item` remains unchanged:
  - Ingredient consumption rows store negative `qty_change` (`-needed_qty`), `unit_cost = ingredient.hpp`, `total_cost = round_idr(needed_qty * ingredient.hpp)`.
  - Finished product output row stores positive `qty_change` (`+output_qty`), `unit_cost = round_idr(total_material_cost / output_qty)`, `total_cost = total_material_cost`.

### 3.4 `POS 2 HPP History`
- Extend `source` options in `pos_2_hpp_history.json` and `VALID_HPP_SOURCES` in `pos_2_hpp_history.py` to `("Purchase Receipt", "Stock In", "Production", "Manual")`.

## 4. Backend Architecture & Business Rules

### 4.1 Outlet Mode Helper
Add a small shared helper (e.g. `is_inventory_enabled(outlet: str) -> bool` and `require_inventory_enabled(outlet: str)` in `ropi_pos_2/api/inventory.py` or `ropi_pos_2/auth.py`):
- Reads `cint(frappe.db.get_value("POS 2 Outlet", outlet, "enable_inventory")) == 1`.
- `require_inventory_enabled(outlet)` throws `frappe.ValidationError("Fitur Inventory tidak aktif pada outlet ini.")` when disabled.

### 4.2 Mode-Gated Endpoints
When `enable_inventory == 0`:
- `purchasing.create_purchase_receipt`: rejected via `require_inventory_enabled(clean_outlet)`.
- `inventory.create_stock_entry`: rejected via `require_inventory_enabled(clean_outlet)`.
- `inventory.create_production_entry`: rejected via `require_inventory_enabled(clean_outlet)`.
- Read endpoints (`list_purchase_receipts`, `get_stock_balance`, `get_stock_ledger`, etc.) remain safe read-only queries (never crash if called by tests or admin tools), while UI routes are hidden and guarded.

### 4.3 Manual Stock Input on `catalog.save_product`
- Accept optional `manual_stock` numeric field in `save_product(outlet, data)` payload:
  - Allowed when `manual_stock` is explicitly provided and `track_stock == 1`, ONLY for own-stock products (i.e. when `enable_inventory == 0`, OR when `enable_inventory == 1` and the product does NOT use `Auto` components).
  - If `enable_inventory == 1` and the product has `Auto` components, reject non-empty `manual_stock` with a clear `ValidationError`.
  - Validate `manual_stock >= 0` (when `allow_negative_stock == 0`, or reject negative always for manual stock entry so Simple Mode stays clean and unambiguous: `manual_stock >= 0`).
  - Compare `target_qty` against `doc.current_stock` (after `doc.save()`):
    - If `delta = target_qty - current_stock != 0`:
      - Inside a `savepoint`, generate `entry_no = next_document_number("POS 2 Stock Entry", "entry_no", clean_outlet, "SE", today)`.
      - Create & insert a `POS 2 Stock Entry` (`entry_type = "Adjustment"`, `reason = "Penyesuaian stok manual"`, `notes = "Input stok manual dari Katalog Produk"`) with one item row (`product = doc.name`, `qty_change = delta`, `qty_before = current_stock`, `qty_after = target_qty`, `unit_cost = doc.hpp`).
      - Call `apply_stock_movements(...)` with `voucher_type = "POS 2 Stock Entry"`, `voucher_no = entry_doc.name`, `allow_negative = False` (target is already `>= 0`).
      - Reload `doc.current_stock` into the serialized response.
  - Because this reuses `POS 2 Stock Entry` + `apply_stock_movements`, `current_stock` and `POS 2 Stock Ledger` stay 100% consistent if Admin later activates Inventory mode on the outlet.

### 4.4 Component Behavior Across Modes (`catalog.py`, `cashier.py`, `inventory.py`)
Define clear semantics for **Auto-component products** vs **Batch-component products**:
- Helper predicate: a product acts as an **Auto-deduct component product** if and only if:
  1. `outlet.enable_inventory == 1`, AND
  2. `len(product.components) > 0`, AND
  3. `(product.component_mode or "Auto") == "Auto"`.
- Consequence in every consumer:
  - **`api/cashier.py` (`get_catalog` & `create_order`)**:
    - Only **Auto-deduct** products compute virtual catalog stock from ingredients (`compute_component_availability`), deduct ingredient stock on checkout, compute live HPP from ingredients, and record `recipe_deductions_json`.
    - Both **Simple Mode (`enable_inventory = 0`)** products AND **Batch-mode (`component_mode = "Batch"`)** products use their own `current_stock` and own `hpp` at Cashier checkout and Void/Return!
    - Inside **Packages (`POS 2 Package`)**: same rule — package items expand into ingredient deductions only for Auto-deduct products when `enable_inventory == 1`.
  - **`api/inventory.py` (`get_stock_balance` & `create_stock_entry`)**:
    - `has_components` and `available_from_components` in `get_stock_balance` reflect `Auto` component products (and also expose `component_mode` so UI can distinguish `Auto` vs `Batch`).
    - Direct `create_stock_entry` blocks ONLY `Auto` component products (`component_mode == "Auto"` and has components). `Batch` products allow manual `Stock In` / `Stock Out` / `Adjustment` (e.g. recording burned/damaged bread or opname).
  - **`api/catalog.py` (`list_products`, `save_product`)**:
    - Serialize `component_mode` on all product responses (`"Auto"` or `"Batch"`).
    - `save_product` validates `component_mode in ("Auto", "Batch")`, preserves anti-chaining (any product with components — `Auto` or `Batch` — cannot be an ingredient of another product, and any product used as an ingredient cannot add components).
    - In `list_products`, accept optional `show_in_pos` filter or let Simple Mode frontend filter to `show_in_pos == 1` (plus `list_products` already returns `current_stock`, `hpp`, `show_in_pos`, `components`, `component_mode`).

### 4.5 Batch Production APIs (`ropi_pos_2/api/inventory.py`)
Add two whitelisted endpoints in `ropi_pos_2/api/inventory.py`:

1. **`list_production_entries(outlet, date_from=None, date_to=None, product=None, limit=100)`** (`GET`/`POST`, `ROLE_MANAGER`):
   - Returns `{"items": [...]}` from `POS 2 Stock Entry` where `outlet = clean_outlet` and `entry_type = "Production"` (ordered by `posting_datetime desc, creation desc`).
   - Each serialized entry includes: `name`, `entry_no`, `posting_datetime`, `output_product`, `output_product_name`, `output_unit_name`, `output_qty`, `unit_cost` (derived `total_amount / output_qty`), `total_amount`, `notes`, `created_by`, `created_by_name`, and `ingredients` (the negative `qty_change` item rows with `product`, `product_name`, `unit_name`, `qty_used`, `unit_cost`, `total_cost`).

2. **`create_production_entry(outlet, data)`** (`POST`, `ROLE_MANAGER`):
   - Calls `require_inventory_enabled(clean_outlet)`.
   - Parses `product` (required), `qty` (Decimal `> 0`, max 3 decimals), `posting_datetime` (optional, must be `<= today` using outlet/server local date, matching PO/Receipt date guard), `notes` (optional).
   - Validates `product` exists in `clean_outlet`, is active, has `track_stock == 1`, has `len(components) > 0`, and has `component_mode == "Batch"`.
   - Loads outlet `allow_negative_stock`.
   - Inside a `savepoint`:
     1. Generate `entry_no = next_document_number("POS 2 Stock Entry", "entry_no", clean_outlet, "PRD", posting_date)`.
     2. Lock all involved products (all ingredient IDs + `output_product`) in sorted order via `SELECT ... FOR UPDATE` (respecting global lock order).
     3. Validate every ingredient is active and tracked, and compute `needed_qty = component.qty * output_qty` (validated precision/bounds).
     4. If `not allow_negative_stock`, verify `ingredient.current_stock >= needed_qty` for every ingredient; if insufficient, throw a clear Indonesian `ValidationError` naming the shortage ingredient, available qty, and required qty.
     5. Build ingredient outbound movements (`qty_change = -needed_qty`, `unit_cost = ingredient.hpp`) and calculate `total_material_cost = sum(round_idr(needed_qty * ingredient.hpp))`.
     6. Calculate `output_unit_cost = round_idr(total_material_cost / output_qty)`.
     7. Insert `POS 2 Stock Entry` (`entry_type = "Production"`, `entry_no = entry_no`, `output_product = product`, `output_qty = output_qty`, `total_amount = total_material_cost`, `reason = "Masak / Produksi"`, `notes = notes`, `items = ingredient_rows + [output_row]`).
     8. Call `apply_stock_movements` for ingredient outbound rows (`update_hpp = False`, `allow_negative = allow_negative_stock`), then call `apply_stock_movements` for the output product inbound row (`qty_change = +output_qty`, `unit_cost = output_unit_cost`, `update_hpp = True`, `hpp_source = "Production"`, `allow_negative = True`).
     9. Return the serialized production entry (same shape as `list_production_entries` items).

Note on `list_stock_entries`: keep showing all entry types (including `Production` with badge `"Masak / Produksi"`) so `Stock Entry` & `Stock Ledger` remain a complete audit log of every stock movement.

## 5. Frontend Architecture & UX

### 5.1 Auth Store & Navigation (`stores/auth.js`, `router/index.js`, `AppShell.vue`)
- Add computed getter `isInventoryEnabled = computed(() => Boolean(Number(auth.activeOutlet?.enable_inventory)))` on `useAuthStore`.
- In `POS/src/router/index.js`:
  - Add route `/inventory/production` (`name: "InventoryProduction"`, `component: InventoryProductionPage`, `roles: MANAGER_ADMIN`, `title: "Masak / Produksi"`, `group: "MANAJEMEN"`, `parent: "Manajemen Stok"`, `requiresInventory: true`) directly under `Saldo Stok`.
  - Add `requiresInventory: true` on:
    - `InventoryStock` (`/inventory/stock`)
    - `InventoryProduction` (`/inventory/production`)
    - `InventoryLedger` (`/inventory/ledger`)
    - `InventoryEntries` (`/inventory/entries`)
    - `PurchasingReceipts` (`/purchasing/receipts`)
    - `ReportsStock` (`/reports/stock`)
  - In router `beforeEach`: if `to.meta?.requiresInventory && !auth.isInventoryEnabled`, redirect to `/` (`Cashier`).
- In `POS/src/components/layout/AppShell.vue`:
  - Filter visible routes by `(!r.meta?.requiresInventory || auth.isInventoryEnabled)`.
  - Because all children of `Manajemen Stok` have `requiresInventory: true`, the entire `Manajemen Stok` parent collapses/disappears automatically when `enable_inventory == 0`.
  - On outlet switch (`switchOutlet`), if the current route has `route.meta?.requiresInventory && !auth.isInventoryEnabled`, navigate immediately to `/`.
  - Add icon mapping for `InventoryProduction` using `bakery_dining` (already verified present in `POS/src/assets/fonts/material-symbols-rounded-subset.ttf`).

### 5.2 Admin Outlet Toggle (`OutletsPage.vue`)
- In `POS/src/pages/OutletsPage.vue`, inside `Kebijakan Operasional` section of the Outlet form sheet:
  - Add toggle checkbox **`Aktifkan Inventory`** (`enable_inventory`) with helper text:
    - Nonaktif: *"Mode Kasir Simpel: hanya Purchase Order dan input stok manual langsung di Katalog Produk."*
    - Aktif: *"Mode Inventory Lengkap: aktifkan Penerimaan Barang, Manajemen Stok, Bahan Baku, dan Masak / Produksi."*
  - After saving the active outlet in `OutletsPage.vue`, refresh `auth.loadContext()` so sidebar menus update immediately without requiring a manual page reload!
  - In the Outlets list table, optionally show a concise mode badge (`Kasir Simpel` vs `Inventory`) or keep existing columns clean (keep table compact — add a subtle pill beside outlet info only if helpful).

### 5.3 Adaptive `CatalogProductsPage.vue`
- Read `isInventoryEnabled = computed(() => auth.isInventoryEnabled)`.
- **When `isInventoryEnabled == false` (Simple Mode)**:
  - Hide role tabs (`Semua` / `Menu Kasir` / `Bahan Baku & Kemasan`); filter displayed list strictly to `show_in_pos == 1` (`Menu Jual`).
  - Table columns: `Produk`, `Kategori`, `Stok` (e.g. `24 Pcs` or `—` if untracked), `HPP`, `Status` — row click opens the form sheet.
  - Form sheet shows only:
    - `Nama Produk`, `Kategori`, `Satuan`, `SKU` (optional), `Barcode` (optional), `HPP (Rp)`, `Lacak Stok` toggle, **`Stok Saat Ini`** numeric input (shown when `track_stock` is checked; sends `manual_stock` when creating or when edited), `Foto`, `Deskripsi`, `Aktif`.
    - Forces `show_in_pos = 1` on new products and omits role selector, purchase UOM conversion, HQ catalog picker, and component builder.
- **When `isInventoryEnabled == true` (Full Inventory Mode)**:
  - Keeps existing 3 tabs (`Semua` | `Menu Kasir` | `Bahan Baku & Kemasan`) and adaptive role cards.
  - For **Menu Jual** (`itemRole === "menu"`), **Cara Potong Stok** offers 3 clear cards/options:
    1. `Stok Produk Ini Sendiri` (no components)
    2. `Potong Bahan Otomatis saat Kasir` (`component_mode = "Auto"`, shows component picker)
    3. `Masak / Produksi Dulu (Batch)` (`component_mode = "Batch"`, shows component picker + hint that stock is produced via `Manajemen Stok → Masak / Produksi`)
  - For `Bahan Baku / Kemasan`, keeps retail stock unit + purchase UOM conversion card.

### 5.4 `PoDetailDialog.vue`
- Hide the `"Terima Barang"` action button when `!auth.isInventoryEnabled`.

### 5.5 New Page: `InventoryProductionPage.vue`
- Follows the exact ROPI POS master page + `FormPageSheet.vue` + row-click detail sheet pattern (no inline `Aksi` column):
  - **List view**: date range filter + product filter + `+ Catat Masak / Produksi` primary button.
  - Table columns: `No. Produksi`, `Tanggal`, `Menu Hasil`, `Qty Hasil`, `Total Biaya Bahan`, `HPP / Satuan`, `Dibuat Oleh`.
  - Clicking a row opens a read-only detail sheet showing the produced menu, qty, unit HPP, notes, and the table of deducted ingredients.
  - Clicking `+ Catat Masak / Produksi` opens a `FormPageSheet.vue` form:
    - `SearchableSelect` for **Menu** (filtered strictly to active `Batch` products with components; shows helpful empty state linking to `Katalog → Produk & HPP` if none configured yet).
    - Numeric input for **Jumlah Hasil Masak** (in the menu's unit, e.g. `24 Pcs`), **Tanggal/Waktu** (guarded `<= today`), and **Catatan**.
    - Live **Pratinjau Pemakaian Bahan Baku** table:
      - Columns: `Bahan Baku`, `Kebutuhan`, `Stok Tersedia`, `Sisa Setelah Masak`, `Estimasi Biaya`.
      - Highlights shortage rows in red and disables/warns submit when `!allow_negative_stock` and any ingredient is short.
      - Displays live summary footer: `Total Biaya Bahan` & `Estimasi HPP Hasil Masak / <unit>`.

### 5.6 `InventoryStockPage.vue`
- For `Auto` component products (`has_components && component_mode === "Auto"`): continues showing `Ikut bahan (X)`.
- For `Batch` component products (`component_mode === "Batch"`): shows real finished `current_stock` (e.g. `24 Pcs`) with a subtle `Batch` badge so managers know it is replenished via `Masak / Produksi`.

## 6. Error Handling & Edge Cases

1. **Toggling Inventory ON → OFF on an outlet with existing Auto-component products**:
   - Saved `components` and `component_mode` stay intact in the database (non-destructive).
   - Cashier and `Katalog → Produk` treat the product as own-stock (`current_stock`), so the outlet can immediately enter manual stock and sell without errors.
   - Re-enabling Inventory restores component behavior automatically.
2. **Toggling Inventory OFF → ON on an outlet that entered manual stock**:
   - Because manual stock edits write real `POS 2 Stock Entry (Adjustment)` records and `POS 2 Stock Ledger` rows, switching to Full Inventory shows accurate opening stock and complete ledger history.
3. **HQ Purchase Order while `enable_inventory = 0`**:
   - Creating/submitting/revising/cancelling HQ POs still works end-to-end and syncs to ERPNext Sales Orders.
   - Auto-created HQ shadow items (`show_in_pos = 0`) stay hidden in Simple Mode `Katalog → Produk`.
4. **Concurrent production runs / stock shortage**:
   - `create_production_entry` locks all ingredient rows and output product row in sorted ID order inside a DB savepoint before checking stock or writing movements, preventing race conditions and partial deductions.
5. **Direct URL / API bypass when `enable_inventory = 0`**:
   - Frontend router redirects inventory-only paths to `/`.
   - Backend write endpoints (`create_purchase_receipt`, `create_stock_entry`, `create_production_entry`) raise `ValidationError` with Indonesian error message.
6. **Zero-cost ingredients in Batch production**:
   - Allowed (`output_unit_cost = 0` when all ingredients have `hpp = 0`), does not divide by zero because `output_qty > 0` is strictly enforced.

## 7. Testing & Verification Plan

### Existing Test Fixtures & Migration Impact
- Because `POS 2 Outlet.enable_inventory` defaults to `0`, existing backend tests (`test_purchasing.py`, `test_inventory.py`, `test_cashier.py`, `test_orders.py`, etc.) and frontend tests (`appShell.test.js`, `router.test.js`, `catalogMasterPages.test.js`, `purchasingPages.test.js`, etc.) that exercise Inventory-enabled flows (Receipts, Stock Entry, Auto-Components, Inventory navigation) must explicitly set `enable_inventory = 1` on their test outlets, while dedicated new tests verify default `enable_inventory = 0` behavior.
- On live site `erp.localhost`, `bench migrate` sets `enable_inventory = 0` on existing outlets by default; Admin can enable it per outlet from `Admin → Outlet, HQ & Training`.

### Backend (`bench run-tests`)
- New/extended tests covering:
  1. `POS 2 Outlet.enable_inventory` defaults to `0`, exposed in `auth.get_context` & `admin.save_outlet` (Admin-only).
  2. `enable_inventory = 0` blocks `create_purchase_receipt`, `create_stock_entry`, and `create_production_entry`.
  3. `save_product` with `manual_stock` updates `current_stock`, creates `POS 2 Stock Entry (Adjustment)` + `POS 2 Stock Ledger`, rejects negative values, and rejects `manual_stock` on `Auto` component products when `enable_inventory = 1`.
  4. `enable_inventory = 0` Cashier checkout ignores saved `components` and deducts/restores own `current_stock`.
  5. `enable_inventory = 1` + `component_mode = "Batch"`:
     - `create_production_entry` validates shortage when `allow_negative_stock = 0`, succeeds when sufficient (or `allow_negative_stock = 1`), deducts ingredients, increases output stock, updates output HPP & writes `POS 2 HPP History (source = "Production")`, and writes balanced `POS 2 Stock Ledger` entries.
     - Cashier checkout of a `Batch` product deducts ONLY finished product stock (never double-deducts ingredients) and restores finished product stock on Void/Return.
     - Direct `create_stock_entry` is allowed on `Batch` products and still blocked on `Auto` products.

### Frontend (`vitest` + `vite build`)
- `appShell.test.js`: hides `Manajemen Stok`, `Purchase Receipt`, `Prediksi Stok` when `enable_inventory = 0`; shows all + `Masak / Produksi` when `enable_inventory = 1`; redirects on route guard / outlet switch.
- `catalogMasterPages.test.js`: Simple Mode shows only sellable menus + `Stok` column + `Stok Saat Ini` input (sends `manual_stock`); Full Inventory Mode shows 3 tabs + `Auto` / `Batch` / own-stock selector.
- `inventoryProductionPage.test.js`: renders production list, opens form sheet, filters to `Batch` menus, computes live ingredient preview & shortage warning, submits `create_production_entry`.
- `outletsPage` & `PoDetailDialog` tests: `Aktifkan Inventory` checkbox persists and refreshes auth context; `"Terima Barang"` button hides when `enable_inventory = 0`.
