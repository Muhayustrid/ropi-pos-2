# FRC Selling Price List (Daftar Harga Jual Kasir) Design Spec

**Date:** 2026-12-23  
**Scope:** Per-outlet Selling Price Lists for ROPI POS 2 with 1-click active switching and Cashier integration  
**Isolation Guarantee:** 100% local per `POS 2 Outlet` — never shared across FRC outlets and never reads from or writes to ERPNext / JURI GROUP (`hq_price_list` remains strictly for HQ purchasing).

---

## 1. Goal & User Flow

Each FRC outlet needs a dedicated shortcut page (**Katalog → Daftar Harga Jual**) where Outlet Managers and Global Admins can:
- Create and manage multiple named selling price lists for their own outlet (e.g., *Harga Normal*, *Harga Akhir Pekan*, *Harga Pameran*).
- Override selling prices for POS products (`show_in_pos = 1` / outlet products) and packages/combos (`POS 2 Package`) in a fast bulk price editor, with any blank row automatically falling back to the item's base selling price.
- Switch the outlet's active Cashier selling price list with **1 click** (or revert to **Harga Dasar / Default** with 1 click) at any time.
- Let Cashiers automatically sell using the active price list and see a subtle read-only badge on the Cashier screen whenever a custom selling price list is active.

---

## 2. Data Model

### 2.1 New Child DocType: `POS 2 Price List Item` (`istable: 1`)
- `item_type` (`Select`, options: `Product\nPackage`, reqd)
- `product` (`Link` → `POS 2 Product`, optional, `depends_on: eval:doc.item_type=='Product'`)
- `package` (`Link` → `POS 2 Package`, optional, `depends_on: eval:doc.item_type=='Package'`)
- `price` (`Currency`, reqd, must be `>= 0`)

### 2.2 New Parent DocType: `POS 2 Price List` (`autoname: hash`)
- `outlet` (`Link` → `POS 2 Outlet`, reqd, `in_standard_filter: 1`, `search_index: 1`)
- `price_list_name` (`Data`, reqd) — unique case-insensitive per `outlet`
- `notes` (`Small Text`, optional)
- `is_active` (`Check`, default `1`)
- `items` (`Table` → `POS 2 Price List Item`)

**Controller validation (`pos_2_price_list.py`):**
- Requires valid `outlet` and trimmed non-empty `price_list_name` (case-insensitive uniqueness check within the same `outlet`).
- Validates every child row:
  - `item_type == "Product"`: requires `product`, clears `package`, verifies `product` exists and belongs to the same `outlet`.
  - `item_type == "Package"`: requires `package`, clears `product`, verifies `package` exists and belongs to the same `outlet`.
  - Rejects duplicate `(item_type, target_id)` within the same price list.
  - Rejects negative `price` (`< 0`).
- If `is_active` becomes `0` while the outlet's `active_price_list` points to this document, clears `POS 2 Outlet.active_price_list` to `None` (safe automatic fallback to Harga Dasar).

### 2.3 `POS 2 Outlet` Field Addition
- Add optional field `active_price_list` (`Link` → `POS 2 Price List`) to `POS 2 Outlet`.
- Blank (`None`) means **Harga Dasar** (uses `POS 2 Product.price` and `POS 2 Package.base_price` directly — 100% backward-compatible with all existing outlets).
- `POS 2 Outlet` controller validates that if `active_price_list` is set, the linked `POS 2 Price List` exists, belongs to `self.name`, and has `is_active == 1`.

### 2.4 Row-Level Security & Lifecycle Hooks
- Register `"POS 2 Price List"` in:
  - `ropi_pos_2/hooks.py` (`_POS2_SCOPED_DOCTYPES`)
  - `ropi_pos_2/security.py` (`OUTLET_SCOPED_DOCTYPES`)
  - `ropi_pos_2/api/admin.py` (`CATALOG_RESET_DOCTYPES`, placed before `"POS 2 Package"` and `"POS 2 Product"`, and clear `active_price_list` during `reset_training_outlet`).
- On hard-delete in `delete_product` / `delete_package` (`ropi_pos_2/api/catalog.py`): if the item is not referenced by orders/stock/promos/packages and is eligible for hard-delete, remove any `POS 2 Price List Item` rows referencing it so unused products/packages are never blocked from deletion.
- Existing `POS 2 Order` / `POS 2 Order Item` records are untouched; they already snapshot `unit_price` at checkout time.

---

## 3. Backend API & Cashier Integration

### 3.1 Catalog Price List Endpoints (`ropi_pos_2/api/catalog.py`)
All endpoints require `require_outlet_access(clean_outlet, min_role=ROLE_MANAGER)`:

1. `list_price_lists(outlet, include_inactive=0) -> dict`
   - Returns:
     ```json
     {
       "active_price_list": { "name": "...", "price_list_name": "..." },
       "items": [
         {
           "name": "...",
           "outlet": "...",
           "price_list_name": "...",
           "notes": "...",
           "is_active": 1,
           "item_count": 12,
           "is_current": 1,
           "modified": "..."
         }
       ]
     }
     ```
   - `active_price_list` is `None` when the outlet uses Harga Dasar (or if the pointer is missing/inactive).
2. `get_price_list(outlet, name) -> dict`
   - Validates record belongs to `outlet`. Returns header fields + `is_current` + `items` (`item_type`, `product`, `package`, `price`).
3. `save_price_list(outlet, data) -> dict`
   - Creates or updates a `POS 2 Price List` scoped to `outlet`.
   - Accepts `price_list_name`, `notes`, `is_active`, `items` (list of `{ item_type, product/package, price }`; blank/null price entries omitted by client or skipped if `price is None`), and optional boolean `activate`.
   - If `activate` is truthy and `is_active == 1`, atomically sets `POS 2 Outlet.active_price_list = doc.name`.
   - If `is_active == 0` and this list was active on the outlet, resets `POS 2 Outlet.active_price_list = None`.
   - Returns serialized detail including `is_current` and `active_price_list`.
4. `set_active_price_list(outlet, price_list=None) -> dict`
   - Shortcut endpoint for 1-click switching.
   - Blank/`None` resets `POS 2 Outlet.active_price_list = None` (Harga Dasar).
   - Non-empty validates `POS 2 Price List` exists, belongs to `outlet`, and `is_active == 1`, then sets `POS 2 Outlet.active_price_list = clean_name`.
   - Returns `{ "active_price_list": { "name": ..., "price_list_name": ... } | None }`.
5. `delete_price_list(outlet, name) -> dict`
   - Validates record belongs to `outlet`.
   - If `POS 2 Outlet.active_price_list == clean_name`, clears `POS 2 Outlet.active_price_list = None` first.
   - Deletes the `POS 2 Price List` document and returns `{ "action": "deleted", "name": clean_name, "active_price_list": ... }`.

### 3.2 Cashier Pricing Integration (`ropi_pos_2/api/cashier.py`)
Introduce a single shared helper `_load_active_price_list_overrides(outlet_doc) -> tuple[dict | None, dict[str, Decimal], dict[str, Decimal]]`:
- Reads `outlet_doc.active_price_list`. If blank, returns `(None, {}, {})`.
- Verifies the `POS 2 Price List` exists, belongs to `outlet_doc.name`, and has `is_active == 1`; otherwise fails safe to `(None, {}, {})`.
- Queries `POS 2 Price List Item` for that parent and builds:
  - `product_prices: dict[str, Decimal]` (`product -> price`)
  - `package_prices: dict[str, Decimal]` (`package -> price`)
  - `active_meta = {"name": pl.name, "price_list_name": pl.price_list_name}`

Apply uniformly in all 3 cashier pricing paths:
1. **`get_catalog(outlet)`**:
   - Overrides `row["price"] = float(product_prices[row["name"]])` for matching products; non-matching products keep `POS 2 Product.price`.
   - Overrides `row["base_price"] = float(package_prices[row["name"]])` for matching packages; non-matching packages keep `POS 2 Package.base_price`.
   - Includes `"active_price_list": active_meta` in the returned catalog payload.
2. **`_price_checkout_lines` (`preview_checkout` & `submit_order`)**:
   - For `Product` lines, uses `product_prices.get(prod.name, _to_decimal(prod.price))`.
3. **`_build_package_line` (`preview_checkout` & `submit_order`)**:
   - For `Package` lines, uses `package_prices.get(pkg.name, _to_decimal(pkg.base_price)) + extra_price`.

Because both catalog display and checkout calculation share `_load_active_price_list_overrides`, displayed Cashier prices and submitted order prices are always identical and server-authoritative.

---

## 4. Frontend UX

### 4.1 Route & Navigation
- Add route in `POS/src/router/index.js`:
  - `path: "/catalog/price-lists"`
  - `name: "CatalogPriceLists"`
  - `meta: { roles: MANAGER_ADMIN, title: "Daftar Harga Jual", group: "MANAJEMEN", parent: "Katalog" }`
  - Placed right below `CatalogProducts` (`Produk, Harga & HPP`).
- Register icon `CatalogPriceLists: "sell"` in `POS/src/components/layout/AppShell.vue` (`sell` is already in the subsetted Material Symbols font).

### 4.2 New Page: `POS/src/pages/CatalogPriceListsPage.vue`
- **Page Header:** Title `Daftar Harga Jual` + primary button `+ Tambah Price List`.
- **Active Shortcut Banner (top card):**
  - Displays the currently active Cashier price list: either **Harga Dasar (Default)** or **`<price_list_name>`** with a green active pill (`Dipakai di Kasir`).
  - When a custom price list is active, provides a 1-click button **`Kembali ke Harga Dasar`**.
- **Search & Filter Bar:** Search by name/notes + filter toggle `Tampilkan nonaktif` + refresh button.
- **Price Lists Table (`DataTable.vue`):**
  - Clicking a row opens the edit `FormPageSheet`.
  - Columns: `Nama Price List`, `Item Diatur` (`N harga custom`), `Catatan`, `Status` (`Dipakai di Kasir` / `Aktif` / `Nonaktif`), and a compact shortcut column with a 1-click **`Pakai`** button (`@click.stop`) on active non-current rows (or `Aktif` indicator on the current row) — giving instant 1-click switching directly from the list.
- **Create / Edit Sheet (`FormPageSheet.vue`, frozen header):**
  - Metadata fields: `Nama Price List` (required), `Catatan`, checkbox `Aktif`.
  - When creating a new price list and other price lists exist: optional dropdown **`Salin harga dari`** (*Mulai kosong — ikut Harga Dasar* or copy overrides from any existing price list of this outlet).
  - **Bulk Price Editor:**
    - Filter pills: `Semua`, `Produk Kasir` (active products with `show_in_pos = 1`), `Paket / Combo`, plus inline search input.
    - Each row shows: Item Name + badge (`Produk` / `Paket`) + Category, read-only **Harga Dasar** (`formatRupiah`), and **`IndonesianNumberInput`** for custom price (blank = fallback to Harga Dasar, placeholder `Ikut harga dasar`), plus a small clear (`close`) button when a custom price is set.
    - Summary line showing how many items have custom prices vs fallback to Harga Dasar.
  - Sheet footer actions:
    - Edit mode: `Hapus` (with `ConfirmDialog`), `Batal`, `Simpan`, and `Simpan & Pakai` (if active and not yet current).
    - Create mode: `Batal`, `Simpan`, and `Simpan & Pakai`.

### 4.3 Cashier Read-Only Badge (`POS/src/pages/CashierPage.vue`)
- Store `activePriceList = ref(null)` from `get_catalog` response (`res?.active_price_list ?? null`).
- When `activePriceList` is non-null, render a compact read-only pill in the Cashier toolbar/header area (`sell` icon + `Price List: <price_list_name>`), styled unobtrusively so Cashiers know custom pricing is active without adding clutter when using Harga Dasar.

---

## 5. Verification Plan

### Backend Integration Tests (`ropi_pos_2/ropi_pos_2/tests/test_price_lists.py`)
1. CRUD lifecycle (`save_price_list`, `list_price_lists`, `get_price_list`, `delete_price_list`), case-insensitive duplicate name rejection, negative price rejection, and duplicate item row rejection.
2. Strict multi-outlet isolation: Outlet A cannot list/get/save/activate/delete Outlet B's price list, cannot reference Outlet B's products/packages inside Outlet A's price list, and activating Outlet A's price list has zero effect on Outlet B's `get_catalog` or `submit_order`.
3. Cashier pricing end-to-end:
   - Base prices used when `active_price_list` is empty.
   - Activating a price list overrides listed Product and Package prices in `get_catalog`, `preview_checkout`, and `submit_order` (including Package option `extra_price`), while unlisted items fall back to base prices.
   - Switching to a second price list immediately updates Cashier prices; resetting to `None` restores base prices.
   - Deactivating (`is_active = 0`) or deleting the currently active price list automatically resets `POS 2 Outlet.active_price_list` to `None`.
4. RBAC: Cashiers are blocked from `list_price_lists` / `save_price_list` / `set_active_price_list` / `delete_price_list`, while Managers and Admins succeed within their allowed outlets.
5. `delete_product` / `delete_package` hard-delete cleans up orphan `POS 2 Price List Item` rows cleanly.
6. `reset_training_outlet` clears `POS 2 Price List` records and `active_price_list`.

### Frontend Tests (`POS/src/__tests__/`)
1. New test file `catalogPriceListsPage.test.js`:
   - Renders active banner + price lists, triggers 1-click `set_active_price_list` (both activate and reset to base price).
   - Creates a price list with bulk Product & Package overrides (leaving untouched items blank so only overrides are submitted) and supports `Simpan & Pakai`.
   - Copies overrides from an existing price list during creation.
   - Deletes a price list with confirmation.
2. Update `cashierPage.test.js`:
   - Shows read-only active price list badge when `get_catalog` returns `active_price_list`, and hides it when `null`.
