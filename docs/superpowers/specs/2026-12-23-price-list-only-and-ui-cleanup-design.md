# Design Spec: Price-List-Only Cashier Pricing, Daftar Harga Jual UI Polish & Sort-Order Removal

**Date:** 2026-12-23  
**Scope:** Multi-outlet FRC selling price architecture, Cashier unpriced-item filtering, `Daftar Harga Jual` UI polish, and UI removal of `sort_order` (`Urutan`) fields.

---

## 1. Objective & Problem Statement

Franchise (FRC) outlets should define their own Cashier selling prices from scratch exclusively via **Daftar Harga Jual** (`POS 2 Price List`), without any "Harga Dasar" (base-price fallback) concept.

Previously:
- Cashier fell back to `POS 2 Product.price` and `POS 2 Package.base_price` whenever no Price List was active or an item was left blank in the active Price List.
- `CatalogProductsPage` and `CatalogPackagesPage` exposed editable base-price inputs (`Harga Jual` / `Harga Dasar Paket`).
- `CatalogPriceListsPage` displayed "Harga Dasar" as the reference column, repeated `Harga Dasar (Default)` twice in the active banner, showed a confusing blue `Aktif` badge for inactive-at-Cashier price lists, had a missing gap and alignment mismatch on the `Aktifkan di Kasir` checkbox, and suffered from double-scrolling and cramped right-column spacing inside the bulk price editor table.
- Four UI pages still exposed `Urutan` (`sort_order`) inputs/columns that clutter outlet operations.

---

## 2. Architecture & Design Decisions

### 2.1 Price-List-Only Pricing Model (No Destructive DB Migrations)

- Retain `POS 2 Product.price`, `POS 2 Package.base_price`, and `sort_order` columns in DocType JSON schemas (default `0`, non-required) to preserve backward compatibility, historical order snapshots, and non-destructive migrations.
- **Single source of Cashier selling prices:** `POS 2 Outlet.active_price_list` pointing to an active `POS 2 Price List` belonging to that outlet.
- **No base-price fallback anywhere in Cashier:**
  - An item has a Cashier selling price **if and only if** the outlet has a valid active `POS 2 Price List` **and** that item has a row in `POS 2 Price List Item`.
  - Explicit `0` (`price = 0`) is a valid selling price (item appears in Cashier at Rp 0).
  - Omitted/blank item has **no price** and must not be sold at Cashier.

### 2.2 Backend API Changes

#### `ropi_pos_2/api/cashier.py`
1. **`_load_active_price_list_overrides(outlet_doc)`**
   - Unchanged lookup semantics: returns `(active_meta, product_prices, package_prices)` for `outlet_doc.active_price_list` (validating existence, `outlet`, and `is_active = 1`).
2. **`get_catalog(outlet)`**
   - If `active_price_list` is `None`: return `products: []` and `packages: []` (still returning `outlet`, `active_price_list: None`, `categories`, `payment_methods`, `active_promos`, `active_shift`).
   - If `active_price_list` is set:
     - Keep only products whose `name` is in `product_price_overrides` and set `row["price"] = float(product_price_overrides[row["name"]])`.
     - Keep only packages whose `name` is in `package_price_overrides` and set `row["base_price"] = float(package_price_overrides[row["name"]])`.
3. **`_resolve_line_items(...)` / `_calculate_checkout(...)` (shared by `preview_checkout` and `submit_order`)**
   - Require `active_price_list` to be present; otherwise throw `frappe.ValidationError("Belum ada Price List aktif di Kasir. Aktifkan salah satu di Katalog → Daftar Harga Jual.")`.
   - For each product line: require `prod.name in prod_overrides`; otherwise throw `frappe.ValidationError(f"Produk '{prod.product_name}' belum memiliki harga di Price List aktif.")`.
   - For each package line: require `pkg.name in pkg_overrides`; otherwise throw `frappe.ValidationError(f"Paket '{pkg.package_name}' belum memiliki harga di Price List aktif.")`. Package option `extra_price` continues to add on top of the active Price List package price.

#### `ropi_pos_2/api/catalog.py`
1. **`list_products(outlet, ...)` & `list_packages(outlet, ...)`**
   - Attach read-only `active_price` (`float | None`) resolved from the outlet's currently active Price List (single batch query via shared helper; `None` if outlet has no active Price List or item has no row in it).
   - Keep `save_product` and `save_package` accepting payloads without `price` / `base_price` (defaulting to `0` on create, preserving existing stored value on update when omitted).
2. **`list_price_lists(outlet, include_inactive=0)`**
   - Continue returning `active_price_list` and `items` (ordered by `modified desc` or `price_list_name asc` — keep existing ordering plus include `modified` so frontend can identify the most recently updated Price List when none is active).
   - Add `reference_price_list` (the active Price List metadata if set, otherwise the most recently modified active Price List for the outlet, or `None` if the outlet has none) so the editor can load **"Harga Sebelumnya"** cleanly in one fetch.

#### `ropi_pos_2/api/admin.py` (Training / Seed)
- Keep existing training reset clearing `POS 2 Price List` and `active_price_list`. No automatic base-price fallback is reintroduced.

---

### 2.3 Frontend Changes

#### 1. `POS/src/pages/CatalogPriceListsPage.vue` (Daftar Harga Jual)
- **Remove all "Harga Dasar" terminology & mode:**
  - **Active Banner (`[data-active-price-list-banner]`):**
    - When a Price List is active: display kicker (`PRICE LIST AKTIF DI KASIR`), Price List name, a single green `StatusBadge` (`Dipakai di Kasir`), clear description (`Hanya produk dan paket yang diisi harganya pada price list ini yang tampil di Kasir.`), and secondary button **`Nonaktifkan`** (`[data-reset-base-price]` / `[data-deactivate-price-list]`) to clear the active Cashier price list if needed.
    - When no Price List is active: display kicker (`PRICE LIST AKTIF DI KASIR`), title **`Belum Ada Price List Aktif`**, a single neutral/warning `StatusBadge` (`Belum Aktif` — no duplicate text), and description (`Kasir belum menampilkan produk sebelum Anda mengaktifkan salah satu Price List.`).
  - **Toolbar & List Table (Screenshot 1 polish):**
    - Remove the `Filter` popover (`Tampilkan nonaktif`) since all saved price lists are active records; replace with a clean search bar + refresh button (matching simple catalog list layout).
    - Refine column widths and alignment (`Nama Price List`, `Item Diatur`, `Catatan`, `Status`, `Pintasan`): give `Nama Price List` and `Catatan` balanced flex space, `Item Diatur` fixed width (`150px`), `Status` fixed width (`150px`), `Pintasan` right-aligned (`140px`).
    - Simplify `Status` badge: green **`Dipakai di Kasir`** when `is_current == 1`, neutral gray **`Tersimpan`** when not active at Cashier (eliminating the confusing blue `Aktif` badge).
  - **Editor Sheet (`FormPageSheet`, Screenshot 2 polish):**
    - Fix `meta-row` checkbox layout: explicit `display: inline-flex; align-items: center; gap: 8px;` on `.checkbox-control.active-check`, vertically centered with the `Catatan` input (`height: 40px`), `white-space: nowrap`, crisp checkbox alignment (`margin: 0`).
    - Replace **`Harga Dasar`** column with **`Harga Sebelumnya`**:
      - **Creating a new Price List:** load prices from `activePriceList` (if one is active) or the most recently modified Price List in the outlet (`reference_price_list`), displaying `formatRupiah(prevPrice)` or `"-"` when unavailable.
      - **Editing an existing Price List:**
        - If editing a **non-active** Price List while another Price List is active at Cashier: show prices from the currently active Price List (`activePriceList`) as `Harga Sebelumnya` (or `"-"` if none).
        - If editing the **currently active** Price List itself (or no other Price List is active): snapshot its loaded saved prices as `Harga Sebelumnya` so changes made during editing are visibly compared against its prior saved values.
      - When using `Salin harga dari`, update the editable input values (`priceOverrides`) from the selected source while keeping `Harga Sebelumnya` as the reference column.
    - Update editor hint to *"Kosongkan kolom harga jika item belum ingin ditampilkan di Kasir."* and input placeholder to *"Belum diatur"*.
    - Update copy-from default option label to *"Mulai kosong (isi dari awal)"*.
    - **Fix editor table layout & double-scroll:**
      - Remove `max-height: 420px; overflow: auto;` from `.editor-table-wrap` (use `overflow-x: auto;` only) so the user scrolls smoothly inside `FormPageSheet`'s single `.fps-body` scrollbar without nested scrollbars or scrollbar overlap.
      - Align table column widths cleanly: `Item Kasir` (flex), `Harga Sebelumnya` (`150px`, right-aligned), `Harga Jual (Rp)` (`220px`, right-aligned header padded to align above the input box).
      - Reserve a fixed `28px` slot for the clear (`×`) button beside `IndonesianNumberInput` (invisible placeholder when empty) so every input box aligns on the exact same vertical right edge whether filled or empty.

#### 2. `POS/src/pages/CatalogProductsPage.vue` & `POS/src/pages/CatalogPackagesPage.vue`
- **Products (`CatalogProductsPage.vue`):**
  - Remove `Harga Jual (Rp)` input and live margin preview block from the product create/edit form; keep `HPP (Rp)` input cleanly placed.
  - Remove `Urutan` (`sort_order`) input from the form (keep default `0` in payload or omit).
  - In the products table, render **`Harga Jual`** from `row.active_price` (`formatRupiah(row.active_price)` when not null/undefined, otherwise `"-"`) and compute **`Margin`** from `row.active_price` vs `row.hpp` (showing `"-"` when `active_price == null`).
  - Keep page/nav title clean (`Produk & HPP` or existing label — update `products.title` to `Produk & HPP` so it matches the form accurately).
- **Packages (`CatalogPackagesPage.vue`):**
  - Remove `Harga Dasar Paket (Rp)` input from the package form (keep `extra_price` on option rows).
  - Remove `Urutan` (`sort_order`) input from package option groups.
  - In the packages table, rename column `Harga Dasar` → `Harga Jual` and display `formatRupiah(row.active_price)` when not null/undefined, otherwise `"-"`.

#### 3. Remove `Urutan` (`sort_order`) from Remaining Pages
- **`POS/src/pages/CatalogPaymentsPage.vue`:** Remove `sort_order` table column and `Urutan` form input (send `sort_order: 0` or preserve existing `row.sort_order` on edit).
- **`POS/src/pages/FinanceExpensesPage.vue`:** Remove `sort_order` table column and `Urutan` category form input (send `sort_order: 0` or preserve existing `row.sort_order` on edit).

#### 4. `POS/src/pages/CashierPage.vue`
- Add defensive frontend filter ensuring products/packages without numeric price are never displayed (complementing backend filtering).
- When `products` and `packages` are both empty and `!activePriceList`, display a clear empty-state message explaining that no Price List is active yet (with guidance to activate one in **Katalog → Daftar Harga Jual**, and a direct shortcut button for Manager/Admin).
- When `activePriceList` is set but `products` and `packages` are empty (all items blank), display a clear empty-state message explaining no items have prices in the active Price List yet.

---

## 3. Error Handling & Edge Cases

1. **No active Price List on outlet:** `get_catalog` returns empty `products`/`packages`; `preview_checkout` and `submit_order` fail closed with a clear Indonesian `ValidationError`.
2. **Stale/deleted/deactivated `active_price_list` pointer:** `_load_active_price_list_overrides` returns `(None, {}, {})`; Cashier treats outlet as having no active Price List (fail closed, no silent fallback to legacy DB `price`).
3. **Item priced at `Rp 0`:** Stored as a `POS 2 Price List Item` row with `price = 0`; treated as priced (`0 is not None`) so it appears in Cashier at Rp 0 and is allowed at checkout.
4. **Item left blank in active Price List:** Omitted from `POS 2 Price List Item`; hidden from Cashier `get_catalog` and rejected by `preview_checkout` / `submit_order`.
5. **Product/Package hard-deleted:** Existing orphan cleanup in `api/catalog.py` removes child rows in `POS 2 Price List Item`.
6. **Negative stock setting (`allow_negative_stock`):** Preserved intact; no changes to `_lock_and_deduct_stock` or `CashierPage` / `CashierCartPanel` / `InventoryEntriesPage` stock enforcement.

---

## 4. Verification Plan

1. **Backend Frappe tests (`bench run-tests`):**
   - `test_price_lists.py`: verify no-active-PL yields empty `get_catalog` and rejects `preview_checkout`/`submit_order`; active PL exposes only priced items (including Rp 0) and hides/rejects blank items; `list_products`/`list_packages` expose `active_price`; `list_price_lists` returns `reference_price_list`; multi-outlet isolation still holds.
   - Update fixtures in `test_cashier_api.py`, `test_orders_api.py`, and `test_inventory_purchasing_doctypes.py` to activate an outlet Price List for their test items, and run all suites.
2. **Frontend Vitest (`npm.cmd run test:run -- --maxWorkers=4`) & Vite Build:**
   - Update & expand `catalogPriceListsPage.test.js`, `catalogMasterPages.test.js`, `paymentPromoCustomerPages.test.js`, `transactionsAndExpensesPages.test.js`, `cashierPage.test.js`.
   - Confirm zero occurrences of `Urutan` inputs/columns across all 4 cleaned pages, zero `Harga Dasar` strings in `Daftar Harga Jual`, and verified `Harga Sebelumnya` behavior for both create and edit flows.
   - Run `npm.cmd run build`.
3. **Live Runtime & Visual Verification:**
   - Restart `frappe16-backend-1`, `frappe16-queue-short-1`, `frappe16-queue-long-1`, run `bench --site erp.localhost clear-cache`.
   - Verify HTTP 200 on local and tunnel URLs.
   - Run headless Chrome E2E on `OUT-DLG`: verify `Daftar Harga Jual` list & editor layout (no double scroll, checkbox gap/alignment, `Harga Sebelumnya` column, aligned clear slots), verify unpriced items are hidden in Cashier when no PL is active and appear when `New Year` is activated, and confirm 0 console/JS errors.
