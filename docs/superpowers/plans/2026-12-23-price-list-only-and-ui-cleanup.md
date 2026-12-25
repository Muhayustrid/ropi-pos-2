# Price-List-Only Cashier Pricing, Daftar Harga Jual UI Polish & Sort-Order Removal — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Switch Cashier pricing to a strict Price-List-Only model (hiding unpriced items in Cashier, removing base-price inputs on Products/Packages), replace `Harga Dasar` with `Harga Sebelumnya` and polish the `Daftar Harga Jual` UI, and remove `Urutan` (`sort_order`) fields from all remaining UI pages.

**Architecture:** Retain legacy DB columns (`POS 2 Product.price`, `POS 2 Package.base_price`, `sort_order`) as non-destructive defaults (`0`) while enforcing `POS 2 Outlet.active_price_list` as the sole Cashier pricing source in `api/cashier.py` and surfacing read-only `active_price` on `list_products` / `list_packages` plus `reference_price_list` on `list_price_lists` in `api/catalog.py`. Frontend pages remove base-price and `Urutan` inputs, render `Harga Sebelumnya` from active/saved Price List prices, fix layout/spacing/double-scroll issues in `CatalogPriceListsPage.vue`, and show clear empty-state guidance in `CashierPage.vue`.

**Tech Stack:** Python / Frappe v16 (`ropi_pos_2`), Vue 3 + Vite + Vitest (`POS/`), MariaDB in Docker (`frappe16-backend-1`, site `erp.localhost`).

**Spec:** `docs/superpowers/specs/2026-12-23-price-list-only-and-ui-cleanup-design.md`

## Global Constraints

- Zero ERPNext core modifications; `POS 2 Price List` stays 100% isolated per outlet.
- No destructive DB schema migrations (`price`, `base_price`, `sort_order` remain in DocType JSONs with default `0`).
- Explicit `price = 0` in a Price List is a valid Cashier price (`Rp 0`); blank/omitted item means unpriced (hidden in Cashier and rejected at checkout).
- Preserve `allow_negative_stock` behavior unchanged across `api/cashier.py`, `api/inventory.py`, `CashierPage.vue`, `CashierCartPanel.vue`, and `InventoryEntriesPage.vue`.
- Run Frappe `bench run-tests` sequentially; run Vitest via `npm.cmd run test:run -- --maxWorkers=4` in `D:\ropi-pos-2\POS`.
- After Python changes, restart `frappe16-backend-1 frappe16-queue-short-1 frappe16-queue-long-1` and run `bench --site erp.localhost clear-cache` before live HTTP/browser checks.
- Do NOT run `git commit` or `git push` without explicit user authorization.

## Review Focus

1. **Explicit `0` vs blank price:** `price = 0` in the active Price List must display `Rp 0` in Cashier and `active_price = 0` (not `"-"`) in Products/Packages, whereas an omitted item must be hidden in Cashier and render `"-"` in Products/Packages (pinned in Task 1 & Task 3).
2. **Stale or deactivated `active_price_list` pointer:** pointing `POS 2 Outlet.active_price_list` to a missing/inactive record must fail closed (`products: []`, `packages: []`, checkout rejected) with zero fallback to legacy DB `price` (pinned in Task 1).
3. **`Salin harga dari` must not clobber `Harga Sebelumnya`:** selecting a copy source pre-fills editable inputs while keeping the `Harga Sebelumnya` reference column intact (pinned in Task 2).
4. **Saving Products/Packages/Payments/Expense Categories without `price`, `base_price`, or `sort_order`:** must succeed cleanly on both create and edit without validation failures (pinned in Task 1, Task 3, Task 4).
5. **Cashier empty catalog vs empty search:** Cashier must clearly distinguish "no active Price List / no priced items yet" (with Manager/Admin shortcut to `/catalog/price-lists`) from an unmatched search query (pinned in Task 5).

---

### Task 1: Price-List-Only Backend Pricing, Active Price Enrichment & Reference Price List

**Files:**
- Modify: `ropi_pos_2/api/cashier.py:158-217,314-345,607-747`
- Modify: `ropi_pos_2/api/catalog.py:181-226,324-407`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_price_lists.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_cashier_api.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_orders_api.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_inventory_purchasing_doctypes.py`

**Interfaces:**
- Consumes: `_load_active_price_list_overrides(outlet_doc)` in `ropi_pos_2/api/cashier.py`, `_get_outlet_active_price_list_meta(outlet)` in `ropi_pos_2/api/catalog.py`.
- Produces:
  - `cashier.get_catalog(outlet)` returning only priced `products` & `packages` from `active_price_list` (`[]` when no active PL or stale pointer).
  - `cashier.preview_checkout(outlet, payload)` and `cashier.submit_order(outlet, payload)` rejecting checkout with `frappe.ValidationError` when no active PL exists or any cart product/package lacks a row in the active PL (explicit `0` allowed; package option `extra_price` still added).
  - `catalog.list_products(...)` returning each row with `"active_price": float | None`.
  - `catalog.list_packages(...)` returning each row with `"active_price": float | None`.
  - `catalog.list_price_lists(outlet, include_inactive=0)` returning `{"active_price_list": dict | None, "reference_price_list": dict | None, "items": list[dict]}` where each item includes `modified` and `reference_price_list` is `active_price_list` if set else the most recently modified active Price List (`{"name", "price_list_name"}`) or `None`.

- [ ] **Step 1: Update `test_price_lists.py` with failing tests for Price-List-Only rules, `active_price`, and `reference_price_list`**

Update `TestPriceListApiAndCashier.test_cashier_catalog_preview_and_submit_order_use_active_price_list_with_fallback_and_isolation` (rename to `test_cashier_catalog_preview_and_submit_order_require_active_price_list_and_hide_unpriced`) and add assertions covering:
- When `outlet_a` has no active price list: `cashier.get_catalog(outlet_a)` returns `active_price_list is None`, `products == []`, `packages == []`; `preview_checkout` and `submit_order` raise `frappe.ValidationError`; `catalog.list_products` and `catalog.list_packages` return `active_price is None`.
- When `pl1` is activated with `prod_a1 = 15000`, `prod_a_free = 0`, `pkg_a = 30000`, and `prod_a2` omitted:
  - `get_catalog(outlet_a)` returns `prod_a1` (`15000.0`), `prod_a_free` (`0.0`), `pkg_a` (`30000.0`), and omits `prod_a2`.
  - `list_products(outlet_a)` returns `active_price == 15000.0` for `prod_a1`, `0.0` for `prod_a_free`, `None` for `prod_a2`.
  - `list_packages(outlet_a)` returns `active_price == 30000.0` for `pkg_a`.
  - `preview_checkout` & `submit_order` succeed for `prod_a1` + `prod_a_free` + `pkg_a` (including `extra_price = 2000` -> `32000`) and raise `frappe.ValidationError` when `prod_a2` (unpriced) is included.
- Stale `active_price_list = "NON-EXISTENT-PL"` fails closed (`products == []`, `packages == []`, `preview_checkout` raises `frappe.ValidationError`).
- `list_price_lists(outlet_a)` returns `reference_price_list` matching `active_price_list` when active, and falls back to the most recently modified active price list when `active_price_list` is cleared (and `None` on an outlet with zero price lists).
- Creating a product/package via `save_product` / `save_package` without `price` / `base_price` succeeds with `active_price is None`.

- [ ] **Step 2: Run `test_price_lists` to verify it fails**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_price_lists`
Expected: FAIL (currently `get_catalog` falls back to legacy DB prices and `list_products` lacks `active_price`).

- [ ] **Step 3: Implement strict Price-List-Only logic in `ropi_pos_2/api/cashier.py`**

- In `get_catalog(outlet)`:
  - Load `active_price_list, product_prices, package_prices = _load_active_price_list_overrides(outlet_doc)`.
  - If `active_price_list is None`: set `products = []` and `packages = []`.
  - Otherwise filter fetched `products` to `row["name"] in product_prices` setting `row["price"] = float(product_prices[row["name"]])`, and filter fetched `packages` to `row["name"] in package_prices` setting `row["base_price"] = float(package_prices[row["name"]])`.
- In `_calculate_checkout(...)` and `_price_checkout_lines(...)`:
  - Require `active_price_list` from `_load_active_price_list_overrides(outlet_doc)`; if `None`, throw `frappe.ValidationError("Belum ada Price List aktif di Kasir. Aktifkan salah satu di Katalog → Daftar Harga Jual.")`.
  - In `_price_checkout_lines(...)`:
    - For product rows: look up `unit_price = prod_overrides.get(prod.name)`; if `unit_price is None`, throw `frappe.ValidationError(f"Produk '{prod.product_name}' belum memiliki harga di Price List aktif.")`.
    - For package rows: look up `pkg_price = pkg_overrides.get(pkg.name)`; if `pkg_price is None`, throw `frappe.ValidationError(f"Paket '{pkg.package_name}' belum memiliki harga di Price List aktif.")`. Pass `pkg_price` into `_build_package_line`.

- [ ] **Step 4: Enrich `list_products`, `list_packages`, and `list_price_lists` in `ropi_pos_2/api/catalog.py`**

- Add helper `_load_outlet_active_prices(outlet: str) -> tuple[dict[str, float], dict[str, float]]` using `_get_outlet_active_price_list_meta(outlet)` and a single `POS 2 Price List Item` batch query.
- In `list_products(...)`: attach `row["active_price"] = active_product_prices.get(row["name"])` (returns `float` or `None`, preserving `0.0`).
- In `list_packages(...)`: attach `row["active_price"] = active_package_prices.get(row["name"])` (returns `float` or `None`, preserving `0.0`).
- In `list_price_lists(...)`: add `"modified"` to `PRICE_LIST_FIELDS` and compute `reference_price_list`:
  - If `active_meta`: `reference_price_list = active_meta`.
  - Else query the single most recently modified active `POS 2 Price List` for `clean_outlet` (`order_by="modified desc, creation desc"`, `limit=1`) -> `{"name": ..., "price_list_name": ...}` or `None`.
  - Return `{"active_price_list": active_meta, "reference_price_list": reference_price_list, "items": items}`.

- [ ] **Step 5: Update existing Cashier/Order/Stock integration test fixtures to activate a Price List**

Add a small shared helper `activate_outlet_price_list(outlet, products=None, packages=None, name="Harga Tes")` in `ropi_pos_2/ropi_pos_2/tests/test_master_helpers.py` and call it in setup of:
- `ropi_pos_2/ropi_pos_2/tests/test_cashier_api.py`
- `ropi_pos_2/ropi_pos_2/tests/test_orders_api.py`
- `ropi_pos_2/ropi_pos_2/tests/test_inventory_purchasing_doctypes.py`

- [ ] **Step 6: Run backend test suites sequentially and verify they pass**

Run sequentially:
1. `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_price_lists`
2. `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_cashier_api`
3. `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_orders_api`
4. `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_inventory_purchasing_doctypes`

Expected: `test_price_lists` 100% PASS; `test_orders_api` & `test_inventory_purchasing_doctypes` 100% PASS; `test_cashier_api` passes all except the pre-existing Frappe v16 `'QUERY'` whitelist quirk.

---

### Task 2: Redesign `CatalogPriceListsPage.vue` — Remove "Harga Dasar", Add "Harga Sebelumnya" & Polish UI

**Files:**
- Modify: `POS/src/utils/i18n.js:185-242`
- Modify: `POS/src/pages/CatalogPriceListsPage.vue`
- Test: `POS/src/__tests__/catalogPriceListsPage.test.js`

**Interfaces:**
- Consumes: `ropi_pos_2.api.catalog.list_price_lists` returning `{ active_price_list, reference_price_list, items }`, `get_price_list`, `save_price_list`, `set_active_price_list`, `delete_price_list`.
- Produces: Polished `CatalogPriceListsPage.vue` with zero "Harga Dasar" text, clean single-badge active banner, `Status` badges (`Dipakai di Kasir` vs `Tersimpan`), aligned `Aktifkan di Kasir` checkbox, `Harga Sebelumnya` column, single-scroll editor table, and aligned clear buttons.

- [ ] **Step 1: Update `POS/src/__tests__/catalogPriceListsPage.test.js` with failing assertions**

Update & expand tests to assert:
- Page never contains `"Harga Dasar"`.
- When `active_price_list` is null, banner displays `"Belum Ada Price List Aktif"` and badge `"Belum Aktif"` (not duplicated), and table status displays `"Tersimpan"` (not `"Aktif"`).
- No `Filter` button / `[data-filter-inactive]` checkbox exists on the page.
- Clicking `Nonaktifkan` (`[data-deactivate-price-list]`) calls `set_active_price_list` with `price_list: ""` and updates banner to `"Belum Ada Price List Aktif"`.
- Opening Create dialog when `active_price_list` (or `reference_price_list`) exists loads its items into the `Harga Sebelumnya` column (`[data-pl-prev-price="Product:PROD-1"]` shows `"Rp 15.000"`, unpriced item shows `"-"`), and choosing `Salin harga dari` fills inputs WITHOUT overwriting `Harga Sebelumnya`.
- Opening Edit dialog on a non-active PL shows active PL prices in `Harga Sebelumnya`; opening Edit dialog on the currently active PL snapshots its loaded saved prices in `Harga Sebelumnya` even after the user edits the input value.
- Editor table header shows `"Harga Sebelumnya"` and `"Harga Jual (Rp)"` (never `"Harga Dasar"`).

- [ ] **Step 2: Run `catalogPriceListsPage.test.js` to verify it fails**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/catalogPriceListsPage.test.js` (workdir `D:\ropi-pos-2\POS`)
Expected: FAIL.

- [ ] **Step 3: Update `priceLists.*` i18n copy in `POS/src/utils/i18n.js`**

Replace all `Harga Dasar` strings:
- `priceLists.noActiveTitle`: `"Belum Ada Price List Aktif"`
- `priceLists.noActiveBadge`: `"Belum Aktif"`
- `priceLists.noActiveDesc`: `"Kasir belum menampilkan produk sebelum Anda mengaktifkan salah satu Price List."`
- `priceLists.customPriceDesc`: `"Hanya produk dan paket yang diisi harganya pada price list ini yang tampil di Kasir."`
- `priceLists.deactivateNow`: `"Nonaktifkan"`
- `priceLists.deactivatedDone`: `"Price list di Kasir dinonaktifkan. Produk sementara tidak tampil di Kasir."`
- `priceLists.statusSaved`: `"Tersimpan"`
- `priceLists.itemCountText`: `"{count} item berharga"`
- `priceLists.copyFromEmpty`: `"Mulai kosong (isi dari awal)"`
- `priceLists.editorHint`: `"Kosongkan kolom harga jika item belum ingin ditampilkan di Kasir."`
- `priceLists.overrideSummary`: `"{custom} dari {total} item sudah diberi harga"`
- `priceLists.colPrevPrice`: `"Harga Sebelumnya"`
- `priceLists.colCustomPrice`: `"Harga Jual (Rp)"`
- `priceLists.pricePlaceholder`: `"Belum diatur"`
- `priceLists.deleteConfirmBody`: `'Price list "{name}" akan dihapus permanen. Jika sedang aktif, Kasir tidak akan menampilkan produk sampai Anda mengaktifkan Price List lain.'`

- [ ] **Step 4: Implement UI polish & `Harga Sebelumnya` logic in `POS/src/pages/CatalogPriceListsPage.vue`**

1. **Active Banner:** single `StatusBadge` (`Dipakai di Kasir` green when active, `Belum Aktif` neutral when null), clean description, `[data-deactivate-price-list]` button (`Nonaktifkan`) when active.
2. **Search Toolbar:** replace `FilterBar` with a clean single-row search bar (`input[type="search"]` + icon + refresh button), removing `filterOpen` and `includeInactive`.
3. **List Table:** balanced column widths (`price_list_name`: flex, `item_count`: `150px`, `notes`: flex, `status`: `150px`, `shortcut`: `140px text-right`), `StatusBadge` shows `Dipakai di Kasir` (`success`) vs `Tersimpan` (`neutral`).
4. **Checkbox layout:** style `.checkbox-control.active-check` with `display: inline-flex; align-items: center; gap: 8px; height: 40px; white-space: nowrap; font-size: 13.5px; font-weight: 500; color: #0f172a; cursor: pointer;` and `input[type="checkbox"] { margin: 0; width: 16px; height: 16px; flex-shrink: 0; }`.
5. **`Harga Sebelumnya` state (`previousPrices` reactive map):**
   - Track `referencePriceList` ref from `list_price_lists` response (`res?.reference_price_list || res?.active_price_list || null`).
   - Add helper `loadPriceMap(outlet, priceListName)` calling `get_price_list` and returning `{ "Product:<id>": number, "Package:<id>": number }`.
   - In `openCreateDialog()`: if `referencePriceList.value?.name`, fetch its price map in parallel with `loadEditorCatalog(outlet)` and store in `previousPrices`; otherwise clear `previousPrices`.
   - In `openEditDialog(row)`:
     - Fetch `loadEditorCatalog(outlet)` and `get_price_list(outlet, row.name)`.
     - If another PL is currently active (`activePriceList.value?.name && activePriceList.value.name !== row.name`), also fetch `activePriceList.value.name` into `previousPrices`.
     - Otherwise snapshot `detail?.items` into `previousPrices` (before user edits).
   - Render `previousPrices[entry.key] !== undefined ? formatRupiah(previousPrices[entry.key]) : "-"` in `<td data-pl-prev-price="...">`.
   - `handleCopyFromSource()` updates ONLY `priceOverrides`, leaving `previousPrices` untouched.
6. **Editor Table Layout (remove double-scroll & align right column):**
   - Remove `max-height: 420px; overflow: auto;` from `.editor-table-wrap` (keep `overflow-x: auto;`).
   - Set column widths: `Harga Sebelumnya` `150px` right-aligned; `Harga Jual (Rp)` `220px` right-aligned (`padding-right: 44px` on `th.price-col-header` so header text aligns directly above the right edge of the input box).
   - Wrap clear button in a fixed `width: 28px; height: 28px; flex-shrink: 0;` slot (`visibility: hidden` when `!hasOverride(entry.key)`) so all numeric inputs align vertically across every row.

- [ ] **Step 5: Run `catalogPriceListsPage.test.js` to verify it passes**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/catalogPriceListsPage.test.js`
Expected: PASS.

---

### Task 3: Remove Base-Price & `Urutan` Inputs from `CatalogProductsPage.vue` and `CatalogPackagesPage.vue`

**Files:**
- Modify: `POS/src/utils/i18n.js`
- Modify: `POS/src/pages/CatalogProductsPage.vue`
- Modify: `POS/src/pages/CatalogPackagesPage.vue`
- Test: `POS/src/__tests__/catalogMasterPages.test.js`

**Interfaces:**
- Consumes: `active_price` (`number | null | undefined`) returned on each product from `list_products` and each package from `list_packages`.
- Produces: Clean Product (`Produk & HPP`) and Package (`Paket / Combo`) pages with zero editable base-price inputs, zero `Urutan` inputs, and read-only `Harga Jual` / `Margin` columns reflecting the active Price List (`Rp 0` when `0`, `"-"` when `null`/`undefined`).

- [ ] **Step 1: Update `POS/src/__tests__/catalogMasterPages.test.js` with failing assertions**

Update & expand tests for `CatalogProductsPage` and `CatalogPackagesPage`:
- `CatalogProductsPage`:
  - Form does NOT render `[data-product-price]`, `[data-margin-preview]`, or any `"Urutan"` label/input.
  - Table displays `Harga Jual` from `row.active_price` (e.g. `Rp 15.000`, `Rp 0` for explicit `0`, `"-"` when `active_price: null`) and `Margin` computed from `active_price - hpp` (or `"-"` when `active_price: null`).
  - Creating a product submits cleanly without requiring `price` or `sort_order`.
- `CatalogPackagesPage`:
  - Form does NOT render `[data-package-price]` or any `"Urutan"` label/input in option groups.
  - Table header displays `"Harga Jual"` (not `"Harga Dasar"`) and renders `row.active_price` (`Rp 25.000` or `"-"` when `null`).
  - Creating a package submits cleanly without requiring `base_price` or group `sort_order`.

- [ ] **Step 2: Run `catalogMasterPages.test.js` to verify it fails**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/catalogMasterPages.test.js`
Expected: FAIL.

- [ ] **Step 3: Update `CatalogProductsPage.vue`, `CatalogPackagesPage.vue`, and `i18n.js`**

- `POS/src/utils/i18n.js`:
  - Update `"products.title"` / sidebar label to `"Produk & HPP"` (if `nav.products` also says `"Produk, Harga & HPP"`, update it to `"Produk & HPP"` for consistency).
  - Update `"packages.colBasePrice"` to `"Harga Jual"`.
- `POS/src/pages/CatalogProductsPage.vue`:
  - Remove `Harga Jual (Rp)` input (`#prod-price`), `[data-margin-preview]`, `formMargin`, and `Urutan` input (`#prod-sort`) from template & script.
  - Render `#cell-price` using `row.active_price !== null && row.active_price !== undefined ? formatRupiah(row.active_price) : "-"` and `#cell-margin` returning `"-"` when `row.active_price === null || row.active_price === undefined` (else computing `computeMargin(row.active_price, row.hpp)`).
  - In `submitForm()`: omit `price` and `sort_order` (backend defaults them on create and preserves existing values on edit). Remove now-unused `parseCleanInteger` / `formMargin` helpers.
- `POS/src/pages/CatalogPackagesPage.vue`:
  - Remove `Harga Dasar Paket (Rp)` input (`#pkg-price`) and group `Urutan` input (`group.sort_order`).
  - Render `#cell-base_price` using `row.active_price !== null && row.active_price !== undefined ? formatRupiah(row.active_price) : "-"`.
  - In `submitForm()`: omit `base_price` and omit `sort_order` on groups (backend defaults to `0`).

- [ ] **Step 4: Run `catalogMasterPages.test.js` to verify it passes**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/catalogMasterPages.test.js`
Expected: PASS.

---

### Task 4: Remove `Urutan` (`sort_order`) from `CatalogPaymentsPage.vue` and `FinanceExpensesPage.vue`

**Files:**
- Modify: `POS/src/pages/CatalogPaymentsPage.vue`
- Modify: `POS/src/pages/FinanceExpensesPage.vue`
- Test: `POS/src/__tests__/paymentPromoCustomerPages.test.js`
- Test: `POS/src/__tests__/transactionsAndExpensesPages.test.js`

**Interfaces:**
- Consumes: Existing `save_payment_method` and `save_expense_category` endpoints (already accept payloads without `sort_order`).
- Produces: Payment Methods and Expense Categories UI with zero `Urutan` table columns or form inputs.

- [ ] **Step 1: Add failing assertions in `paymentPromoCustomerPages.test.js` and `transactionsAndExpensesPages.test.js`**

- In `paymentPromoCustomerPages.test.js`: assert `CatalogPaymentsPage` table & modal never contain `"Urutan"` and submitting a payment method succeeds without `sort_order` validation.
- In `transactionsAndExpensesPages.test.js`: assert `FinanceExpensesPage` category table & modal never contain `"Urutan"` and submitting an expense category succeeds without `sort_order` validation.

- [ ] **Step 2: Run both test files to verify they fail**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/paymentPromoCustomerPages.test.js src/__tests__/transactionsAndExpensesPages.test.js`
Expected: FAIL.

- [ ] **Step 3: Remove `Urutan` column & input from `CatalogPaymentsPage.vue` and `FinanceExpensesPage.vue`**

- `POS/src/pages/CatalogPaymentsPage.vue`: remove `sort_order` from `columns`, `#cell-sort_order`, `#pm-sort` form input, `form.sort_order`, and `parseCleanInteger` validation (omit `sort_order` in `save_payment_method` payload so existing values are preserved on edit and defaulted to `0` on create).
- `POS/src/pages/FinanceExpensesPage.vue`: remove `sort_order` from `categoryColumns`, `#cell-sort_order`, `#exp-cat-sort` form input, `catForm.sort_order`, and `parseCleanInteger` validation (omit `sort_order` in `save_expense_category` payload).

- [ ] **Step 4: Run both test files to verify they pass**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/paymentPromoCustomerPages.test.js src/__tests__/transactionsAndExpensesPages.test.js`
Expected: PASS.

---

### Task 5: `CashierPage.vue` Unpriced-Item Guard, Empty-State Guidance & End-to-End Verification

**Files:**
- Modify: `POS/src/utils/i18n.js`
- Modify: `POS/src/pages/CashierPage.vue`
- Test: `POS/src/__tests__/cashierPage.test.js`
- Modify: `PROJECT_STATE.md`

**Interfaces:**
- Consumes: `cashier.get_catalog` returning `{ active_price_list, products, packages, ... }`.
- Produces: Defensive Cashier item filter + distinct empty-state messages for "no active Price List", "active Price List has no priced items", and "search returned no matches".

- [ ] **Step 1: Add failing tests in `POS/src/__tests__/cashierPage.test.js`**

Add test cases verifying:
- Products with `price: null` / `undefined` and packages with `base_price: null` / `undefined` are never rendered in Cashier, while `price: 0` IS rendered as `Rp 0`.
- When `active_price_list` is `null` and catalog is empty, Cashier displays `"Belum ada Price List aktif di Kasir"` (and for Manager/Admin renders a button navigating to `/catalog/price-lists`), distinct from search empty state.
- When `active_price_list` is set but `products` & `packages` are empty (and no search query), Cashier displays `"Belum ada produk yang diberi harga pada Price List aktif"`.

- [ ] **Step 2: Run `cashierPage.test.js` to verify it fails**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/cashierPage.test.js`
Expected: FAIL.

- [ ] **Step 3: Implement defensive price guard & empty-state copy in `POS/src/pages/CashierPage.vue` and `POS/src/utils/i18n.js`**

- In `POS/src/utils/i18n.js`:
  - `cashier.noActivePriceList`: `"Belum ada Price List aktif di Kasir. Aktifkan salah satu di Katalog → Daftar Harga Jual."`
  - `cashier.noPricedItems`: `"Belum ada produk atau paket yang diberi harga pada Price List aktif."`
  - `cashier.openPriceListsShortcut`: `"Buka Daftar Harga Jual"`
- In `POS/src/pages/CashierPage.vue`:
  - In `filteredProducts`: reject items where `product.price === null || product.price === undefined || !Number.isFinite(Number(product.price))`.
  - In `filterAndSortPackages`: reject items where `pkg.base_price === null || pkg.base_price === undefined || !Number.isFinite(Number(pkg.base_price))`.
  - In empty state when `!filteredProducts.length && !filteredPackages.length`:
    - If `!searchQuery.trim() && !activePriceList.value`: show `t("cashier.noActivePriceList")` + Manager/Admin button (`@click="navigateShortcut('/catalog/price-lists')"`).
    - Else if `!searchQuery.trim() && !products.value.length && !packages.value.length`: show `t("cashier.noPricedItems")` + Manager/Admin button.
    - Else: keep existing `t("cashier.emptyCatalog")` for search/category mismatch.

- [ ] **Step 4: Run full frontend test suite & Vite production build**

Run: `npm.cmd run test:run -- --maxWorkers=4; if ($LASTEXITCODE -eq 0) { npm.cmd run build }` (workdir `D:\ropi-pos-2\POS`)
Expected: All 22 test files PASS, `vite build` succeeds cleanly.

- [ ] **Step 5: Restart backend workers, clear cache & verify live local/tunnel + headless Chrome E2E**

1. Restart `frappe16-backend-1 frappe16-queue-short-1 frappe16-queue-long-1` and run `bench --site erp.localhost clear-cache`.
2. Verify HTTP `200` on local (`http://127.0.0.1:8080/ropi-pos-2`) and tunnel URL with new bundle hash.
3. Run headless Chrome check on `OUT-DLG`:
   - `Daftar Harga Jual`: confirm zero `"Harga Dasar"` text, single banner badge, clean table status (`Tersimpan`), no filter popover; open edit on `New Year` and confirm checkbox gap > 0, no nested scrollbar on `.editor-table-wrap`, `Harga Sebelumnya` column present, aligned input right edges.
   - `Kasir`: confirm empty state when no PL is active, then activate `New Year` and confirm priced items appear (and unpriced items stay hidden); leave `OUT-DLG` in a clean state.
   - `Produk & HPP`, `Paket / Combo`, `Metode Pembayaran`, `Pengeluaran`: confirm zero `"Urutan"` inputs/columns and `0` JS/console errors.
4. Update `PROJECT_STATE.md` (keeping it under 80 lines).
