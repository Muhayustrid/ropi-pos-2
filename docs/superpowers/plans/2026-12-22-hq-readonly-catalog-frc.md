# HQ Read-Only Catalog, Auto-Linked HQ PO & FRC POS Visibility Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enable FRC/branch outlets to browse JURI GROUP's ERPNext `Item` catalog read-only, auto-link HQ items on HQ Purchase Orders without manual `hq_item_code` entry, and control Cashier screen visibility (`show_in_pos`) while maintaining 100% isolation from JURI GROUP inventory and accounting.

**Architecture:** Extend `ropi_pos_2/hq_bridge.py` with read-only `Item` + `Item Price` queries for both `Same-Site` and `Remote REST API` adapters, add `POS 2 Product.show_in_pos` and optional `POS 2 Outlet` HQ catalog filters (`hq_item_groups`, `hq_price_list`), auto-resolve/create local `POS 2 Product` (`show_in_pos=0`) inside the existing `save_purchase_order` savepoint when ordering HQ items, and wire the Vue SPA (`OutletsPage`, `CatalogProductsPage`, `PoFormDialog`).

**Tech Stack:** Frappe v16 / Python (`frappe.qb`, `requests`), Vue 3 + Pinia SPA, Vitest + `@vue/test-utils`, Frappe `bench run-tests`.

**Spec:** `docs/superpowers/specs/2026-12-22-hq-readonly-catalog-frc-design.md`

## Global Constraints

- Strict JURI GROUP isolation: never write to ERPNext `Item`, `Item Price`, `Stock Ledger Entry`, `GL Entry`, or `Sales Invoice`; only read-only catalog/status queries and the existing HQ `Sales Order` sync are allowed.
- Keep `POS 2 Product.show_in_pos` default `1` on DocType and manual product creation, and default `0` when auto-created from an HQ PO.
- Never leak `hq_api_key` / `hq_api_secret` to the client or error strings (`scrub_hq_error` + `allow_redirects=False`).
- Verify every Material Symbol name used in Vue exists in `POS/src/assets/fonts/material-symbols-rounded-subset.ttf` before using it.
- Do not run `git commit` or `git push` without explicit user authorization.
- Run Frappe `bench run-tests` sequentially (never parallel, to avoid `tabSingles` lock collisions) and Vitest via `npm.cmd run test:run -- --maxWorkers=4` in `D:\ropi-pos-2\POS`.

## Review Focus

- **Unrelated local product name collision:** An outlet already has a local product named `"Roti Coklat"` (`hq_item_code=""`) and orders an HQ item also named `"Roti Coklat"` (`ITEM-001`) — auto-create must disambiguate to `"Roti Coklat (ITEM-001)"` instead of crashing on unique name or overwriting the local product. (Pinned in Task 4.)
- **Archived local HQ product:** An outlet previously archived (`is_active=0`) a product linked to `ITEM-001` and tries to order `ITEM-001` again — backend must raise a clear `ValidationError` instructing reactivation rather than silently creating a duplicate `hq_item_code`. (Pinned in Task 4.)
- **Duplicate `hq_item_code` across case variants:** Saving `"item-001"` when `"ITEM-001"` already exists in the same outlet must fail with a `ValidationError`, while another outlet may still link `"ITEM-001"`. (Pinned in Task 3.)
- **Package containing `show_in_pos=0` component:** Standalone POS checkout of a `show_in_pos=0` product must fail, while selling a `POS 2 Package` whose fixed item or option is `show_in_pos=0` (e.g. packaging box) must still succeed and deduct stock. (Pinned in Task 3.)
- **HQ server offline when opening HQ PO form:** `list_hq_catalog_items` returns `{ bridge_enabled: true, items: [], error: "..." }` without HTTP 500, and `PoFormDialog` shows a warning banner while still allowing selection of locally linked HQ products. (Pinned in Task 3 & Task 6.)

---

### Task 1: Schema & Outlet HQ Filter Config (`POS 2 Product`, `POS 2 Outlet`, `admin.py`)

**Files:**
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_product/pos_2_product.json`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_outlet/pos_2_outlet.json`
- Modify: `ropi_pos_2/api/admin.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_admin_api.py`

**Interfaces:**
- Consumes: existing `POS 2 Product` and `POS 2 Outlet` DocTypes and `admin.py` outlet CRUD + `duplicate_outlet_catalog`.
- Produces:
  - `POS 2 Product.show_in_pos` (`Check`, default `1`)
  - `POS 2 Outlet.hq_item_groups` (`Small Text`, `permlevel: 1`)
  - `POS 2 Outlet.hq_price_list` (`Data`, `permlevel: 1`)
  - `admin.list_outlets`, `admin.get_outlet`, `admin.create_outlet`, `admin.update_outlet` returning/accepting `hq_item_groups` and `hq_price_list`
  - `admin._copy_products` copying `show_in_pos`

- [ ] **Step 1: Add DocType fields and bump `modified` timestamps**
  - In `pos_2_product.json`: add `show_in_pos` (`fieldtype: "Check"`, `default: "1"`, `label: "Tampil di Kasir"`) right after `track_stock` in `field_order` and `fields`; bump `modified`.
  - In `pos_2_outlet.json`: add `hq_item_groups` (`fieldtype: "Small Text"`, `label: "Filter Item Group HQ"`, `permlevel: 1`) and `hq_price_list` (`fieldtype: "Data"`, `label: "Price List HQ"`, `permlevel: 1`) inside `hq_bridge_section` in `field_order` and `fields`; bump `modified`.

- [ ] **Step 2: Run Frappe migrate so DB columns exist**
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost migrate`
  - Expected: exit 0 with `POS 2 Product` and `POS 2 Outlet` synced.

- [ ] **Step 3: Write failing tests in `test_admin_api.py`**
  - Add test asserting `create_outlet` / `update_outlet` / `get_outlet` persist and return `hq_item_groups` and `hq_price_list` (trimmed string, default `""`), and `duplicate_outlet_catalog` copies `show_in_pos=0` accurately (not reset to `1`).

- [ ] **Step 4: Run test to verify failure**
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_admin_api`
  - Expected: FAIL on missing `hq_item_groups` / `hq_price_list` or uncopied `show_in_pos`.

- [ ] **Step 5: Update `ropi_pos_2/api/admin.py`**
  - Add `"hq_item_groups"` and `"hq_price_list"` to `OUTLET_LIST_FIELDS`, `OUTLET_DETAIL_FIELDS`, and `_apply_outlet_fields` (Admin/System Manager `permlevel: 1` branch, normalized via `optional_str(...) or ""`).
  - Add `"show_in_pos"` to `_copy_products` `src_rows` fields and `new_doc` dict (`cint(row.show_in_pos)`).

- [ ] **Step 6: Re-run `test_admin_api.py` to verify pass**
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_admin_api`
  - Expected: PASS (0 failures).

---

### Task 2: Read-Only HQ Catalog Adapter (`ropi_pos_2/hq_bridge.py`)

**Files:**
- Modify: `ropi_pos_2/hq_bridge.py`
- Create: `ropi_pos_2/ropi_pos_2/tests/test_hq_catalog_bridge.py`

**Interfaces:**
- Consumes: `POS 2 Outlet` fields `hq_bridge_mode`, `hq_base_url`, `hq_api_key`, `hq_api_secret`, `hq_item_groups`, `hq_price_list`; existing `_build_adapter`, `_validate_bridge_mode`, `HQBridgeError`, `scrub_hq_error`.
- Produces:
  - `list_hq_catalog_items(outlet_doc, search: str | None = None, limit: int = 50) -> list[dict]`
  - `fetch_hq_items_by_codes(outlet_doc, item_codes: list[str]) -> dict[str, dict]`
  - Normalized item dict shape: `{"hq_item_code": str, "item_name": str, "item_group": str, "stock_uom": str, "hq_rate": float}`

- [ ] **Step 1: Write failing unit tests in `test_hq_catalog_bridge.py`**
  - Test `_parse_hq_item_groups("Produk Jadi FRC, Bahan Baku FRC, ") -> ["Produk Jadi FRC", "Bahan Baku FRC"]`.
  - Test `list_hq_catalog_items` in `Remote REST API` mode (mocking `requests.request`):
    - Verifies only `GET` calls to `/api/resource/Item` (with `disabled=0`, `is_sales_item=1`, optional `item_group in ...`, optional `or_filters` for `search`) and `/api/resource/Item Price` when `hq_price_list` is configured.
    - Verifies `Item Price.price_list_rate` (respecting `valid_from`/`valid_upto`) overrides `Item.standard_rate`, and missing items fall back to `standard_rate`.
    - Verifies secrets are scrubbed if HTTP returns 500 or network error (`HQBridgeError`).
  - Test `fetch_hq_items_by_codes` returns dict keyed by `item_code.lower()` (or canonical `hq_item_code`) for both `Remote REST API` and `Same-Site` (including Same-Site missing `Item` DocType raising `ValidationError`).

- [ ] **Step 2: Run test to verify failure**
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_hq_catalog_bridge`
  - Expected: FAIL (`ImportError` on `list_hq_catalog_items`).

- [ ] **Step 3: Implement read-only catalog methods in `ropi_pos_2/hq_bridge.py`**
  - Add `_parse_hq_item_groups(raw: str | None) -> list[str]` and `_clamp_catalog_limit(limit: int) -> int` (1..100).
  - Add `_require_samesite_item()` checking `frappe.db.exists("DocType", "Item")`.
  - Add `list_catalog_items(item_groups, price_list, search, limit)` and `fetch_items_by_codes(item_codes, price_list)` on both `_RemoteRestAdapter` and `_SameSiteAdapter` (pure `GET` / `frappe.get_all`, zero writes).
  - Add `_resolve_item_prices(price_rows, today_str)` picking valid selling `price_list_rate` per `item_code` with fallback to `standard_rate`.
  - Export public `list_hq_catalog_items(outlet_doc, search=None, limit=50)` and `fetch_hq_items_by_codes(outlet_doc, item_codes)`.

- [ ] **Step 4: Run `test_hq_catalog_bridge.py` to verify pass**
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_hq_catalog_bridge`
  - Expected: PASS (0 failures).

---

### Task 3: Catalog API (`show_in_pos`, `list_hq_catalog_items`, `ensure_outlet_unit`) & Cashier Visibility Guard

**Files:**
- Modify: `ropi_pos_2/api/catalog.py`
- Modify: `ropi_pos_2/api/cashier.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_catalog_api.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_cashier_api.py`

**Interfaces:**
- Consumes: `hq_bridge.list_hq_catalog_items`, `hq_bridge.HQBridgeError`, `POS 2 Product.show_in_pos`.
- Produces:
  - `catalog.ensure_outlet_unit(outlet: str, unit_name: str | None) -> str | None` (reusable helper for Task 4)
  - `catalog.list_hq_catalog_items(outlet: str, search: str | None = None, limit: int = 50) -> dict` returning `{"bridge_enabled": bool, "items": list[dict], "error": str | None}` where each item includes `"local_product": dict | None`
  - `catalog.list_products(outlet, search=None, category=None, include_inactive=0, show_in_pos=None)`
  - `catalog.save_product` persisting `show_in_pos` (default `1` on new), accepting optional `hq_unit_name` when `unit` is blank, and rejecting duplicate `hq_item_code` (case-insensitive) within the same outlet
  - `cashier.get_cashier_catalog` & `cashier.submit_order` enforcing `show_in_pos == 1` on standalone products while allowing `show_in_pos == 0` inside package components

- [ ] **Step 1: Write failing tests in `test_catalog_api.py` and `test_cashier_api.py`**
  - In `test_catalog_api.py`:
    - `save_product` defaults `show_in_pos=1`, persists `show_in_pos=0`, resolves/auto-creates unit via `hq_unit_name`, and rejects case-insensitive duplicate `hq_item_code` in the same outlet (allowing same `hq_item_code` in another outlet).
    - `list_products` filters by `show_in_pos=1`, `show_in_pos=0`, and `show_in_pos=None`.
    - `list_hq_catalog_items`: returns `{"bridge_enabled": False, "items": [], "error": None}` when `Off`; returns enriched `local_product` when bridge active; catches `HQBridgeError` and returns `{"bridge_enabled": True, "items": [], "error": "..."}` without raising 500; rejects Cashier role with `PermissionError`.
  - In `test_cashier_api.py`:
    - `get_cashier_catalog` omits `show_in_pos=0` product.
    - `submit_order` rejects standalone `show_in_pos=0` product with `ValidationError`, AND succeeds when a `POS 2 Package` contains a `show_in_pos=0` component and still deducts its stock.

- [ ] **Step 2: Run tests to verify failure**
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_catalog_api`
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_cashier_api`
  - Expected: FAIL on new assertions.

- [ ] **Step 3: Implement updates in `ropi_pos_2/api/catalog.py`**
  - Add `"show_in_pos"` to `PRODUCT_CASHIER_FIELDS` (automatically included in `PRODUCT_MANAGER_FIELDS`).
  - Add `ensure_outlet_unit(outlet: str, unit_name: str | None) -> str | None`: case-insensitive lookup on `POS 2 Unit` (`outlet == clean_outlet`), reactivate/return active match or insert new active `POS 2 Unit`.
  - Update `list_products` to accept `show_in_pos: str | int | None = None` and apply `table.show_in_pos == parse_flag(...)` when provided and non-empty.
  - Update `_apply_product_fields` to persist `show_in_pos`, resolve `hq_unit_name` via `ensure_outlet_unit` when `unit` is empty, and enforce unique case-insensitive `hq_item_code` per `outlet` (excluding `doc.name`).
  - Add `@frappe.whitelist(methods=["GET", "POST"]) def list_hq_catalog_items(outlet, search=None, limit=50) -> dict`.

- [ ] **Step 4: Implement visibility guard in `ropi_pos_2/api/cashier.py`**
  - In `_fetch_catalog_products`: filter `{"outlet": outlet, "is_active": 1, "show_in_pos": 1}`.
  - In `_load_checkout_entities`: add `"show_in_pos"` to `POS 2 Product` query fields.
  - In `_price_checkout_lines` (standalone product branch only, NOT package component branch): check `if cint(prod.show_in_pos) != 1: frappe.throw(...)`.

- [ ] **Step 5: Re-run `test_catalog_api.py` and `test_cashier_api.py` to verify pass**
  - Run both modules sequentially.
  - Expected: PASS (0 failures).

---

### Task 4: Auto-Linking HQ Items on Purchase Order (`ropi_pos_2/api/purchasing.py`)

**Files:**
- Modify: `ropi_pos_2/api/purchasing.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_purchasing_api.py`

**Interfaces:**
- Consumes: `hq_bridge.fetch_hq_items_by_codes`, `catalog.ensure_outlet_unit`, `POS 2 Product.show_in_pos`.
- Produces:
  - `purchasing.save_purchase_order` accepting PO item rows with either `product` or `hq_item_code` (when `is_hq_supplier == 1`), resolving existing active local match or auto-creating `POS 2 Product` (`show_in_pos=0`, `track_stock=1`, `price=0`, verified from HQ) inside `pos2_save_po` savepoint.

- [ ] **Step 1: Write failing tests in `test_purchasing_api.py`**
  - Test HQ PO with new `hq_item_code` (no `product`): verifies `fetch_hq_items_by_codes` is called, `POS 2 Product` is auto-created (`show_in_pos=0`, `track_stock=1`, `price=0`, `hpp=unit_cost`, `hq_item_code` set, `POS 2 Unit` auto-created), PO line carries `product` + `hq_item_code`, and subsequent `create_purchase_receipt` updates stock & weighted HPP.
  - Test HQ PO with `hq_item_code` matching an existing active local product: binds to existing product without overwriting its `price` or `show_in_pos=1`.
  - Test HQ PO name collision with unrelated local product (`hq_item_code=""` and same `product_name`): auto-creates `"<item_name> (<hq_item_code>)"` without touching local product.
  - Test HQ PO with `hq_item_code` matching only an archived (`is_active=0`) local product: raises `ValidationError` instructing reactivation.
  - Test HQ PO with unknown `hq_item_code` not returned by HQ: raises `ValidationError` and rolls back savepoint (0 orphan products).
  - Test local supplier PO (`is_hq_supplier=0`) with `hq_item_code`-only row: raises `ValidationError`.

- [ ] **Step 2: Run test to verify failure**
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_purchasing_api`
  - Expected: FAIL on `product` required error / missing auto-link.

- [ ] **Step 3: Implement HQ item resolution in `ropi_pos_2/api/purchasing.py`**
  - In `_parse_po_payload`: allow `product = optional_str(...)` and `hq_item_code = optional_str(...)`; require at least one per row.
  - Add `_resolve_po_item_products(outlet, outlet_doc, is_hq_order, items)`:
    - Reject `hq_item_code`-only rows when `not is_hq_order`.
    - Resolve explicit `product` rows via existing `_fetch_outlet_products_map`.
    - For `hq_item_code`-only rows: batch-query `POS 2 Product` by `outlet` & `LOWER(hq_item_code)`; reuse active match; raise `ValidationError` on inactive-only match; batch-verify remaining unknown codes via `hq_bridge.fetch_hq_items_by_codes(outlet_doc, missing_codes)`; auto-create `POS 2 Product` (`show_in_pos=0`, `track_stock=1`, `price=0`, `hpp=unit_cost or hq_rate`, disambiguated `product_name` if name exists locally, unit via `ensure_outlet_unit`).
  - Move `_resolve_po_item_products` inside the `pos2_save_po` savepoint in `save_purchase_order` so any downstream error rolls back auto-created products cleanly.

- [ ] **Step 4: Run `test_purchasing_api.py` to verify pass**
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_purchasing_api`
  - Expected: PASS (0 failures).

---

### Task 5: Frontend — `OutletsPage.vue` & `CatalogProductsPage.vue`

**Files:**
- Modify: `POS/src/utils/i18n.js`
- Modify: `POS/src/pages/OutletsPage.vue`
- Modify: `POS/src/pages/CatalogProductsPage.vue`
- Test: `POS/src/__tests__/adminPages.test.js`
- Test: `POS/src/__tests__/catalogMasterPages.test.js`

**Interfaces:**
- Consumes: `admin.create_outlet`/`update_outlet` (`hq_item_groups`, `hq_price_list`), `catalog.list_products` (`show_in_pos`), `catalog.save_product` (`show_in_pos`, `hq_unit_name`, `hq_item_code`), `catalog.list_hq_catalog_items`, `auth.activeOutlet.hq_bridge_mode`.
- Produces:
  - Outlet form HQ filter inputs (`data-hq-item-groups`, `data-hq-price-list`)
  - Product list `show_in_pos` filter (`data-filter-show-in-pos`), `HQ` badge (`data-product-hq-badge`), form `show_in_pos` checkbox (`data-product-show-in-pos`), optional HQ catalog picker (`data-hq-catalog-picker`) on new products, read-only HQ link pill + `<details>` advanced override.

- [ ] **Step 1: Write failing Vitest specs in `adminPages.test.js` and `catalogMasterPages.test.js`**
  - `adminPages.test.js`: assert `hq_item_groups` and `hq_price_list` load into form and are sent in `update_outlet`.
  - `catalogMasterPages.test.js`:
    - Assert `show_in_pos` filter sends `show_in_pos` to `list_products`.
    - Assert products with `hq_item_code` show `[data-product-hq-badge]` while local products do not.
    - Assert when `activeOutlet.hq_bridge_mode === "Remote REST API"`, opening `+ Tambah Produk` loads `list_hq_catalog_items`, selecting an HQ item auto-fills `product_name`, `hpp`, `hq_item_code`, and submits `show_in_pos` + `hq_unit_name` (when unit not in dropdown) without typing a manual HQ code; and when `hq_bridge_mode === "Off"`, HQ picker is hidden.

- [ ] **Step 2: Run targeted Vitest to verify failure**
  - Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/adminPages.test.js src/__tests__/catalogMasterPages.test.js` (workdir `D:\ropi-pos-2\POS`)
  - Expected: FAIL on new selectors/assertions.

- [ ] **Step 3: Implement i18n keys, `OutletsPage.vue`, and `CatalogProductsPage.vue`**
  - Add concise Indonesian copy in `POS/src/utils/i18n.js` for `outlets.hqItemGroups*`, `outlets.hqPriceList*`, `products.showInPos*`, `products.hqPicker*`, `products.hqLinked*`.
  - Update `OutletsPage.vue` form state, payload, and template inside HQ Bridge section with `hq_item_groups` and `hq_price_list`.
  - Update `CatalogProductsPage.vue`:
    - Add `showInPosFilter` (`""` | `"1"` | `"0"`) in `FilterBar` + active filter count + `list_products` params.
    - Render compact `HQ` badge beside `product_name` when `row.hq_item_code` is non-empty, and subtle non-Cashier tag if `!Number(row.show_in_pos)`.
    - In `FormPageSheet`: add `form.show_in_pos` checkbox (default `true`), optional searchable HQ catalog picker when `!form.name && isHqBridgeActive` (selecting an unlinked HQ item fills `product_name`, matches local `unit` or sets `hq_unit_name`, fills `hpp`, sets `hq_item_code`; clicking an already-linked HQ item opens that existing product for editing), and replace prominent raw `hq_item_code` input with read-only link status + `<details>` manual override.

- [ ] **Step 4: Run Vitest to verify pass**
  - Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/adminPages.test.js src/__tests__/catalogMasterPages.test.js`
  - Expected: PASS (0 failures).

---

### Task 6: Frontend — `PoFormDialog.vue` Auto-Linked HQ Item Selector & Full Verification

**Files:**
- Modify: `POS/src/utils/i18n.js`
- Modify: `POS/src/components/purchasing/PoFormDialog.vue`
- Modify: `POS/src/pages/PurchasingOrdersPage.vue` (if outlet/bridge prop needs passing)
- Test: `POS/src/__tests__/purchasingPages.test.js`

**Interfaces:**
- Consumes: `catalog.list_hq_catalog_items`, `purchasing.save_purchase_order` (accepting `product` or `hq_item_code`), `auth.activeOutlet.hq_bridge_mode`.
- Produces:
  - HQ PO item picker in `PoFormDialog.vue` (auto-loads HQ catalog when `is_hq_supplier == 1` and HQ Bridge active, auto-fills `unit_cost`, submits `product` when linked or `hq_item_code` when new, falls back gracefully with warning banner if HQ offline).

- [ ] **Step 1: Write failing Vitest specs in `purchasingPages.test.js`**
  - Test selecting an HQ supplier (`is_hq_supplier: 1`) when `activeOutlet.hq_bridge_mode === "Remote REST API"` calls `list_hq_catalog_items`, lets the user pick an unlinked HQ item (auto-filling `unit_cost`), and submits `{ hq_item_code, qty, unit_cost }` to `save_purchase_order` without showing missing-HQ-code warnings.
  - Test selecting a linked HQ item submits `{ product, qty, unit_cost }`.
  - Test when `list_hq_catalog_items` returns `{ bridge_enabled: true, items: [], error: "Timeout HQ" }`, `PoFormDialog` shows a warning banner (`data-hq-catalog-error`) and still allows choosing locally linked HQ products.
  - Test selecting a local supplier (`is_hq_supplier: 0`) uses outlet products and does NOT call `list_hq_catalog_items`.

- [ ] **Step 2: Run targeted Vitest to verify failure**
  - Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/purchasingPages.test.js` (workdir `D:\ropi-pos-2\POS`)
  - Expected: FAIL on new HQ catalog PO tests.

- [ ] **Step 3: Implement HQ catalog mode in `PoFormDialog.vue`**
  - Check `isHqCatalogMode = computed(() => Boolean(selectedSupplier.value?.is_hq_supplier) && Boolean(hqBridgeActive.value))`.
  - Watch `isHqCatalogMode` (with sequence guard for stale responses) to fetch `ropi_pos_2.api.catalog.list_hq_catalog_items({ outlet, limit: 100 })`.
  - In HQ Catalog mode (when items loaded): populate row item dropdown from HQ catalog (marking items already linked vs `"Baru di outlet"`), preserve existing Draft PO rows by matching on `hq_item_code` or `local_product.name` (adding a fallback option if an existing item is outside the fetched page), auto-fill `unit_cost = item.hq_rate` on selection, and build submit payload with `product` (if `local_product?.name`) or `hq_item_code` (if unlinked).
  - If `hqCatalogError` is returned, display warning `NoticeBanner` (`data-hq-catalog-error`) and fall back row options to outlet products with `hq_item_code`.
  - Preserve full existing behavior for local suppliers and `hq_bridge_mode === "Off"`.

- [ ] **Step 4: Run full frontend test suite + Vite build**
  - Run: `npm.cmd run test:run -- --maxWorkers=4` and `npm.cmd run build` (workdir `D:\ropi-pos-2\POS`)
  - Expected: all Vitest files pass, Vite build clean.

- [ ] **Step 5: Run full backend regression tests + restart/clear-cache + live HTTP check**
  - Run sequentially in `frappe16-backend-1`:
    - `test_admin_api`, `test_hq_catalog_bridge`, `test_catalog_api`, `test_cashier_api`, `test_purchasing_api`
    - `bench --site erp.localhost clear-cache`
  - Verify live local (`http://127.0.0.1:8080/ropi-pos-2`) and tunnel (`https://refresh-acres-wagner-asin.trycloudflare.com/ropi-pos-2`) return HTTP `200` with the new bundle hash.
  - Update `PROJECT_STATE.md`.
