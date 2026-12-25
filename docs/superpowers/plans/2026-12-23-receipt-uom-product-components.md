# Receipt UOM Conversion & Product Stock Components Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove the Production & Recipes (`Produksi`) subsystem and replace it with automatic Purchase-to-Stock UOM conversion on Purchase Receipts plus optional per-product stock components in `Katalog → Produk` that auto-deduct raw materials on Cashier checkout and restore them on Void/Return.

**Architecture:** `hq_bridge.py` exposes ERPNext `base_stock_uom` and `conversion_factor` alongside the existing purchasing UOM (`stock_uom`) and `hq_rate`, while preserving `purchase_uom` on ERPNext Sales Order sync. `POS 2 Product` stores retail/stock `unit`, optional `purchase_uom` + `purchase_conversion_factor`, and optional child table `components` (`POS 2 Product Component`), so `purchasing.py` converts received qty/cost into stock UOM on receipt posting and `cashier.py`/`orders.py` deduct/restore component ingredients seamlessly using the existing `POS 2 Order Item.recipe_deductions_json` snapshot column.

**Tech Stack:** Frappe v16 / Python 3.14 (Docker `frappe16-backend-1`, site `erp.localhost`), Vue 3 + Pinia + Vue Router + Vitest + Vite (`D:\ropi-pos-2\POS`).

**Spec:** `docs/superpowers/specs/2026-12-23-receipt-uom-product-components-design.md`

## Global Constraints

- Zero modifications to ERPNext core DocTypes, workflows, inventory, or accounting (`required_apps = []`).
- Retain `POS 2 Order Item.recipe_deductions_json` as the snapshot column for Void/Return ingredient restoration.
- Keep `hq_bridge.py` normalized catalog keys `hq_item_code`, `item_name`, `item_group`, `stock_uom` (= purchasing/sales UOM), and `hq_rate` (= rate per purchasing UOM) backwards compatible; add `base_stock_uom` and `conversion_factor`.
- Keep PO `qty`, `unit_cost`, `received_qty`, `line_total`, and AP `grand_total` / `outstanding_amount` strictly in purchasing UOM; convert only when posting to `POS 2 Stock Ledger` & `POS 2 HPP History`.
- Flat 1-level product components only (no self-reference, no duplicate ingredients, no chaining).
- Do not commit to git unless explicitly authorized by the user.
- Run Frappe `bench run-tests` sequentially (never in parallel — `tabSingles` contention), run Vitest with `npm.cmd run test:run -- --maxWorkers=4`, and restart Docker workers (`frappe16-backend-1`, `frappe16-queue-short-1`, `frappe16-queue-long-1`) + `clear-cache` after Python edits.

## Review Focus

1. **ERPNext Item Price already matches `sales_uom`:** `_items_needing_uom_conversion` previously skipped fetching `UOM Conversion Detail` when an `Item Price` already matched `target_uom`; must still fetch `conversion_factor` whenever `target_uom != stock_uom` (pinned in Task 3).
2. **ERPNext Sales Order UOM after `POS 2 Product.unit` changes to `Pcs`/`g`:** `_resolve_po_items` in `hq_bridge.py` previously sent `product.unit` as `uom`; must send `product.purchase_uom or unit_name` so ERPNext SO still orders in `Pack`/`ctn`/`slop` (pinned in Task 3).
3. **Rounding invariant on converted Purchase Receipt HPP:** when `qty = 1 Pack`, `unit_cost = 35000`, `conversion_factor = 12`, `stock_unit_cost = line_total / stock_qty` must keep weighted-average HPP accurate without `ZeroDivisionError` or precision rejection (pinned in Task 4).
4. **Component-backed product with `track_stock = 0` or inside a Package (`POS 2 Package`):** `cashier.py` must still trigger ingredient deduction whenever `components` is non-empty, respect each ingredient's `track_stock` and outlet `allow_negative_stock`, and restore exact snapshot quantities on partial Return & Void even after `components` are later edited (pinned in Task 6).
5. **Chaining & archive protection on `POS 2 Product.components`:** cannot assign `components` to a product already referenced as an ingredient by another active product, cannot add an ingredient that itself has `components`, cannot archive/delete an active ingredient, and cannot submit manual `create_stock_entry` against a component-backed product (pinned in Tasks 5 & 6).

---

### Task 1: Remove Production & Recipes Subsystem

**Files:**
- Delete: `ropi_pos_2/api/production.py`
- Delete: `ropi_pos_2/ropi_pos_2/tests/test_production_api.py`
- Delete: `ropi_pos_2/ropi_pos_2/doctype/pos_2_recipe/` (directory)
- Delete: `ropi_pos_2/ropi_pos_2/doctype/pos_2_recipe_item/` (directory)
- Delete: `ropi_pos_2/ropi_pos_2/doctype/pos_2_production/` (directory)
- Delete: `ropi_pos_2/ropi_pos_2/doctype/pos_2_production_item/` (directory)
- Delete: `POS/src/pages/ProductionRecipesPage.vue`
- Delete: `POS/src/pages/ProductionRunsPage.vue`
- Delete: `POS/src/__tests__/productionPages.test.js`
- Delete: `docs/superpowers/specs/2026-12-23-production-recipes-design.md`
- Delete: `docs/superpowers/plans/2026-12-23-production-recipes.md`
- Modify: `ropi_pos_2/hooks.py`, `ropi_pos_2/security.py`, `ropi_pos_2/api/common.py`, `ropi_pos_2/api/admin.py`, `ropi_pos_2/api/catalog.py`, `ropi_pos_2/api/cashier.py`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_stock_ledger/pos_2_stock_ledger.json`, `ropi_pos_2/ropi_pos_2/doctype/pos_2_stock_ledger/pos_2_stock_ledger.py`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_hpp_history/pos_2_hpp_history.json`, `ropi_pos_2/ropi_pos_2/doctype/pos_2_hpp_history/pos_2_hpp_history.py`
- Modify: `POS/src/router/index.js`, `POS/src/components/layout/AppShell.vue`, `POS/src/pages/InventoryLedgerPage.vue`, `POS/src/utils/inventoryHelpers.js`, `POS/src/utils/i18n.js`
- Modify: `POS/src/__tests__/router.test.js`, `POS/src/__tests__/appShell.test.js`

**Interfaces:**
- Consumes: none.
- Produces: clean codebase with zero `POS 2 Recipe` / `POS 2 Production` references, `POS 2 Order Item.recipe_deductions_json` intact, and 26 concrete SPA routes.

- [ ] **Step 1: Delete Production & Recipes backend/frontend files and superseded docs**
  Remove the 4 DocType directories, `api/production.py`, `test_production_api.py`, `ProductionRecipesPage.vue`, `ProductionRunsPage.vue`, `productionPages.test.js`, and the two superseded `2026-12-23-production-recipes*` docs.

- [ ] **Step 2: Revert backend registry, DocType options, and temporary `cashier.py` import**
  - Remove `"POS 2 Recipe"` and `"POS 2 Production"` from `hooks.py`, `security.py`, `api/common.py`, `api/admin.py`, and `api/catalog.py` (`delete_product` reference checks).
  - Remove `POS 2 Production` from `pos_2_stock_ledger.json` & `VALID_STOCK_VOUCHER_TYPES` in `pos_2_stock_ledger.py`.
  - Remove `Production` from `pos_2_hpp_history.json` & `VALID_HPP_SOURCES` in `pos_2_hpp_history.py`.
  - Temporarily replace `from ropi_pos_2.api.production import load_active_auto_deduct_recipes` in `api/cashier.py` with a stub returning `{}` (to be wired to `load_product_components` in Task 6) so Task 1 stays green on its own.

- [ ] **Step 3: Revert frontend navigation, ledger voucher option, i18n, and tests**
  - Remove `/production/recipes` and `/production/runs` routes from `POS/src/router/index.js` and `Produksi` icon/tree from `AppShell.vue`.
  - Remove `POS 2 Production` option/icon/labels from `InventoryLedgerPage.vue`, `inventoryHelpers.js`, and `i18n.js` (`production.*`, `nav.production*`, `inventory.voucherProduction`, `inventory.hppSourceProduction`).
  - Update `POS/src/__tests__/router.test.js` (expect 26 routes) and remove the `Produksi` test from `POS/src/__tests__/appShell.test.js`.

- [ ] **Step 4: Drop removed DocTypes & tables from `erp.localhost` and verify**
  Delete `POS 2 Production`, `POS 2 Production Item`, `POS 2 Recipe`, `POS 2 Recipe Item` via `frappe.delete_doc("DocType", dt, ignore_missing=True, force=True)` + drop any leftover `tabPOS 2 Recipe*` / `tabPOS 2 Production*` tables on `erp.localhost`.
  Run: `grep` for `POS 2 Recipe|POS 2 Production|api\.production` across `ropi_pos_2/` and `POS/src/` → Expected: 0 matches.
  Run: `npm.cmd run test:run -- --maxWorkers=4` in `D:\ropi-pos-2\POS` → Expected: 22/22 files pass.

---

### Task 2: Schema Additions & Migration (`POS 2 Product`, `POS 2 Product Component`, `POS 2 Purchase Receipt Item`)

**Files:**
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_product_component/__init__.py`
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_product_component/pos_2_product_component.json`
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_product_component/pos_2_product_component.py`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_product/pos_2_product.json`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_product/pos_2_product.py`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_purchase_receipt_item/pos_2_purchase_receipt_item.json`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_purchase_receipt_item/pos_2_purchase_receipt_item.py`

**Interfaces:**
- Consumes: Task 1 clean DocType state.
- Produces:
  - DocType `POS 2 Product Component` (`istable: 1`, fields `ingredient: Link -> POS 2 Product`, `qty: Float`).
  - `POS 2 Product` fields: `purchase_uom` (`Data`), `purchase_conversion_factor` (`Float`, default `1`), `components` (`Table -> POS 2 Product Component`).
  - `POS 2 Purchase Receipt Item` fields: `purchase_uom` (`Data`, read-only), `conversion_factor` (`Float`, default `1`, read-only), `stock_qty` (`Float`, read-only).

- [ ] **Step 1: Create `POS 2 Product Component` child DocType**
  Create `__init__.py`, `pos_2_product_component.json` (`istable: 1`, `engine: InnoDB`, `module: Ropi POS 2`, fields `ingredient` & `qty`), and `pos_2_product_component.py` (`Document` subclass).

- [ ] **Step 2: Add `purchase_uom`, `purchase_conversion_factor`, and `components` to `POS 2 Product`**
  Update `pos_2_product.json` and add DocType-level validation in `pos_2_product.py`:
  - `purchase_conversion_factor` defaults to `1` and must be `> 0`; if `purchase_uom` is blank, normalize `purchase_conversion_factor = 1`.
  - For `components`: validate every `ingredient` belongs to the same `outlet`, `ingredient != self.name`, no duplicate ingredients, `qty > 0`, and no chaining (neither an ingredient having `components` nor a product referenced as an ingredient by another active product having `components`).

- [ ] **Step 3: Add `purchase_uom`, `conversion_factor`, and `stock_qty` to `POS 2 Purchase Receipt Item`**
  Update `pos_2_purchase_receipt_item.json` and ensure `pos_2_purchase_receipt_item.py` defaults `conversion_factor` to `1` if blank/unset.

- [ ] **Step 4: Migrate `erp.localhost` and verify schema**
  Run: `docker exec frappe16-backend-1 bench --site erp.localhost migrate`
  Expected: Migration succeeds cleanly; `tabPOS 2 Product Component` exists, and new columns exist on `tabPOS 2 Product` and `tabPOS 2 Purchase Receipt Item`.

---

### Task 3: HQ Bridge UOM Conversion Metadata & Sales Order Purchase UOM Preservation

**Files:**
- Modify: `ropi_pos_2/hq_bridge.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_hq_bridge.py`

**Interfaces:**
- Consumes: Task 2 `POS 2 Product.purchase_uom`.
- Produces:
  - `_normalize_catalog_item(...)` returns `{hq_item_code, item_name, item_group, stock_uom, base_stock_uom, conversion_factor, hq_rate}` where `stock_uom` remains the purchasing/sales UOM (`target_uom`), `base_stock_uom` is ERPNext's retail `stock_uom`, and `conversion_factor` is the positive float multiplier (`target_uom -> base_stock_uom`, default `1.0`).
  - `_resolve_po_items(...)` populates `item_entry["uom"]` from `product_meta.purchase_uom or unit_names_by_id.get(product_meta.unit, "")`.

- [ ] **Step 1: Write failing tests in `test_hq_bridge.py`**
  Add tests covering:
  - `_items_needing_uom_conversion` + `_normalize_catalog_item` returns `base_stock_uom="Pcs"`, `stock_uom="Pack"`, `conversion_factor=12.0` **even when `Item Price` already matches `uom="Pack"`** (Review Focus #1).
  - Returns `base_stock_uom="g"`, `stock_uom="Pack"`, `conversion_factor=500.0` for `Coffee Latte (500 g)` and `conversion_factor=1.0` when `sales_uom` is blank or equals `stock_uom`.
  - `_resolve_po_items` sends `uom="Pack"` from `POS 2 Product.purchase_uom` even when `POS 2 Product.unit` resolves to `"Pcs"` (Review Focus #2).

- [ ] **Step 2: Run targeted test to confirm failure**
  Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_hq_bridge`
  Expected: New test(s) FAIL because `base_stock_uom`/`conversion_factor` are missing and `_resolve_po_items` sends `Pcs`.

- [ ] **Step 3: Implement UOM metadata & SO UOM preservation in `ropi_pos_2/hq_bridge.py`**
  - In `_items_needing_uom_conversion(items, price_entries)`: include any item where `target_uom and stock_uom and target_uom != stock_uom` (unconditionally, even if an `Item Price` matches `target_uom`).
  - In `_normalize_catalog_item(row, price_entries, uom_cf_map)`: compute `conversion_factor = float(cf_map.get(target_uom.lower()) or 1.0)` when `target_uom.lower() != stock_uom.lower()` else `1.0` (fallback `1.0` if non-positive), and return `"base_stock_uom": stock_uom or target_uom` and `"conversion_factor": conversion_factor`.
  - In `_resolve_po_items(...)`: fetch `"purchase_uom"` on `POS 2 Product` and resolve `uom_name = (product_meta.purchase_uom or "").strip() or unit_names_by_id.get(product_meta.unit, "")`.

- [ ] **Step 4: Run `test_hq_bridge` to verify pass**
  Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_hq_bridge`
  Expected: All non-preexisting-ERPNext-installed tests PASS.

---

### Task 4: Purchasing Auto-Create & Receipt Stock UOM Conversion

**Files:**
- Modify: `ropi_pos_2/api/purchasing.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_purchasing_api.py` (or `test_inventory_purchasing_doctypes.py`)

**Interfaces:**
- Consumes: Task 2 schema, Task 3 `hq_bridge.fetch_hq_items_by_codes` returning `base_stock_uom` & `conversion_factor`.
- Produces:
  - `_ensure_hq_products` creates `POS 2 Product` with `unit = base_stock_uom`, `purchase_uom`, `purchase_conversion_factor`, `hpp = initial_purchase_rate / conversion_factor`, `show_in_pos = 0`.
  - Serialized PO items include `unit_name` (stock UOM), `purchase_uom` (purchasing UOM, fallback `unit_name`), and `conversion_factor`.
  - `create_purchase_receipt` (both PO-linked and standalone) posts `qty_change = qty * conversion_factor` and `unit_cost = line_total / stock_qty` to `apply_stock_movements`, and snapshots `purchase_uom`, `conversion_factor`, `stock_qty` on `POS 2 Purchase Receipt Item` (serialized on receipt responses).

- [ ] **Step 1: Write failing tests for HQ product auto-create & receipt conversion**
  Add tests verifying:
  - Creating an HQ PO for an item with `stock_uom="Pack"`, `base_stock_uom="Pcs"`, `conversion_factor=12`, `hq_rate=36000` auto-creates `POS 2 Product` with `unit`=`Pcs`, `purchase_uom="Pack"`, `purchase_conversion_factor=12`, `hpp=3000`, `show_in_pos=0`.
  - Receiving `2 Pack` @ `36000` from that PO: PO `received_qty=2`, Receipt `grand_total=72000`, Receipt Item `qty=2`, `purchase_uom="Pack"`, `conversion_factor=12`, `stock_qty=24`, Stock Ledger `qty_change=+24`, Product `current_stock=24`, Product `hpp=3000`.
  - Non-divisible cost rounding (Review Focus #3): receiving `1 Pack` @ `35000` with `conversion_factor=12` posts `stock_qty=12`, `stock_unit_cost = 35000 / 12` cleanly without errors, and total inventory value matches `35000`.
  - Standalone Purchase Receipt for a product with `purchase_uom="Pack"`, `purchase_conversion_factor=500`, `unit="g"`: receiving `1` @ `75000` posts `+500 g` with `hpp=150`.

- [ ] **Step 2: Run targeted purchasing tests to confirm failure**
  Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_purchasing_api`
  Expected: New tests FAIL.

- [ ] **Step 3: Implement conversion logic in `ropi_pos_2/api/purchasing.py`**
  - Update `_ensure_hq_products`: set `unit` from `meta.get("base_stock_uom") or meta.get("stock_uom")`, `purchase_uom` when purchasing UOM differs from stock UOM, `purchase_conversion_factor` from `meta.get("conversion_factor")`, and `hpp` divided by `conversion_factor`.
  - Add helper `_resolve_product_purchase_conversion(prod_row, unit_names_by_id) -> tuple[str, Decimal]` returning `(purchase_uom, conversion_factor)` (if `purchase_uom` is blank or equals stock unit, returns `(stock_unit, Decimal("1"))`; otherwise `(purchase_uom, Decimal(str(factor)))`).
  - Update `_build_po_receipt_items` and `_build_standalone_receipt_items` to look up product conversion factors, populate `purchase_uom`, `conversion_factor`, `stock_qty` on `child_items`, and pass `qty_change = stock_qty` and `unit_cost = _validate_decimal_bounds(line_total / stock_qty, ...)` (high precision `Decimal`, not rounded to integer IDR so `Rp 150/g` or `Rp 2916.67/Pcs` stays exact!) into `movements`.
  - Update PO & Receipt serializers to include `purchase_uom`, `conversion_factor`, and (on Receipt items) `stock_qty` + `unit_name`.

- [ ] **Step 4: Run purchasing & inventory doctype tests to verify pass**
  Run sequentially:
  - `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_purchasing_api`
  - `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_inventory_purchasing_doctypes`
  Expected: All new and existing tests PASS (except pre-existing Frappe v16 `'QUERY'` whitelist quirk if present).

---

### Task 5: Catalog Product Conversion & Components CRUD + Shared Loader

**Files:**
- Modify: `ropi_pos_2/api/catalog.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_catalog_api.py`

**Interfaces:**
- Consumes: Task 2 `POS 2 Product` fields & `POS 2 Product Component` child table.
- Produces:
  - `save_product` accepts `purchase_uom`, `purchase_conversion_factor`, and `components` (`[{ingredient, qty}]`).
  - `list_products` & `save_product` serialize `purchase_uom`, `purchase_conversion_factor`, `components` (`[{ingredient, ingredient_name, unit_name, qty, hpp, current_stock}]`), `has_components`, `estimated_component_hpp`, `available_from_components`.
  - `load_product_components(outlet: str, product_ids) -> dict[str, list[dict]]` — bulk loader returning `{product_name: [{ingredient, qty}, ...]}` for active products that have components (consumed by `cashier.py` and `inventory.py`).

- [ ] **Step 1: Write failing tests in `test_catalog_api.py`**
  Add tests verifying:
  - `save_product` persists `purchase_uom="Pack"`, `purchase_conversion_factor=12` (and normalizes factor to `1` when `purchase_uom` is blank or matches `unit_name`; rejects `<= 0`).
  - `save_product` persists multi-item `components` (e.g., `Es Coffee Latte` -> `25 g Coffee Latte` + `1 Pcs Gelas`) and `list_products` returns enriched `components`, `has_components=1`, `estimated_component_hpp`, and `available_from_components`.
  - Validation rejects: self-reference, duplicate ingredient, `qty <= 0`, cross-outlet ingredient, chaining (ingredient with components, or adding components to an already-used ingredient), and archiving (`is_active=0`) or deleting (`delete_product`) an ingredient referenced by an active product (Review Focus #5).

- [ ] **Step 2: Run targeted catalog tests to confirm failure**
  Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_catalog_api`
  Expected: New tests FAIL.

- [ ] **Step 3: Implement product conversion, components CRUD, and `load_product_components` in `ropi_pos_2/api/catalog.py`**
  - Extend `PRODUCT_FIELDS` with `"purchase_uom"`, `"purchase_conversion_factor"`.
  - In `_apply_product_fields`: parse & validate `purchase_uom`, `purchase_conversion_factor`, and optional `components` (only replace `doc.components` when `"components"` key is explicitly passed in `payload`, so partial updates don't wipe existing components).
  - Add `_assert_not_used_as_active_component(outlet, product_name)` called from `delete_product` and when `save_product` sets `is_active=0`.
  - Add `load_product_components(outlet: str, product_ids) -> dict[str, list[dict]]` and helper `compute_component_availability(components, ingredient_map, *, allow_negative=False) -> tuple[float, float]` returning `(available_stock, estimated_hpp)`.
  - Enrich `list_products` and `save_product` responses with `unit_name`, `components`, `has_components`, `estimated_component_hpp`, `available_from_components`.

- [ ] **Step 4: Run `test_catalog_api` to verify pass**
  Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_catalog_api`
  Expected: All tests PASS.

---

### Task 6: Cashier Component Deduction, Void/Return Restoration & Inventory Stock Visibility

**Files:**
- Modify: `ropi_pos_2/api/cashier.py`
- Modify: `ropi_pos_2/api/orders.py` (verify compatibility — keep snapshot restoration intact)
- Modify: `ropi_pos_2/api/inventory.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_cashier_api.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_orders_api.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_inventory_api.py`

**Interfaces:**
- Consumes: Task 5 `load_product_components(outlet, product_ids)` and `compute_component_availability(...)`.
- Produces:
  - `get_cashier_catalog` computes virtual `current_stock` and `hpp` for products with `components`.
  - `create_order` deducts ingredient stock for standalone and Package-embedded component products (regardless of parent `track_stock`), respects ingredient `track_stock` and outlet `allow_negative_stock`, records live ingredient-based `hpp`, and writes `POS 2 Order Item.recipe_deductions_json`.
  - `void_order` & `return_order` restore exact snapshot-scaled ingredients even after `components` are modified.
  - `get_stock_balance` includes `has_components`, `available_from_components`, `purchase_uom`, `purchase_conversion_factor`; `create_stock_entry` rejects component-backed products.

- [ ] **Step 1: Write failing tests in `test_cashier_api.py`, `test_orders_api.py`, and `test_inventory_api.py`**
  - `test_cashier_api.py`:
    - End-to-end Receipt → Cashier: receive `1 Pack` Coffee Latte (`500 g` @ `75000` → `150/g`) and `1 slop` Gelas (`50 Pcs` @ `40000` → `800/Pcs`), configure `Es Coffee Latte` (`track_stock=0`, components: `25 g` Coffee Latte + `1 Pcs` Gelas), verify `get_cashier_catalog` shows `current_stock=20` & `hpp=4550`, checkout `2 Cup` standalone + `1 Cup` inside a Package → deducts `-75 g` Coffee Latte & `-3 Pcs` Gelas, records `recipe_deductions_json`, and rejects checkout when `allow_negative_stock=0` and stock is insufficient (Review Focus #4).
  - `test_orders_api.py`:
    - Edit `Es Coffee Latte` components after checkout, then execute partial Return (`1` of `2` Cup) and Void on a second order → verify exact snapshot quantities (`+25 g` & `+1 Pcs`, then full restore) are restored to ingredient stocks (Review Focus #4).
  - `test_inventory_api.py`:
    - Verify `get_stock_balance` includes `has_components=1`, `available_from_components=20`, and `create_stock_entry` raises `ValidationError` when targeting a component-backed product (Review Focus #5).

- [ ] **Step 2: Run targeted tests to confirm failure**
  Run sequentially: `test_cashier_api`, `test_orders_api`, `test_inventory_api`.
  Expected: New tests FAIL.

- [ ] **Step 3: Wire `load_product_components` into `cashier.py` and `inventory.py`**
  - In `ropi_pos_2/api/cashier.py`: replace the Task 1 stub with `load_product_components` from `ropi_pos_2.api.catalog`; remove `yield_qty` divisor (components are per 1 unit directly); trigger whenever `components` is non-empty (regardless of parent `track_stock`, while checking each ingredient's `track_stock` when creating stock movements).
  - In `ropi_pos_2/api/inventory.py`:
    - In `_build_stock_balance_response`: bulk-load `load_product_components` and attach `has_components`, `available_from_components`, `purchase_uom`, `purchase_conversion_factor` to each item row.
    - In `_resolve_and_validate_entry_products`: check `load_product_components` for requested products and throw a clear Indonesian `ValidationError` if any product has `components`.

- [ ] **Step 4: Run `test_cashier_api`, `test_orders_api`, and `test_inventory_api`**
  Run sequentially via `bench --site erp.localhost run-tests`.
  Expected: All new and existing tests PASS (excluding only pre-existing Frappe v16 `'QUERY'` whitelist quirk).

---

### Task 7: Frontend UI (`CatalogProductsPage`, `PoFormDialog`, `ReceiptCreateDialog`, `ReceiptDetailDialog`, `InventoryStockPage`) + Verification

**Files:**
- Modify: `POS/src/pages/CatalogProductsPage.vue`
- Modify: `POS/src/components/purchasing/PoFormDialog.vue`
- Modify: `POS/src/components/purchasing/ReceiptCreateDialog.vue`
- Modify: `POS/src/components/purchasing/ReceiptDetailDialog.vue` (if present — check exact filename)
- Modify: `POS/src/pages/InventoryStockPage.vue`
- Modify: `POS/src/utils/i18n.js`
- Modify: `POS/src/__tests__/catalogPages.test.js`, `POS/src/__tests__/purchasingPages.test.js`, `POS/src/__tests__/inventoryPages.test.js`

**Interfaces:**
- Consumes: Backend APIs from Tasks 3–6 (`list_hq_catalog_items`, `list_products`, `save_product`, `get_purchase_order`, `create_purchase_receipt`, `get_stock_balance`).
- Produces: Complete SPA bundle in `ropi_pos_2/public/pos/`.

- [ ] **Step 1: Write failing Vitest tests for Frontend changes**
  - `catalogPages.test.js`: verify `CatalogProductsPage` renders `purchase_uom` & `purchase_conversion_factor` inputs (auto-filled when selecting an HQ item with `base_stock_uom` & `conversion_factor`), allows adding/removing `components` via `SearchableSelect` with live unit badge & **Estimasi HPP Bahan / Unit**, and sends `purchase_uom`, `purchase_conversion_factor`, and `components` to `save_product`.
  - `purchasingPages.test.js`: verify `PoFormDialog` shows `purchase_uom || unit_name` and `ReceiptCreateDialog` shows `purchase_uom || unit_name` plus live stock conversion hint (`→ +24 Pcs` / `→ +500 g`) when `conversion_factor > 1`.
  - `inventoryPages.test.js`: verify `InventoryStockPage` displays `Ikut bahan (20)` badge for component-backed products.

- [ ] **Step 2: Run Vitest to confirm failure**
  Run: `npm.cmd run test:run -- --maxWorkers=4` in `D:\ropi-pos-2\POS`
  Expected: New assertions FAIL.

- [ ] **Step 3: Implement frontend changes**
  - Add concise Indonesian i18n keys in `POS/src/utils/i18n.js` for purchase UOM conversion, product components, receipt conversion preview, and inventory component-backed badge.
  - Update `POS/src/pages/CatalogProductsPage.vue`:
    - On HQ item selection (`onSelectHqItem`): populate `unit`/`hq_unit_name` from `base_stock_uom || stock_uom`, `purchase_uom` (if different), `purchase_conversion_factor`, and `hpp = hq_rate / conversion_factor`.
    - Add compact **Konversi Satuan Beli** inputs + **Bahan Baku Dipotong Saat Terjual** section (using `SearchableSelect`, ingredient unit pill, live HPP preview) inside the existing `FormPageSheet`, and subtle `Potong X bahan` badge in product list.
  - Update `PoFormDialog.vue`, `ReceiptCreateDialog.vue` (and receipt detail dialog if applicable) to show `purchase_uom || unit_name` and live `→ +X <unit_name>` preview when `conversion_factor > 1`.
  - Update `InventoryStockPage.vue` to show `Ikut bahan (X)` for `has_components` rows.

- [ ] **Step 4: Run full Vitest suite, Vite build, worker restart, and live verification**
  - Run: `npm.cmd run test:run -- --maxWorkers=4` and `npm.cmd run build` in `D:\ropi-pos-2\POS`.
  - Restart Docker workers: `docker restart frappe16-backend-1 frappe16-queue-short-1 frappe16-queue-long-1` + `bench --site erp.localhost clear-cache`.
  - Verify live local (`http://127.0.0.1:8080/ropi-pos-2`) & tunnel HTTP `200` serving new bundle hash, and live `list_hq_catalog_items` for `CUST-260161` returning `base_stock_uom="Pcs"` & `conversion_factor=12.0` for `Dough Ropi Coklat` and `base_stock_uom="g"` & `conversion_factor=500.0` for `Coffee Latte (500 g)`.
  - Update `PROJECT_STATE.md` (keep under 80 lines).
