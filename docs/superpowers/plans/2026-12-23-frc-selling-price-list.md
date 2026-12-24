# FRC Selling Price List (Daftar Harga Jual Kasir) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every FRC outlet its own isolated Selling Price Lists (`POS 2 Price List`) with a 1-click shortcut page (`Katalog → Daftar Harga Jual`) to switch active Cashier selling prices anytime without touching other outlets or ERPNext JURI GROUP.

**Architecture:** Add parent DocType `POS 2 Price List` + child `POS 2 Price List Item` scoped strictly by `outlet`, plus optional pointer `POS 2 Outlet.active_price_list` (blank = base prices). Share one server-side override resolver in `ropi_pos_2/api/cashier.py` across `get_catalog`, `preview_checkout`, and `submit_order`, expose Manager/Admin CRUD + 1-click switcher endpoints in `ropi_pos_2/api/catalog.py`, and add `CatalogPriceListsPage.vue` + a read-only active price list pill in `CashierPage.vue`.

**Tech Stack:** Frappe v16 (Python, MariaDB, DocTypes, IntegrationTestCase), Vue 3 + Vite + Vitest (jsdom), existing UI primitives (`PageHeader`, `FilterBar`, `DataTable`, `FormPageSheet`, `IndonesianNumberInput`, `ConfirmDialog`, `NoticeBanner`, `StatusBadge`).

**Spec:** `docs/superpowers/specs/2026-12-23-frc-selling-price-list-design.md`

## Global Constraints

- 100% isolated per `POS 2 Outlet`: never shared across FRCs and never reads from or writes to ERPNext (`Item Price`, `Price List`, `Sales Order`) or `POS 2 Outlet.hq_price_list`.
- Zero new npm or Python dependencies; reuse existing ROPI POS 2 components and `material-symbols-rounded-subset.ttf` icons (`sell`, `check_circle`, `refresh`, `add`, `delete`, `close`).
- All API endpoints require `require_outlet_access(outlet, min_role=ROLE_MANAGER)` for price list management; Cashiers only consume effective prices via `cashier.get_catalog` / `preview_checkout` / `submit_order`.
- Run Frappe tests sequentially inside `frappe16-backend-1` (`bench --site erp.localhost run-tests ...`) and restart `frappe16-backend-1` (gunicorn `--preload`) after Python changes before live HTTP verification.
- Run Vitest with `--maxWorkers=4` via `npm.cmd` in `D:\ropi-pos-2\POS`.
- Do NOT commit or push without explicit user authorization.

## Review Focus

1. **Cross-outlet target injection:** Sending a Product or Package ID from Outlet B inside Outlet A's `save_price_list` payload must be rejected with `ValidationError` (never leak or link cross-outlet records). Covered in Task 1 & Task 2.
2. **Stale/deleted/deactivated active pointer:** Deactivating (`is_active = 0`) or deleting a Price List currently pointed to by `POS 2 Outlet.active_price_list` must atomically reset `active_price_list` to `None`, and Cashier must fail safe to base prices if a stale pointer ever exists. Covered in Task 1 & Task 2.
3. **Zero price vs blank (fallback):** Entering `0` in the bulk price editor must save a `0` override (free item), while leaving the input empty/clearing it must omit the row so the item falls back to its base price. Covered in Task 2 & Task 3.
4. **Hard-deleting a product/package referenced only in a Price List:** `delete_product` / `delete_package` must clean up orphan `POS 2 Price List Item` rows before deleting an otherwise unreferenced product/package so unused items are not stuck. Covered in Task 2.
5. **Package extra option pricing with Price List override:** When a Package has an override `base_price` in the active Price List AND a chosen option with `extra_price`, checkout must compute `override_base_price + extra_price`, not lose `extra_price`. Covered in Task 2.

---

### Task 1: DocTypes, Outlet Pointer, Row-Level Security & Training Reset

**Files:**
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_price_list_item/__init__.py`
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_price_list_item/pos_2_price_list_item.json`
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_price_list_item/pos_2_price_list_item.py`
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_price_list/__init__.py`
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_price_list/pos_2_price_list.json`
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_price_list/pos_2_price_list.py`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_outlet/pos_2_outlet.json`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_outlet/pos_2_outlet.py`
- Modify: `ropi_pos_2/hooks.py`
- Modify: `ropi_pos_2/security.py`
- Modify: `ropi_pos_2/api/admin.py`
- Modify: `ropi_pos_2/ropi_pos_2/tests/test_security.py`
- Create: `ropi_pos_2/ropi_pos_2/tests/test_price_lists.py`

**Interfaces:**
- Produces:
  - DocType `POS 2 Price List` (`outlet`, `price_list_name`, `notes`, `is_active`, `items`)
  - Child DocType `POS 2 Price List Item` (`item_type` in `("Product", "Package")`, `product`, `package`, `price`)
  - Field `POS 2 Outlet.active_price_list` (Link → `POS 2 Price List`, optional)

- [ ] **Step 1: Create `POS 2 Price List Item` and `POS 2 Price List` DocType files + add `active_price_list` to `POS 2 Outlet`**

Create child table `POS 2 Price List Item` (`istable: 1`, `module: "Ropi POS 2"`) with fields `item_type` (`Select`: `Product\nPackage`, reqd), `product` (`Link` → `POS 2 Product`), `package` (`Link` → `POS 2 Package`), `price` (`Currency`, reqd).

Create parent DocType `POS 2 Price List` (`autoname: "hash"`, `module: "Ropi POS 2"`, permissions matching `POS 2 Package`: System Manager / POS 2 Admin / POS 2 Manager CRUD, POS 2 Cashier read) with fields `outlet` (`Link` → `POS 2 Outlet`, reqd, `in_standard_filter: 1`, `search_index: 1`), `price_list_name` (`Data`, reqd, `in_list_view: 1`), `notes` (`Small Text`), `is_active` (`Check`, default `"1"`), `items` (`Table` → `POS 2 Price List Item`).

Implement `POS2PriceList(Document)` in `pos_2_price_list.py`:
- `validate()`:
  - Require `outlet` and trimmed `price_list_name`.
  - Reject case-insensitive duplicate `price_list_name` within the same `outlet`.
  - Validate each row in `self.items`: `item_type` in `("Product", "Package")`, target exists and has `outlet == self.outlet`, clear the unused link field, reject duplicate `(item_type, target_id)` within `self.items`, reject `price < 0`.
- `on_update()`:
  - If `not cint(self.is_active)` and `frappe.db.get_value("POS 2 Outlet", self.outlet, "active_price_list") == self.name`, clear `active_price_list` to `None`.
- `on_trash()`:
  - If `frappe.db.get_value("POS 2 Outlet", self.outlet, "active_price_list") == self.name`, clear `active_price_list` to `None`.

Add optional field `active_price_list` (`Link` → `POS 2 Price List`, label `"Active Selling Price List"`) to `pos_2_outlet.json` and add `_validate_active_price_list()` in `pos_2_outlet.py` (when set, verify the `POS 2 Price List` exists, has `outlet == self.name`, and `is_active == 1`).

- [ ] **Step 2: Register `POS 2 Price List` in `hooks.py`, `security.py`, `api/admin.py`, and `test_security.py`**

- Add `"POS 2 Price List"` to `_POS2_SCOPED_DOCTYPES` in `ropi_pos_2/hooks.py`, `OUTLET_SCOPED_DOCTYPES` in `ropi_pos_2/security.py`, and `EXPECTED_SCOPED_DOCTYPES` in `ropi_pos_2/ropi_pos_2/tests/test_security.py`.
- Add `"POS 2 Price List"` to `CATALOG_RESET_DOCTYPES` (before `"POS 2 Package"` and `"POS 2 Product"`) in `ropi_pos_2/api/admin.py`, and clear `active_price_list = None` on the training outlet inside `reset_training_outlet` before deleting catalog records.

- [ ] **Step 3: Run `bench --site erp.localhost migrate` to sync new DocTypes and schema**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost migrate`
Expected: Migration completes without errors and creates `tabPOS 2 Price List`, `tabPOS 2 Price List Item`, and `tabPOS 2 Outlet.active_price_list`.

- [ ] **Step 4: Write DocType & security tests in `test_price_lists.py` and run `test_security` + `test_price_lists`**

In `ropi_pos_2/ropi_pos_2/tests/test_price_lists.py`, add tests covering:
- `test_doctype_validation_uniqueness_negative_price_and_cross_outlet_rejection` (case-insensitive duplicate name rejected, negative price rejected, duplicate target row rejected, Product/Package from Outlet B rejected in Outlet A's price list, Outlet A cannot point `active_price_list` to Outlet B's price list).
- `test_deactivating_or_deleting_active_price_list_clears_outlet_pointer` (both `is_active = 0` and `doc.delete()` reset `POS 2 Outlet.active_price_list` to `None`).

Run:
`docker exec frappe16-backend-1 bash -lc "bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_price_lists && bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_security"`
Expected: `test_price_lists` passes (`OK`), and `test_security` passes (except any known pre-existing Frappe v16 whitelist quirk if applicable — verify `test_outlet_scoped_doctypes_registered` passes).

---

### Task 2: Price List APIs (`api/catalog.py`) & Cashier Pricing Integration (`api/cashier.py`)

**Files:**
- Modify: `ropi_pos_2/api/catalog.py`
- Modify: `ropi_pos_2/api/cashier.py`
- Modify: `ropi_pos_2/ropi_pos_2/tests/test_price_lists.py`

**Interfaces:**
- Consumes: Task 1 DocTypes (`POS 2 Price List`, `POS 2 Price List Item`, `POS 2 Outlet.active_price_list`).
- Produces:
  - `ropi_pos_2.api.catalog.list_price_lists(outlet: str, include_inactive: int = 0) -> dict`
  - `ropi_pos_2.api.catalog.get_price_list(outlet: str, name: str) -> dict`
  - `ropi_pos_2.api.catalog.save_price_list(outlet: str, data: dict | str) -> dict`
  - `ropi_pos_2.api.catalog.set_active_price_list(outlet: str, price_list: str | None = None) -> dict`
  - `ropi_pos_2.api.catalog.delete_price_list(outlet: str, name: str) -> dict`
  - `ropi_pos_2.api.cashier.get_catalog(outlet: str)` now includes `"active_price_list": {"name": str, "price_list_name": str} | None` and effective overridden `price` / `base_price`.
  - `ropi_pos_2.api.cashier.preview_checkout` & `submit_order` compute Product & Package prices using the active Price List overrides with base-price fallback.

- [ ] **Step 1: Write failing API & Cashier integration tests in `test_price_lists.py`**

Add tests in `ropi_pos_2/ropi_pos_2/tests/test_price_lists.py`:
- `test_price_list_crud_shortcut_switch_and_rbac`: Manager creates price list with Product (`price=15000`), Package (`price=28000`), and zero-price free item (`price=0`), verifies `list_price_lists` (`item_count`, `is_current`), `get_price_list`, `set_active_price_list` (activate & reset to `None`), `save_price_list(..., activate=1)`, `delete_price_list` (clears active pointer), and Cashier role receives `PermissionError`.
- `test_cashier_catalog_preview_and_submit_order_use_active_price_list_with_fallback_and_isolation`:
  - Outlet A has Product P1 (base `12000`), Product P2 (base `10000`, unlisted in PL), Package PKG1 (base `25000` + option extra `2000`). Outlet B has Product PB1 (base `14000`).
  - Before activating: `get_catalog(A)` returns `active_price_list=None`, P1=`12000`, P2=`10000`, PKG1=`25000`.
  - Activate PL1 on Outlet A (P1=`15000`, PKG1=`30000`):
    - `get_catalog(A)` returns `active_price_list={"name": pl1["name"], "price_list_name": "Harga Weekend"}`, P1=`15000`, P2=`10000` (fallback), PKG1=`30000`.
    - `preview_checkout(A)` & `submit_order(A)` charge P1=`15000`, P2=`10000`, PKG1=`32000` (`30000 + 2000` extra option).
    - `get_catalog(B)` is completely untouched (`active_price_list=None`, PB1=`14000`).
  - Switch to PL2 (P1=`18000`) -> `get_catalog(A)` immediately shows P1=`18000`, PKG1=`25000` (fallback).
  - Reset via `set_active_price_list(A, None)` -> restores base prices.
  - Stale pointer resilience: if `POS 2 Outlet.active_price_list` points to an inactive/missing record in DB, `get_catalog` & `preview_checkout` safely fall back to base prices without crashing.
- `test_delete_product_and_package_cleans_orphan_price_list_items`: hard-deleting an unreferenced product or package removes its `POS 2 Price List Item` row cleanly without blocking deletion.
- `test_reset_training_outlet_clears_price_lists`: `admin.reset_training_outlet` removes `POS 2 Price List` rows and clears `active_price_list`.

- [ ] **Step 2: Run `test_price_lists` to verify new tests fail**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_price_lists`
Expected: FAIL (`AttributeError: module 'ropi_pos_2.api.catalog' has no attribute 'list_price_lists'`).

- [ ] **Step 3: Implement Price List endpoints & orphan cleanup in `ropi_pos_2/api/catalog.py`**

Add to `ropi_pos_2/api/catalog.py`:
- Helper `_get_outlet_active_price_list_meta(outlet: str) -> dict | None`: reads `POS 2 Outlet.active_price_list`, verifies it exists, belongs to `outlet`, and `is_active == 1`, returning `{"name": ..., "price_list_name": ...}` or `None`.
- `list_price_lists(outlet: str, include_inactive: int = 0) -> dict`
- `get_price_list(outlet: str, name: str) -> dict`
- `save_price_list(outlet: str, data: dict | str) -> dict` (normalizes `items` skipping rows with `price in (None, "")`, preserves `price == 0`, validates & saves `POS 2 Price List`, handles `activate` flag and deactivation fallback)
- `set_active_price_list(outlet: str, price_list: str | None = None) -> dict`
- `delete_price_list(outlet: str, name: str) -> dict`
- In `delete_product` and `delete_package`: before calling `delete_or_archive`, if no blocking reference exists (or inside a small helper called right before `delete_or_archive` only when none of the `reference_checks` match), delete matching `POS 2 Price List Item` rows (`item_type="Product", product=clean_name` or `item_type="Package", package=clean_name`).

- [ ] **Step 4: Implement shared override resolver in `ropi_pos_2/api/cashier.py`**

Add `_load_active_price_list_overrides(outlet_doc) -> tuple[dict | None, dict[str, Decimal], dict[str, Decimal]]` in `ropi_pos_2/api/cashier.py`:
- If `not getattr(outlet_doc, "active_price_list", None)`: return `(None, {}, {})`.
- Look up `POS 2 Price List` (`name`, `outlet`, `price_list_name`, `is_active`); if missing, mismatched `outlet`, or `not cint(is_active)`, return `(None, {}, {})`.
- Fetch `POS 2 Price List Item` rows for `parent=pl.name` and populate `product_prices` & `package_prices` as `Decimal`.
- Wire into:
  - `get_catalog`: pass overrides to apply on `products` (`price`) & `packages` (`base_price`), and add `"active_price_list": active_meta` to the response dict.
  - `_calculate_checkout` -> `_price_checkout_lines` & `_build_package_line`: pass `product_prices` and `package_prices` so `unit_price` uses `product_prices.get(prod.name, _to_decimal(prod.price))` and `package_prices.get(pkg.name, _to_decimal(pkg.base_price)) + extra_price`.

- [ ] **Step 5: Run backend test suites to verify everything passes**

Run:
`docker exec frappe16-backend-1 bash -lc "bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_price_lists && bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_catalog_api && bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_cashier_api"`
Expected: All tests pass (`OK`).

---

### Task 3: Frontend Route, Navigation, i18n & `CatalogPriceListsPage.vue`

**Files:**
- Modify: `POS/src/router/index.js`
- Modify: `POS/src/components/layout/AppShell.vue`
- Modify: `POS/src/utils/i18n.js`
- Create: `POS/src/pages/CatalogPriceListsPage.vue`
- Modify: `POS/src/__tests__/appShell.test.js`
- Create: `POS/src/__tests__/catalogPriceListsPage.test.js`

**Interfaces:**
- Consumes: Task 2 endpoints `list_price_lists`, `get_price_list`, `save_price_list`, `set_active_price_list`, `delete_price_list`, plus existing `list_products(outlet, show_in_pos=1)` and `list_packages(outlet)`.
- Produces: Route `/catalog/price-lists` (`CatalogPriceLists`) under `Katalog` sidebar group and standalone page component `CatalogPriceListsPage.vue`.

- [ ] **Step 1: Write failing frontend tests (`catalogPriceListsPage.test.js` and updated `appShell.test.js`)**

- Update `POS/src/__tests__/appShell.test.js` to expect `/catalog/price-lists` in the `Katalog` submenu right after `/catalog/products`.
- Create `POS/src/__tests__/catalogPriceListsPage.test.js` verifying:
  1. Loads `list_price_lists`, displays active status banner (Harga Dasar or active custom list), and 1-click **`Pakai`** button calls `set_active_price_list` with `{ outlet, price_list }` while **`Kembali ke Harga Dasar`** calls `set_active_price_list` with `{ outlet, price_list: "" }`.
  2. Creating a price list loads POS products (`show_in_pos: 1`) + packages, allows setting custom prices (including `0`) while leaving other rows blank (fallback), only submits overridden rows in `items`, and supports **`Simpan & Pakai`** (`activate: 1`).
  3. Selecting **"Salin harga dari"** pre-fills override inputs from `get_price_list` of the chosen source price list.
  4. Clicking a row opens edit sheet populated via `get_price_list`; clicking **Hapus** confirms via `ConfirmDialog` and calls `delete_price_list`.

- [ ] **Step 2: Run Vitest on the new & updated test files to confirm failure**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/appShell.test.js src/__tests__/catalogPriceListsPage.test.js` (in `D:\ropi-pos-2\POS`)
Expected: FAIL (`CatalogPriceListsPage.vue` does not exist, `/catalog/price-lists` missing from sidebar).

- [ ] **Step 3: Wire route, sidebar icon, and Indonesian i18n keys**

- `POS/src/router/index.js`: import `CatalogPriceListsPage` and add `/catalog/price-lists` (`name: "CatalogPriceLists"`, `roles: MANAGER_ADMIN`, `title: "Daftar Harga Jual"`, `group: "MANAJEMEN"`, `parent: "Katalog"`) right after `CatalogProducts`.
- `POS/src/components/layout/AppShell.vue`: add `CatalogPriceLists: "sell"` to `ROUTE_ICONS`.
- `POS/src/utils/i18n.js`: add `priceLists.*` keys and `cashier.activePriceListBadge` (`"Price List: {name}"`).

- [ ] **Step 4: Build `POS/src/pages/CatalogPriceListsPage.vue`**

Implement using existing ROPI POS 2 components (`PageHeader`, `NoticeBanner`, `EmptyState`, `FilterBar`, `DataTable`, `StatusBadge`, `FormPageSheet`, `IndonesianNumberInput`, `ConfirmDialog`):
- Top active-price-list status card showing current active price list (`Harga Dasar (Default)` or active custom name) + 1-click **`Kembali ke Harga Dasar`** button when custom is active.
- `FilterBar` with search + `Tampilkan nonaktif` filter + refresh button.
- `DataTable` with clickable rows (opens edit `FormPageSheet`), columns `Nama Price List`, `Item Diatur`, `Catatan`, `Status`, and a compact 1-click **`Pakai`** shortcut button (`@click.stop`) on active non-current rows.
- `FormPageSheet` (wide sheet) for Create / Edit:
  - Header fields: `Nama Price List`, `Catatan`, checkbox `Aktif`, and (on create when existing lists exist) dropdown `Salin harga dari`.
  - Bulk Price Editor: filter tabs (`Semua`, `Produk Kasir`, `Paket / Combo`), inline search box, counter of customized items, and rows showing Item Name + type badge + category, read-only **Harga Dasar**, `IndonesianNumberInput` for custom price (blank = fallback, placeholder `Ikut harga dasar`), and per-row reset button (`close`) when set.
  - Footer: `Hapus` (edit mode), `Batal`, `Simpan`, and `Simpan & Pakai` (when `form.is_active` and not already active).

- [ ] **Step 5: Run Vitest on `appShell.test.js` and `catalogPriceListsPage.test.js`**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/appShell.test.js src/__tests__/catalogPriceListsPage.test.js`
Expected: PASS.

---

### Task 4: Cashier Active Price List Badge, Full Verification & Live Deployment

**Files:**
- Modify: `POS/src/pages/CashierPage.vue`
- Modify: `POS/src/__tests__/cashierPage.test.js`
- Modify: `PROJECT_STATE.md`

**Interfaces:**
- Consumes: `get_catalog` response field `active_price_list` (`{ name, price_list_name } | null`) from Task 2.
- Produces: Read-only active Price List pill (`[data-cashier-price-list-badge]`) in `CashierPage.vue`.

- [ ] **Step 1: Write failing Cashier badge test in `POS/src/__tests__/cashierPage.test.js`**

Add a test verifying:
- When `get_catalog` returns `active_price_list: { name: "PL-1", price_list_name: "Harga Akhir Pekan" }`, `[data-cashier-price-list-badge]` is rendered and contains `"Harga Akhir Pekan"`.
- When `get_catalog` returns `active_price_list: null`, `[data-cashier-price-list-badge]` is not rendered.

- [ ] **Step 2: Run `cashierPage.test.js` to confirm failure**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/cashierPage.test.js`
Expected: FAIL (`[data-cashier-price-list-badge]` not found).

- [ ] **Step 3: Add read-only active price list badge in `POS/src/pages/CashierPage.vue`**

- Track `activePriceList = ref(null)` updated from `res?.active_price_list ?? null` inside `loadCatalog()` (and reset when outlet changes / becomes empty).
- Render a compact read-only pill (`data-cashier-price-list-badge`) in the catalog toolbar area when `activePriceList?.price_list_name` is set, showing `<span class="ms">sell</span>` + `t("cashier.activePriceListBadge", { name: activePriceList.price_list_name })`.

- [ ] **Step 4: Run full frontend test suite + production Vite build**

Run: `npm.cmd run test:run -- --maxWorkers=4; if ($LASTEXITCODE -eq 0) { npm.cmd run build }` (in `D:\ropi-pos-2\POS`)
Expected: All Vitest files pass and `vite build` emits updated bundle into `ropi_pos_2/public/pos/`.

- [ ] **Step 5: Restart backend gunicorn workers, clear cache, and verify live local + tunnel endpoints**

Run:
1. `docker restart frappe16-backend-1 frappe16-queue-short-1 frappe16-queue-long-1`
2. `docker exec frappe16-backend-1 bench --site erp.localhost clear-cache`
3. Verify HTTP `200` on `http://127.0.0.1:8080/ropi-pos-2` and `https://radiation-mistakes-dakota-profit.z1.trycloudflare.com/ropi-pos-2` with the new bundle hash, and call live `ropi_pos_2.api.catalog.list_price_lists?outlet=CUST-260161` via authenticated HTTP to confirm `200 OK`.
4. Update `PROJECT_STATE.md` (keeping it under 80 lines).
