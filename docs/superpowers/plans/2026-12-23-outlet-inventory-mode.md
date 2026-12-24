# Outlet Inventory Mode & Unified Batch Production Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a per-outlet Admin switch (`enable_inventory`, default `0`) that switches each outlet between Simple POS mode (manual product stock, PO-only purchasing, no inventory menus) and Full Inventory mode (Purchase Receipts, Stock Ledger/Entry, and unified `Auto` cashier-deduction + `Batch` production cooking).

**Architecture:** `POS 2 Outlet.enable_inventory` controls both backend write guards and frontend sidebar/route/UI visibility via `auth.isInventoryEnabled`. Products keep a single `components` child table with a new `component_mode` (`Auto` | `Batch`), while batch cooking reuses `POS 2 Stock Entry` (`entry_type = "Production"`, `output_product`, `output_qty`) and `inventory_engine.apply_stock_movements` so stock balances, ledger entries, and moving-average HPP stay consistent across mode switches.

**Tech Stack:** Frappe v16 (Python 3.14, MariaDB, DocType JSON/Py, `frappe.qb`), Vue 3 + Pinia + Vue Router + Vitest + Vite (`npm.cmd` in `POS/`).

**Spec:** `docs/superpowers/specs/2026-12-23-outlet-inventory-mode-design.md`

## Global Constraints

- `POS 2 Outlet.enable_inventory` defaults to `0` (Simple Mode) for all new outlets and migrated existing outlets; editable only by Global Admin (`POS 2 Admin` / `System Manager`).
- Never modify ERPNext core or JURI GROUP inventory/accounting; HQ PO sync stays functional when `enable_inventory = 0`.
- All UI copy is Indonesian via `POS/src/utils/i18n.js`; persistent artifacts/code comments are English.
- Use verified Material icon `bakery_dining` from `POS/src/assets/fonts/material-symbols-rounded-subset.ttf` for `Masak / Produksi`.
- Run Frappe tests sequentially (`docker exec frappe16-backend-1 bench --site erp.localhost run-tests ...`) and Vitest via `npm.cmd run test -- --maxWorkers=4` in `D:\ropi-pos-2\POS`.
- After Python changes on the live Docker stack, restart `frappe16-backend-1`, `frappe16-queue-short-1`, and `frappe16-queue-long-1` (`gunicorn --preload` has no `--reload`).
- Do NOT run `git commit` or `git push` without explicit user authorization.

## Review Focus

1. **Toggling Inventory ON → OFF with existing `Auto` component products:** Cashier checkout and `save_product(..., manual_stock=...)` must ignore saved `components` without deleting them, deduct/restore own `current_stock`, and restore `Auto` behavior when toggled back ON.
2. **Preventing double-deduction on `Batch` products:** Producing 24 units via `create_production_entry` deducts raw materials and adds `+24` to finished stock; subsequent Cashier checkout must deduct ONLY finished `current_stock` (not raw materials again) and restore ONLY finished stock on Void/Return.
3. **Editing `manual_stock` when unchanged or negative:** Saving a product in Simple Mode without changing `Stok Saat Ini` must NOT create a zero-delta `POS 2 Stock Entry`; negative `manual_stock` must be rejected with `ValidationError`.
4. **Outlet switcher redirect when leaving an Inventory-only route:** If Global Admin is viewing `/inventory/production` or `/purchasing/receipts` on an Inventory-enabled outlet and switches to a Simple Mode outlet, the app must immediately redirect to `/` without firing broken inventory requests.
5. **Production date guard & zero-cost ingredients:** `create_production_entry` must reject future `posting_datetime` (`> today`), reject `qty <= 0`, reject `Auto` products, and safely compute `output_unit_cost = 0` when all ingredients have `hpp = 0`.

## File Structure

- **DocTypes (Modify):**
  - `ropi_pos_2/ropi_pos_2/doctype/pos_2_outlet/pos_2_outlet.json` — add `enable_inventory` Check (default `0`).
  - `ropi_pos_2/ropi_pos_2/doctype/pos_2_product/pos_2_product.json` & `pos_2_product.py` — add `component_mode` Select (`Auto\nBatch`, default `Auto`).
  - `ropi_pos_2/ropi_pos_2/doctype/pos_2_stock_entry/pos_2_stock_entry.json` & `pos_2_stock_entry.py` — extend `entry_type` with `Production`, add `output_product` & `output_qty`.
  - `ropi_pos_2/ropi_pos_2/doctype/pos_2_hpp_history/pos_2_hpp_history.json` & `pos_2_hpp_history.py` — extend `source` with `Production`.
- **Backend APIs (Modify):**
  - `ropi_pos_2/api/auth.py` — expose `enable_inventory` in `OUTLET_OPERATIONAL_FIELDS`.
  - `ropi_pos_2/api/admin.py` — expose & save `enable_inventory` (Global Admin only).
  - `ropi_pos_2/api/inventory.py` — add `is_inventory_enabled`, `require_inventory_enabled`, `list_production_entries`, `create_production_entry`; guard `create_stock_entry`; expose `component_mode` in `get_stock_balance` and allow manual stock entries on `Batch` products while keeping `Auto` blocked.
  - `ropi_pos_2/api/purchasing.py` — guard `create_purchase_receipt` with `require_inventory_enabled`.
  - `ropi_pos_2/api/catalog.py` — serialize/validate `component_mode`, add `manual_stock` adjustment helper in `save_product`, expose `load_auto_product_components` (or filter parameter on `load_product_components`).
  - `ropi_pos_2/api/cashier.py` — apply component virtual stock & ingredient deduction ONLY when `enable_inventory == 1` and `component_mode == "Auto"`.
- **Backend Tests (Create / Modify):**
  - Create: `ropi_pos_2/tests/test_inventory_mode.py`
  - Modify existing fixtures where needed: `ropi_pos_2/tests/test_inventory.py`, `test_purchasing.py`, `test_cashier.py`, `test_orders.py`, `test_hq_bridge.py` (set `enable_inventory = 1` on outlets exercising inventory-enabled flows).
- **Frontend Core & Pages (Create / Modify):**
  - Modify: `POS/src/stores/auth.js`, `POS/src/router/index.js`, `POS/src/components/layout/AppShell.vue`, `POS/src/pages/OutletsPage.vue`, `POS/src/pages/PurchasingOrdersPage.vue`, `POS/src/components/purchasing/PoDetailDialog.vue`, `POS/src/pages/CatalogProductsPage.vue`, `POS/src/pages/InventoryStockPage.vue`, `POS/src/pages/InventoryEntriesPage.vue`, `POS/src/utils/inventoryHelpers.js`, `POS/src/utils/i18n.js`.
  - Create: `POS/src/pages/InventoryProductionPage.vue`
- **Frontend Tests (Create / Modify):**
  - Create: `POS/src/__tests__/inventoryProductionPage.test.js`
  - Modify: `POS/src/__tests__/appShell.test.js`, `router.test.js`, `catalogMasterPages.test.js`, `purchasingPages.test.js`, `adminPages.test.js`.

---

### Task 1: Schema Updates & Outlet `enable_inventory` Exposure

**Files:**
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_outlet/pos_2_outlet.json`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_product/pos_2_product.json`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_product/pos_2_product.py`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_stock_entry/pos_2_stock_entry.json`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_stock_entry/pos_2_stock_entry.py`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_hpp_history/pos_2_hpp_history.json`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_hpp_history/pos_2_hpp_history.py`
- Modify: `ropi_pos_2/api/auth.py`
- Modify: `ropi_pos_2/api/admin.py`
- Test: `ropi_pos_2/tests/test_inventory_mode.py`

**Interfaces:**
- Consumes: Existing DocType schemas and `ropi_pos_2/api/admin.py` (`save_outlet`, `list_outlets`) and `ropi_pos_2/api/auth.py` (`get_context`).
- Produces:
  - `POS 2 Outlet.enable_inventory` (`Check`, default `0`), returned in `auth.get_context()["active_outlet"]["enable_inventory"]`, `auth.get_context()["outlets"][i]["enable_inventory"]`, and `admin.list_outlets()` / `admin.save_outlet()`.
  - `POS 2 Product.component_mode` (`Select`: `"Auto"` | `"Batch"`, default `"Auto"`).
  - `POS 2 Stock Entry.entry_type` accepts `"Production"` with optional `output_product` (`Link: POS 2 Product`) and `output_qty` (`Float`).
  - `POS 2 HPP History.source` accepts `"Production"`.

- [ ] **Step 1: Write failing backend schema & outlet flag tests in `ropi_pos_2/tests/test_inventory_mode.py`**

```python
class TestInventoryModeSchema(IntegrationTestCase):
    def test_outlet_enable_inventory_defaults_off_and_exposed_in_context(self):
        # Create outlet without enable_inventory -> defaults to 0
        # auth.get_context()["active_outlet"]["enable_inventory"] == 0
        # Global Admin calls admin.save_outlet(..., {"enable_inventory": 1}) -> persists 1
        # Manager/non-global cannot toggle enable_inventory (PermissionError)

    def test_product_component_mode_defaults_auto_and_validates_enum(self):
        # New POS 2 Product defaults component_mode == "Auto"
        # Setting "Batch" succeeds; setting "Invalid" raises frappe.ValidationError

    def test_stock_entry_and_hpp_history_accept_production(self):
        # POS 2 Stock Entry accepts entry_type="Production" with output_product & output_qty
        # Rejects cross-outlet output_product and negative output_qty
        # POS 2 HPP History accepts source="Production"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.tests.test_inventory_mode`
Expected: FAIL (missing `enable_inventory`, `component_mode`, `Production` enum values).

- [ ] **Step 3: Update DocType JSON & Python validators**
- `pos_2_outlet.json`: add `enable_inventory` (`Check`, default `"0"`, label `"Enable Inventory"`) in `policy_section` beside `allow_negative_stock`.
- `pos_2_product.json` & `pos_2_product.py`: add `component_mode` (`Select`, options `"Auto\nBatch"`, default `"Auto"`, label `"Component Mode"`) before `components`; in `POS2Product.validate()`, normalize blank to `"Auto"` and throw `frappe.ValidationError` if not in `("Auto", "Batch")`.
- `pos_2_stock_entry.json` & `pos_2_stock_entry.py`: append `Production` to `entry_type` options and `VALID_STOCK_ENTRY_TYPES`; add `output_product` (`Link`, options `"POS 2 Product"`) and `output_qty` (`Float`); validate `output_product` with `validate_same_outlet` when set and `validate_non_negative(self.output_qty, "Jumlah hasil produksi")` when set.
- `pos_2_hpp_history.json` & `pos_2_hpp_history.py`: add `"Production"` to `source` options and `VALID_HPP_SOURCES`.

- [ ] **Step 4: Wire `enable_inventory` into `ropi_pos_2/api/auth.py` and `ropi_pos_2/api/admin.py`**
- `api/auth.py`: add `"enable_inventory"` to `OUTLET_OPERATIONAL_FIELDS`.
- `api/admin.py`: add `"enable_inventory"` to `OUTLET_FIELDS`, `("enable_inventory", "Aktifkan Inventory")` to `OUTLET_FLAG_FIELDS`, and `"enable_inventory"` to `GLOBAL_ONLY_OUTLET_FIELDS` (note: `save_outlet` is already Admin-only; adding to `GLOBAL_ONLY_OUTLET_FIELDS` keeps global-admin parity).

- [ ] **Step 5: Run `bench migrate` on `erp.localhost` and re-run Task 1 tests**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost migrate`
Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.tests.test_inventory_mode`
Expected: PASS (3/3).

---

### Task 2: Backend Mode Guards, Manual Stock Input on `save_product`, and `Auto` vs `Batch` Component Semantics

**Files:**
- Modify: `ropi_pos_2/api/inventory.py`
- Modify: `ropi_pos_2/api/purchasing.py`
- Modify: `ropi_pos_2/api/catalog.py`
- Modify: `ropi_pos_2/api/cashier.py`
- Modify: `ropi_pos_2/tests/test_inventory_mode.py`
- Modify (fixtures only where `enable_inventory=1` is required): `ropi_pos_2/tests/test_inventory.py`, `test_purchasing.py`, `test_cashier.py`, `test_orders.py`, `test_hq_bridge.py`

**Interfaces:**
- Consumes: Task 1 fields `POS 2 Outlet.enable_inventory`, `POS 2 Product.component_mode`.
- Produces:
  - `ropi_pos_2/api/inventory.py`: `is_inventory_enabled(outlet: str) -> bool` and `require_inventory_enabled(outlet: str) -> None`.
  - `ropi_pos_2/api/catalog.py`:
    - `load_product_components(outlet: str, product_names, *, auto_only: bool = False) -> dict[str, list[dict]]` (when `auto_only=True`, returns components ONLY for products where `component_mode == "Auto"`).
    - `save_product(outlet: str, data: dict | str) -> dict` accepts optional `component_mode` (`"Auto"` | `"Batch"`) and optional `manual_stock` (non-negative float/int/Decimal; posts `POS 2 Stock Entry` `Adjustment` via `apply_stock_movements` when delta `!= 0`, no-op when delta `== 0`, rejected if negative or if `enable_inventory == 1` and product uses `Auto` components).
    - Serialized product dicts include `"component_mode"`.
  - `ropi_pos_2/api/inventory.py`: `get_stock_balance` rows include `"component_mode"`, set `has_components = 1` / `available_from_components` only for `Auto` component products; `create_stock_entry` calls `require_inventory_enabled` and blocks only `Auto` component products (allows `Batch` products).
  - `ropi_pos_2/api/purchasing.py`: `create_purchase_receipt` calls `require_inventory_enabled`.
  - `ropi_pos_2/api/cashier.py`: `get_catalog` & `create_order` load components via `load_product_components(..., auto_only=True)` ONLY when `is_inventory_enabled(outlet)` is True; when False or `Batch`, products use own `current_stock` and own `hpp`.

- [ ] **Step 1: Add failing TDD tests to `ropi_pos_2/tests/test_inventory_mode.py`**

```python
class TestInventoryModeBehavior(IntegrationTestCase):
    def test_simple_mode_blocks_purchase_receipt_and_stock_entry(self):
        # With enable_inventory=0:
        # purchasing.create_purchase_receipt raises frappe.ValidationError ("Fitur Inventory tidak aktif")
        # inventory.create_stock_entry raises frappe.ValidationError ("Fitur Inventory tidak aktif")

    def test_save_product_manual_stock_writes_adjustment_ledger_and_skips_noop(self):
        # In Simple Mode (enable_inventory=0):
        # save_product with manual_stock=15 -> current_stock == 15, 1 Stock Entry (Adjustment), 1 Stock Ledger (+15)
        # save_product again with manual_stock=15 (unchanged) -> still only 1 Stock Entry (no zero-delta entry)
        # save_product with manual_stock=10 -> current_stock == 10, 2nd Stock Entry (-5)
        # save_product with manual_stock=-1 -> raises frappe.ValidationError

    def test_simple_mode_ignores_saved_components_at_cashier_and_preserves_them(self):
        # Enable inventory=1, create ingredient (stock 10) + menu with Auto component (qty 1), set price list
        # Toggle enable_inventory=0, set manual_stock=5 on menu
        # Cashier get_catalog shows stock == 5; create_order(qty=2) deducts menu stock to 3 and leaves ingredient stock == 10
        # Void order restores menu stock to 5 and leaves ingredient stock == 10
        # Toggle enable_inventory=1 back -> saved components still exist and Cashier resumes Auto deduction

    def test_inventory_mode_batch_product_uses_own_stock_at_cashier_and_allows_stock_entry(self):
        # With enable_inventory=1:
        # Menu with components + component_mode="Batch"
        # inventory.create_stock_entry Stock In +5 on Batch menu succeeds (whereas Auto menu is still rejected)
        # Cashier checkout qty=2 deducts Batch menu stock 5->3 and does NOT deduct ingredient stock
        # Void restores Batch menu stock 3->5 (ingredient untouched)
        # save_product with manual_stock on Auto menu while enable_inventory=1 raises ValidationError
```

- [ ] **Step 2: Run test to verify it fails**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.tests.test_inventory_mode`
Expected: FAIL.

- [ ] **Step 3: Implement helpers and mode gating across `inventory.py`, `purchasing.py`, `catalog.py`, `cashier.py`**
- In `ropi_pos_2/api/inventory.py`:
  - Add `is_inventory_enabled(outlet: str) -> bool` and `require_inventory_enabled(outlet: str) -> None` (error message: `"Fitur Inventory tidak aktif pada outlet ini."`).
  - Call `require_inventory_enabled(clean_outlet)` at top of `create_stock_entry`.
  - Update `_resolve_and_validate_entry_products` and `_build_stock_balance_response` to pass `auto_only=True` to `load_product_components` and expose `component_mode` on each stock balance row.
- In `ropi_pos_2/api/purchasing.py`:
  - Call `require_inventory_enabled(clean_outlet)` at top of `create_purchase_receipt`.
- In `ropi_pos_2/api/catalog.py`:
  - Include `"component_mode"` in `PRODUCT_MANAGER_FIELDS` and `_apply_product_fields` (validating `"Auto"` / `"Batch"`).
  - Add `auto_only: bool = False` keyword param on `load_product_components`: when `auto_only=True`, skip products whose `component_mode == "Batch"`.
  - Add `_apply_manual_stock_adjustment(clean_outlet, doc, raw_manual_stock)` called at the end of `save_product` when `"manual_stock"` is present and not `None`/`""`: validates non-negative qty (max 3 decimals), rejects if `is_inventory_enabled(clean_outlet)` and product has `Auto` components, computes `delta = target - current`, and when `delta != 0` creates a `POS 2 Stock Entry` (`entry_type="Adjustment"`, `reason="Penyesuaian stok manual"`) and posts via `apply_stock_movements(..., allow_negative=False)` inside a savepoint, then refreshes `doc.current_stock`.
- In `ropi_pos_2/api/cashier.py`:
  - In `get_catalog` (`_attach_product_catalog_fields` / catalog loader) and `create_order`: check `is_inventory_enabled(outlet)`; if True, call `load_product_components(outlet, ..., auto_only=True)`, else `{}`.

- [ ] **Step 4: Update existing backend test fixtures that expect Inventory ON**
- Inspect failures when running existing test modules (`test_inventory`, `test_purchasing`, `test_cashier`, `test_orders`, `test_hq_bridge`) and explicitly set `enable_inventory=1` on test outlets created in those suites where they test Receipts, Stock Entries, or Auto-Components.

- [ ] **Step 5: Run backend test suites sequentially and verify all pass**

Run (sequentially, one command after another):
- `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.tests.test_inventory_mode`
- `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.tests.test_inventory`
- `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.tests.test_purchasing`
- `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.tests.test_cashier`
- `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.tests.test_orders`
Expected: PASS.

---

### Task 3: Backend Batch Production APIs (`list_production_entries`, `create_production_entry`)

**Files:**
- Modify: `ropi_pos_2/api/inventory.py`
- Modify: `ropi_pos_2/tests/test_inventory_mode.py`

**Interfaces:**
- Consumes: Task 1 (`POS 2 Stock Entry` `entry_type="Production"`, `output_product`, `output_qty`; `POS 2 HPP History` `source="Production"`), Task 2 (`require_inventory_enabled`, `load_product_components`), `inventory_engine.apply_stock_movements`, `numbering.next_document_number`.
- Produces:
  - `ropi_pos_2.api.inventory.list_production_entries(outlet, date_from=None, date_to=None, product=None, limit=100) -> dict` (`{"items": [...]}`).
  - `ropi_pos_2.api.inventory.create_production_entry(outlet, data) -> dict`: accepts `{"product", "qty", "posting_datetime"?, "notes"?}`, returns serialized production entry with `entry_no` (`PRD-...`), `output_product`, `output_product_name`, `output_unit_name`, `output_qty`, `unit_cost`, `total_amount`, `posting_datetime`, `notes`, `created_by`, `created_by_name`, `ingredients: [{product, product_name, unit_name, qty_used, unit_cost, total_cost}]`.

- [ ] **Step 1: Add failing Batch Production tests to `ropi_pos_2/tests/test_inventory_mode.py`**

```python
class TestBatchProductionAPI(IntegrationTestCase):
    def test_create_production_deducts_ingredients_adds_output_and_updates_hpp(self):
        # Enable inventory=1; Dough (stock=24, hpp=2667), Krim (stock=1340, hpp=39)
        # Menu "Roti Coklat" with component_mode="Batch": 1 Dough + 25 Krim
        # create_production_entry(outlet, {"product": menu, "qty": 10, "notes": "Batch pagi"})
        # Assert: entry_no starts with "<OUTLET>-PRD-", output_qty == 10
        # Assert: Dough stock == 14, Krim stock == 1090, Roti Coklat stock == 10
        # Assert: total_amount == round(10*2667 + 250*39) == 36420, unit_cost == 3642, menu.hpp == 3642
        # Assert: POS 2 HPP History has row with source="Production"
        # Assert: list_production_entries returns the entry with 2 ingredients
        # Assert: subsequent Cashier sale of 3 Roti Coklat leaves Roti=7, Dough=14, Krim=1090 (no double deduction!)

    def test_create_production_guards_shortage_mode_date_and_zero_cost(self):
        # 1. Blocked when enable_inventory=0
        # 2. Rejected on Auto-mode product or product without components
        # 3. Rejected when qty <= 0 or posting_datetime > today
        # 4. Rejected when ingredient stock is insufficient & allow_negative_stock=0 (no partial deduction!)
        # 5. Succeeds when allow_negative_stock=1 even if ingredient goes negative
        # 6. Succeeds with unit_cost == 0 when all ingredients have hpp == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.tests.test_inventory_mode`
Expected: FAIL (`AttributeError: module 'ropi_pos_2.api.inventory' has no attribute 'create_production_entry'`).

- [ ] **Step 3: Implement `list_production_entries` and `create_production_entry` in `ropi_pos_2/api/inventory.py`**
- Validate `require_inventory_enabled(clean_outlet)` and Manager/Admin access.
- Enforce `posting_datetime` date `<= today` (`getdate(dt) > getdate(nowdate())` raises `ValidationError`).
- Lock all ingredient products + `output_product` together in sorted product ID order via `_lock_tracked_products` inside a savepoint.
- Validate all ingredients are active and tracked; check stock sufficiency against `allow_negative_stock` before posting any movement.
- Insert `POS 2 Stock Entry` (`entry_type="Production"`, `entry_no=next_document_number(..., "PRD", posting_date)`, `output_product`, `output_qty`, `total_amount`, `reason="Masak / Produksi"`).
- Call `apply_stock_movements` for ingredient deductions (`update_hpp=False`, `allow_negative=allow_negative_stock`), then for output product addition (`update_hpp=True`, `hpp_source="Production"`, `allow_negative=True`).
- Implement `_serialize_production_entry` shared by both endpoints.

- [ ] **Step 4: Run Task 3 tests and verify PASS**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.tests.test_inventory_mode`
Expected: PASS.

---

### Task 4: Frontend Auth Store, Route Guard, Sidebar Gating, Admin Outlet Toggle & PO Simple Mode

**Files:**
- Modify: `POS/src/stores/auth.js`
- Modify: `POS/src/router/index.js`
- Modify: `POS/src/components/layout/AppShell.vue`
- Modify: `POS/src/pages/OutletsPage.vue`
- Modify: `POS/src/pages/PurchasingOrdersPage.vue`
- Modify: `POS/src/components/purchasing/PoDetailDialog.vue`
- Modify: `POS/src/utils/i18n.js`
- Modify: `POS/src/__tests__/appShell.test.js`
- Modify: `POS/src/__tests__/router.test.js`
- Modify: `POS/src/__tests__/purchasingPages.test.js`
- Modify: `POS/src/__tests__/adminPages.test.js`

**Interfaces:**
- Consumes: Task 1 backend `active_outlet.enable_inventory`, `admin.save_outlet` (`enable_inventory`).
- Produces:
  - `useAuthStore().isInventoryEnabled` (`ComputedRef<boolean>`).
  - Router route `/inventory/production` (`name: "InventoryProduction"`, `meta.requiresInventory: true`) and `meta.requiresInventory: true` on `InventoryStock`, `InventoryLedger`, `InventoryEntries`, `PurchasingReceipts`, `ReportsStock`.
  - Router guard & `AppShell.vue` outlet switch redirect from `requiresInventory` routes to `/` when `!auth.isInventoryEnabled`.
  - `OutletsPage.vue` checkbox `#outlet-enable-inventory` (`form.enable_inventory`) that saves `enable_inventory: 0 | 1` and refreshes `auth.loadContext()` when editing the active outlet.

- [ ] **Step 1: Add failing Vitest tests in `appShell.test.js`, `router.test.js`, and `purchasingPages.test.js`**
- `appShell.test.js`:
  - When `activeOutlet.enable_inventory = 0`, `Manajemen Stok`, `Purchase Receipt`, and `Prediksi Stok` are NOT rendered in sidebar while `Purchase Order`, `Tagihan & Pembayaran`, `Pengeluaran`, `Laporan Penjualan`, `Laba Rugi`, and `Katalog` ARE rendered.
  - When `activeOutlet.enable_inventory = 1`, `Manajemen Stok` renders `Saldo Stok`, `Masak / Produksi`, `Stock Ledger`, `Stock Entry`, plus `Purchase Receipt` and `Prediksi Stok`.
  - Switching active outlet from an `enable_inventory = 1` outlet while on `/purchasing/receipts` to an `enable_inventory = 0` outlet redirects to `/`.
- `router.test.js`:
  - Navigating to `/inventory/stock`, `/inventory/production`, `/purchasing/receipts`, `/reports/stock` while `enable_inventory = 0` redirects to `/`; succeeds when `enable_inventory = 1` for Manager/Admin (and remains blocked for Cashier).
- `purchasingPages.test.js`:
  - When `enable_inventory = 0`, `PurchasingOrdersPage` omits the `receipt_status` column and `PoDetailDialog` hides the `detailReceiptsHeading` section.
  - Update existing inventory/receipt test fixtures in `appShell.test.js`, `router.test.js`, `purchasingPages.test.js` to set `enable_inventory: 1` where testing Inventory-enabled views.

- [ ] **Step 2: Run Vitest on the 3 test files to verify failure**

Run: `npm.cmd run test -- --maxWorkers=4 src/__tests__/appShell.test.js src/__tests__/router.test.js src/__tests__/purchasingPages.test.js` (workdir `D:\ropi-pos-2\POS`)
Expected: FAIL.

- [ ] **Step 3: Implement store, router, sidebar, outlets toggle, PO simple mode & i18n keys**
- `POS/src/stores/auth.js`: export `isInventoryEnabled = computed(() => Boolean(Number(activeOutlet.value?.enable_inventory)))`.
- `POS/src/router/index.js`: import `InventoryProductionPage` (create minimal stub file first if needed until Task 6, or lazy-load), add `/inventory/production` right after `/inventory/stock`, mark all 6 inventory-only routes with `requiresInventory: true`, enforce redirect to `/` in `beforeEach` when `to.meta?.requiresInventory && !auth.isInventoryEnabled`.
- `POS/src/components/layout/AppShell.vue`: add `InventoryProduction: "bakery_dining"` to `ROUTE_ICONS`; filter nav routes by `(!r.meta?.requiresInventory || auth.isInventoryEnabled)`; after `auth.switchOutlet(...)` completes, if `route.meta?.requiresInventory && !auth.isInventoryEnabled`, call `router.replace("/")`.
- `POS/src/pages/OutletsPage.vue`: add `enable_inventory` boolean to form default/hydrate/payload, render `#outlet-enable-inventory` checkbox + Indonesian hint inside `Kebijakan Operasional`, and after successful `save_outlet` refresh `auth.loadContext()` so sidebar updates immediately.
- `POS/src/pages/PurchasingOrdersPage.vue` & `PoDetailDialog.vue`: hide `receipt_status` column and `detailReceiptsHeading` / `received_qty` / `receipt_status` badge when `!auth.isInventoryEnabled`.
- `POS/src/utils/i18n.js`: add Indonesian copy for `outlets.enableInventoryLabel`, `outlets.enableInventoryHint`, and production nav/UI keys.

- [ ] **Step 4: Run Vitest on the modified tests and verify PASS**

Run: `npm.cmd run test -- --maxWorkers=4 src/__tests__/appShell.test.js src/__tests__/router.test.js src/__tests__/purchasingPages.test.js` (workdir `D:\ropi-pos-2\POS`)
Expected: PASS.

---

### Task 5: Adaptive `CatalogProductsPage.vue` (Simple Manual Stock vs Full `Auto`/`Batch`) & `InventoryStockPage.vue`

**Files:**
- Modify: `POS/src/pages/CatalogProductsPage.vue`
- Modify: `POS/src/pages/InventoryStockPage.vue`
- Modify: `POS/src/pages/InventoryEntriesPage.vue`
- Modify: `POS/src/utils/inventoryHelpers.js`
- Modify: `POS/src/utils/i18n.js`
- Modify: `POS/src/__tests__/catalogMasterPages.test.js`
- Modify: `POS/src/__tests__/inventoryPages.test.js`

**Interfaces:**
- Consumes: Task 2 `save_product` (`manual_stock`, `component_mode`), `get_stock_balance` (`component_mode`), Task 4 `auth.isInventoryEnabled`.
- Produces:
  - `CatalogProductsPage.vue`:
    - Simple Mode (`!auth.isInventoryEnabled`): hides role tabs, filters list to `show_in_pos == 1`, adds `Stok` column, hides role cards/HQ picker/purchase UOM/components in form, adds `#product-manual-stock` (`Stok Saat Ini`) input sending `manual_stock` only when created or changed.
    - Full Inventory Mode (`auth.isInventoryEnabled`): preserves 3 tabs (`Semua`/`Menu Kasir`/`Bahan Baku & Kemasan`) and extends Menu Jual stock mode to 3 cards: `Stok Produk Ini Sendiri` (`own`), `Potong Bahan Otomatis saat Kasir` (`auto`, `component_mode: "Auto"`), and `Masak / Produksi Dulu (Batch)` (`batch`, `component_mode: "Batch"`).
  - `InventoryStockPage.vue`: shows `Ikut bahan (X)` for `Auto` components and real `current_stock` + `Batch` pill for `Batch` component products.
  - `inventoryHelpers.js` / `InventoryEntriesPage.vue`: renders `entry_type === "Production"` with badge `"Masak / Produksi"`.

- [ ] **Step 1: Add failing Vitest tests in `catalogMasterPages.test.js` and `inventoryPages.test.js`**
- `catalogMasterPages.test.js`:
  - Update existing full-inventory product tests to mount with `enable_inventory: 1`.
  - Add Simple Mode test (`enable_inventory: 0`): hides role tabs & `show_in_pos: 0` items, displays `Stok` column, opens form with `#product-manual-stock`, submits `manual_stock: 25` when edited, omits `manual_stock` when untouched, omits `components`/`purchase_uom`.
  - Add Full Inventory Mode `Batch` test (`enable_inventory: 1`): selecting `Masak / Produksi Dulu (Batch)` shows component builder and submits `component_mode: "Batch"` with components.
- `inventoryPages.test.js`:
  - Stock balance row with `component_mode: "Batch"` renders actual `current_stock` + Batch badge (not `Ikut bahan`).
  - `entryTypeMeta("Production")` returns label `"Masak / Produksi"`.

- [ ] **Step 2: Run Vitest to verify failure**

Run: `npm.cmd run test -- --maxWorkers=4 src/__tests__/catalogMasterPages.test.js src/__tests__/inventoryPages.test.js` (workdir `D:\ropi-pos-2\POS`)
Expected: FAIL.

- [ ] **Step 3: Implement adaptive `CatalogProductsPage.vue`, `InventoryStockPage.vue`, `inventoryHelpers.js`, `i18n.js`**
- In `CatalogProductsPage.vue`:
  - Gate tabs, HQ catalog button, purchase UOM section, and component section on `isInventoryEnabled`.
  - In Simple Mode, filter `visibleProducts` to `Number(p.show_in_pos) === 1`, display `current_stock` formatted with `unit_name` in the table, track `initialManualStock` on open, and include `manual_stock` in payload only when `track_stock` is enabled and value is provided & changed (or new product with value > 0).
  - In Full Inventory Mode, upgrade `stockMode` from 2 options (`own` | `components`) to 3 options (`own` | `auto` | `batch`), mapping `auto -> component_mode: "Auto"` and `batch -> component_mode: "Batch"`.
- In `InventoryStockPage.vue`: show `Ikut bahan (X)` when `Number(row.has_components) === 1 && row.component_mode !== "Batch"`; show a subtle `Batch` badge beside `current_stock` when `row.component_mode === "Batch"`.
- In `inventoryHelpers.js`: add `Production` metadata (`label: t("inventory.typeProduction")`, `tone: "info"`).

- [ ] **Step 4: Run Vitest and verify PASS**

Run: `npm.cmd run test -- --maxWorkers=4 src/__tests__/catalogMasterPages.test.js src/__tests__/inventoryPages.test.js` (workdir `D:\ropi-pos-2\POS`)
Expected: PASS.

---

### Task 6: New `InventoryProductionPage.vue` (`Masak / Produksi`) + Full Build, Live Verification & State Update

**Files:**
- Create: `POS/src/pages/InventoryProductionPage.vue`
- Modify: `POS/src/utils/i18n.js`
- Create: `POS/src/__tests__/inventoryProductionPage.test.js`
- Modify: `PROJECT_STATE.md`

**Interfaces:**
- Consumes: Task 3 backend `ropi_pos_2.api.inventory.list_production_entries` & `create_production_entry`, `ropi_pos_2.api.catalog.list_products`, `POS/src/components/ui/FormPageSheet.vue`, `POS/src/components/ui/SearchableSelect.vue`.
- Produces: Complete `/inventory/production` page for recording & reviewing Batch production runs.

- [ ] **Step 1: Write failing Vitest tests in `POS/src/__tests__/inventoryProductionPage.test.js`**
- Renders production history list from `list_production_entries` and opens read-only detail sheet on row click showing deducted ingredients.
- Opens create sheet on `+ Catat Masak / Produksi`, filters product selector strictly to active `Batch` products with `components.length > 0`.
- Selecting a `Batch` menu and entering `qty = 10` renders live ingredient consumption table (`needed`, `available`, `remaining`, `estimated cost`, `HPP / unit`).
- When an ingredient is short and `activeOutlet.allow_negative_stock == 0`, highlights shortage warning and disables submit; when sufficient, submits `create_production_entry` with `{ product, qty, posting_datetime, notes }` and reloads the list.

- [ ] **Step 2: Run Vitest to verify failure**

Run: `npm.cmd run test -- --maxWorkers=4 src/__tests__/inventoryProductionPage.test.js` (workdir `D:\ropi-pos-2\POS`)
Expected: FAIL.

- [ ] **Step 3: Implement `POS/src/pages/InventoryProductionPage.vue` and add any remaining `i18n.js` keys**
- Follow existing ROPI POS master page patterns (`PageHeader`, `NoticeBanner`, `DataTable` with row-click detail sheet, no inline `Aksi` column, `FormPageSheet.vue` for create + detail, `SearchableSelect.vue` for Batch menu picker, date guard `<= today`).
- Show helpful empty-state message inside the create sheet if no `Batch` menu is configured yet, with a link to `/catalog/products`.

- [ ] **Step 4: Run full frontend Vitest suite + Vite production build**

Run: `npm.cmd run test -- --maxWorkers=4` (workdir `D:\ropi-pos-2\POS`)
Expected: All test files & tests PASS.
Run: `npm.cmd run build` (workdir `D:\ropi-pos-2\POS`)
Expected: Build succeeds and outputs updated bundle in `ropi_pos_2/public/pos/`.

- [ ] **Step 5: Restart live Docker workers, clear cache, verify live HTTP & update `PROJECT_STATE.md`**

Run:
- `docker restart frappe16-backend-1 frappe16-queue-short-1 frappe16-queue-long-1`
- `docker exec frappe16-backend-1 bench --site erp.localhost clear-cache`
- Verify `http://localhost:8080/ropi-pos-2` returns HTTP `200` with new asset hash.
- Update `PROJECT_STATE.md` (keeping it under 80 lines) with completed work and current state.
