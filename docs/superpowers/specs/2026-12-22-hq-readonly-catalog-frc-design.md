# HQ Read-Only Catalog, Auto-Linked HQ PO & FRC POS Visibility — Design Spec

**Date:** 2026-12-22
**Status:** Draft for User Review
**Scope:** `ropi_pos_2` backend (`hq_bridge.py`, `catalog.py`, `purchasing.py`, `cashier.py`, `admin.py`, DocTypes) + Vue SPA (`CatalogProductsPage.vue`, `PoFormDialog.vue`, `OutletsPage.vue`)

---

## 1. Problem & Intent

Franchise (FRC) and branch outlets of **PT Juara Roti Indonesia (JURI GROUP)** need to:
1. Order both **finished goods** and **raw materials / packaging** from JURI GROUP (HQ) via Purchase Orders without manually re-entering HQ items or memorizing/typing `hq_item_code`.
2. Freely set their own **selling prices** and add **outlet-local products** in `Katalog → Produk, Harga & HPP`.
3. Keep the **Cashier screen clean** so raw materials and packaging (dough, spreads, plastics, boxes) tracked for stock & purchasing never clutter the Cashier grid or get sold accidentally.
4. Maintain **strict isolation from JURI GROUP ERPNext inventory and accounting**: outlet sales, local products, local stock balances, local HPP, local receipts, and local expenses must never create or modify ERPNext `Item`, `Stock Ledger Entry`, `GL Entry`, or `Sales Invoice` records.

---

## 2. Architectural Boundary (JURI GROUP Isolation)

All outlet operations remain strictly inside outlet-scoped `POS 2 *` DocTypes.

| Direction | Allowed Interaction with ERPNext HQ | Forbidden |
|---|---|---|
| **HQ → Outlet (Read-Only)** | Read `Item` (`item_code`, `item_name`, `item_group`, `stock_uom`, `standard_rate`) and `Item Price` (optional configured selling price list), plus read `Sales Order` delivery/billing status (`pull_status`). | Never mutate HQ `Item`, `Item Price`, `Bin`, or `Stock Ledger Entry`. |
| **Outlet → HQ (Order Only)** | Existing `sync_purchase_order_to_hq` creating a `Sales Order` for the outlet's `hq_customer_name` when an HQ PO is synced. | Never push outlet POS orders, local products, outlet stock entries, outlet receipts, or outlet finances to ERPNext HQ. |

Both existing bridge modes (`Same-Site` and `Remote REST API`) are supported through `ropi_pos_2/hq_bridge.py`, preserving all SSRF checks, credential storage (`permlevel: 2`), redirect blocking, and error scrubbing.

---

## 3. Data Model Changes

### 3.1 `POS 2 Product` (`pos_2_product.json`)
Add 1 field:
- `show_in_pos` (`Check`, default `1`, label `"Tampil di Kasir"`)
  - Existing records default to `1` so current outlet catalogs remain visible on the Cashier screen with zero migration breakage.
  - Products with `show_in_pos = 0` stay active for Purchasing (`PO`, `Receipt`), Inventory (`Saldo Stok`, `Stock Ledger`, `Stock Entry`), and `Prediksi Stok`, while being hidden from the Cashier grid and blocked from standalone POS checkout.

### 3.2 `POS 2 Outlet` (`pos_2_outlet.json`)
Add 2 optional fields inside the existing `ERPNext HQ Bridge` section (`permlevel: 1`):
- `hq_item_groups` (`Small Text`, default `""`, label `"Filter Item Group HQ"`) — optional comma-separated list of ERPNext `Item Group` names visible to this outlet (e.g. `Produk Jadi FRC, Bahan Baku FRC`). Blank means all active sales items (`disabled = 0`, `is_sales_item = 1`).
- `hq_price_list` (`Data`, default `""`, label `"Price List HQ"`) — optional ERPNext selling `Price List` name used to resolve default HQ unit buy cost / initial HPP. Blank (or item absent in the price list) falls back to `Item.standard_rate`.

### 3.3 Catalog Duplication (`ropi_pos_2/api/admin.py`)
- Update `_copy_products()` to copy `show_in_pos` alongside existing fields (`hq_item_code`, `track_stock`, `price`, `hpp`, etc.).
- Update `update_outlet` / `create_outlet` / `list_outlets` / `get_outlet` to expose and persist `hq_item_groups` and `hq_price_list` (Manager/Admin read; Admin/System Manager write under existing `permlevel: 1` rules).

---

## 4. Backend Design

### 4.1 Read-Only HQ Catalog Adapter (`ropi_pos_2/hq_bridge.py`)
Extend `_RemoteRestAdapter` and `_SameSiteAdapter` with two read-only methods:

1. `list_hq_catalog_items(outlet_doc, search: str | None = None, limit: int = 50) -> list[dict]`
   - Validates bridge mode (`Same-Site` or `Remote REST API`).
   - Queries ERPNext `Item` with filters:
     - `disabled = 0`
     - `is_sales_item = 1`
     - If `outlet_doc.hq_item_groups` is set: `item_group in <parsed groups>`
     - If `search` is provided: matches `item_code` or `item_name` (case-insensitive substring, capped to safe `limit <= 100`).
   - Resolves HQ unit price:
     - If `outlet_doc.hq_price_list` is set, fetches `Item Price` (`price_list = hq_price_list`, `selling = 1`, `item_code in [...]`, valid for today if `valid_from`/`valid_upto` are populated) and overlays `price_list_rate`; falls back to `Item.standard_rate`.
   - Returns normalized read-only items:
     ```json
     {
       "hq_item_code": "ITEM-001",
       "item_name": "Adonan Roti Frozen 1kg",
       "item_group": "Bahan Baku FRC",
       "stock_uom": "Pack",
       "hq_rate": 45000.0
     }
     ```
2. `fetch_hq_items_by_codes(outlet_doc, item_codes: list[str]) -> dict[str, dict]`
   - Used server-side when auto-creating missing `POS 2 Product` records from an HQ PO, guaranteeing every auto-created `hq_item_code`, `item_name`, `stock_uom`, and fallback `hq_rate` comes directly from HQ rather than trusting raw client strings.

**Same-Site safety:** If ERPNext `Item` DocType is not installed on the current site (`not frappe.db.exists("DocType", "Item")`), raise a clear `ValidationError` (`"Mode Same-Site membutuhkan DocType Item (ERPNext) pada site ini."`), matching `_require_samesite_sales_order()`.

### 4.2 Whitelisted HQ Catalog Endpoint (`ropi_pos_2/api/catalog.py`)
Add:
- `list_hq_catalog_items(outlet: str, search: str | None = None, limit: int = 50) -> dict`
  - Methods: `["GET", "POST"]`, requires `ROLE_MANAGER` on `outlet`.
  - Returns:
    - If `hq_bridge_mode == "Off"`: `{"bridge_enabled": False, "items": [], "error": None}` (never throws on non-HQ outlets).
    - If bridge is enabled: fetches HQ items via `hq_bridge.list_hq_catalog_items()`, enriches each row with `local_product` (existing `POS 2 Product.name`, `product_name`, `price`, `hpp`, `show_in_pos`, `is_active` matched case-insensitively by `hq_item_code` in `outlet`) so the UI can show whether the item is already linked locally.
    - If HQ server is unreachable (`HQBridgeError`): returns `{"bridge_enabled": True, "items": [], "error": <scrubbed message>}` so the UI can display a non-blocking warning and fall back to already-linked local HQ products.

### 4.3 Product Catalog API Updates (`ropi_pos_2/api/catalog.py`)
- Include `show_in_pos` in `PRODUCT_MANAGER_FIELDS` and `PRODUCT_CASHIER_FIELDS`.
- Add optional `show_in_pos: str | int | None = None` filter to `list_products()` (`1` = Cashier items only, `0` = Non-Cashier / raw materials only, omitted/blank = all).
- In `save_product()`:
  - Persist `show_in_pos` (`0` or `1`, defaulting to `1` on new products when omitted).
  - If `unit` is empty and optional `hq_unit_name` is supplied (from the HQ catalog picker), resolve or auto-create the matching `POS 2 Unit` in `outlet` using a shared helper (`ensure_outlet_unit`).
  - Prevent duplicate `hq_item_code` within the same outlet (case-insensitive check when non-empty) with a clear `ValidationError` naming the existing product, so auto-matching during PO is always unambiguous.

### 4.4 Auto-Linking HQ Items on Purchase Order (`ropi_pos_2/api/purchasing.py`)
Update `_parse_po_payload`, `create_purchase_order`, and `update_purchase_order`:
- Each PO item row accepts:
  - `product` (existing `POS 2 Product.name`), **OR**
  - `hq_item_code` (when the selected supplier has `is_hq_supplier == 1` and `product` is omitted).
- Resolution rules when `is_hq_order == 1` and a row supplies `hq_item_code` without `product`:
  1. Look up existing `POS 2 Product` in `outlet` matching `LOWER(hq_item_code) = LOWER(code)` (preferring `is_active = 1`).
  2. If found: prefer an active match (`is_active = 1`) and bind the PO line to that existing `POS 2 Product` (leaving its local selling `price` and `show_in_pos` untouched). If only an inactive product with that `hq_item_code` exists, raise a clear `ValidationError` instructing the manager to reactivate it in `Katalog → Produk, Harga & HPP`.
  3. If not found:
     - Verify the code(s) against ERPNext HQ via `hq_bridge.fetch_hq_items_by_codes(outlet_doc, missing_codes)`. Any unknown code raises `ValidationError`.
     - Ensure `POS 2 Unit` exists in `outlet` for `stock_uom` (match case-insensitively on `unit_name`; create active `POS 2 Unit` if absent).
     - Auto-create `POS 2 Product` in `outlet` with:
       - `product_name`: HQ `item_name` (if an unrelated local product already uses the exact same `product_name`, disambiguate cleanly as `f"{item_name} ({hq_item_code})"` so local products are never overwritten).
       - `hq_item_code`: verified HQ `item_code`.
       - `unit`: resolved `POS 2 Unit.name`.
       - `price`: `0` (FRC sets selling price later if/when they decide to sell it on Cashier).
       - `hpp`: `unit_cost` from PO line (or HQ `hq_rate` if `unit_cost == 0`).
       - `track_stock`: `1`.
       - `show_in_pos`: `0` (safe default so raw materials/packaging never leak onto Cashier).
       - `is_active`: `1`.
- When `is_hq_order == 0` (local supplier): `product` remains mandatory as today; `hq_item_code`-only rows are rejected.
- Existing `sync_purchase_order_to_hq` behavior stays intact — now every HQ PO row already carries a valid `hq_item_code`, eliminating the *"Kode item HQ belum diisi"* friction for FRC staff.

### 4.5 Cashier Visibility Guard (`ropi_pos_2/api/cashier.py`)
- `get_cashier_catalog()`: filter `POS 2 Product` with `{"outlet": outlet, "is_active": 1, "show_in_pos": 1}`.
- `submit_order()`: for standalone product lines (`item_type == "product"`), reject products with `cint(prod.show_in_pos) != 1` (`"Produk '{name}' tidak tersedia untuk dijual di kasir."`).
- Package components (`POS 2 Package Item` / `POS 2 Package Option`) intentionally remain allowed even if `show_in_pos == 0`, so packaging or bundle-only items can still deduct stock inside combos without cluttering the standalone Cashier grid.

---

## 5. Frontend Design

### 5.1 `CatalogProductsPage.vue` (`Katalog → Produk, Harga & HPP`)
- **Table & Filters:**
  - Add a compact segmented/select filter inside `FilterBar` (or quick pill bar) for POS visibility: **Semua** | **Tampil di Kasir** | **Non-Kasir / Bahan Baku**.
  - Show a subtle **`HQ`** badge beside the product name (or in a compact pill next to the name) for products linked to `hq_item_code` — keeping SKU/barcode hidden from the table as requested.
  - Keep row-click → `FormPageSheet` with `Hapus` / `Batal` / `Simpan` in the frozen header.
- **Create / Edit Form (`FormPageSheet`):**
  - Add **`Tampil di Kasir`** checkbox (`form.show_in_pos`, default `true` for new manual products).
  - When HQ Bridge is active on the active outlet (`auth.activeOutlet?.hq_bridge_mode !== "Off"`):
    - On **new product creation** (`!form.name`), show an optional **"Ambil dari Katalog HQ (Opsional)"** searchable picker at the top of the form. Selecting an HQ item auto-fills `product_name`, matches/selects `unit`, sets `hpp` to `hq_rate`, stores `hq_item_code` internally, and leaves `price` (selling price) + `show_in_pos` completely under FRC control.
    - If an HQ item is already linked to a local product, show a clear `"Sudah terdaftar"` tag and allow jumping to edit it instead of duplicating.
  - Replace the raw editable `Kode Item HQ` text input in the main form flow with:
    - A clean read-only **"Terhubung ke HQ: `<item_code>`"** status pill (with an optional `"Lepas tautan"` / advanced manual override collapsed inside a `<details>` toggle for Admin troubleshooting). FRC staff never need to type an HQ item code manually.

### 5.2 `PoFormDialog.vue` (`Belanja → Purchase Order`)
- Detect whether the selected supplier has `is_hq_supplier == 1` AND the outlet has HQ Bridge active (`hq_bridge_mode !== "Off"`).
- **HQ Supplier + Bridge Active mode:**
  - Load HQ catalog items via `ropi_pos_2.api.catalog.list_hq_catalog_items`.
  - Item selector on each PO row searches and displays HQ catalog items (showing `item_name`, `stock_uom`, `hq_rate`, and whether already in outlet stock or `"Baru di outlet"`).
  - Selecting an HQ item auto-fills `unit_cost = hq_rate` (editable if needed) and attaches `product` (if already linked locally) or `hq_item_code` (if new to outlet — auto-created on save).
  - If HQ server is temporarily unreachable (`error` returned), show a clear non-blocking warning banner and gracefully fall back to outlet products that already have `hq_item_code`.
- **Local Supplier (or HQ Bridge Off) mode:**
  - Unchanged: selects from outlet `POS 2 Product` list (including both Cashier products and non-Cashier raw materials).

### 5.3 `OutletsPage.vue` (`Admin → Outlet, HQ & Training`)
- Inside the existing **ERPNext HQ Bridge** section of the outlet form, add two optional fields:
  - **Filter Item Group HQ** (`hq_item_groups`, comma-separated placeholder e.g. `Produk Jadi FRC, Bahan Baku FRC`)
  - **Price List HQ** (`hq_price_list`, placeholder e.g. `Standard Selling`)

---

## 6. Verification & Testing Strategy

1. **Backend Integration Tests (Frappe `bench run-tests`):**
   - `test_catalog_api.py`: `show_in_pos` persistence & filtering, duplicate `hq_item_code` per-outlet guard, `list_hq_catalog_items` in `Off`, `Same-Site`, `Remote REST API` (mocked), `hq_item_groups` + `hq_price_list` resolution, and unreachable HQ graceful error payload.
   - `test_purchasing_api.py`: HQ PO with new `hq_item_code` auto-creates `POS 2 Product` (`show_in_pos=0`, `track_stock=1`, `hq_item_code` set, auto-created `POS 2 Unit`) and binds existing local product without overwriting its local selling `price` or `show_in_pos`; rejects unknown HQ codes; rejects `hq_item_code`-only lines on local supplier PO; verifies full PO → HQ sync → Purchase Receipt stock/HPP flow without writing to ERPNext `Item`/`Stock Ledger Entry`.
   - `test_cashier_api.py`: `get_cashier_catalog` hides `show_in_pos=0` products; `submit_order` rejects standalone `show_in_pos=0` product while still permitting `show_in_pos=0` items as package components.
   - `test_admin_api.py`: `hq_item_groups` & `hq_price_list` round-trip and `duplicate_outlet_catalog` preserves `show_in_pos`.
2. **Frontend Unit Tests (Vitest):**
   - `catalogMasterPages.test.js`: `show_in_pos` filter & checkbox, optional HQ item picker auto-fill, `HQ` badge, no raw manual HQ code friction.
   - `purchasingPages.test.js`: HQ supplier PO loads HQ catalog, auto-fills `unit_cost`, submits `hq_item_code` for unlinked HQ item and `product` for linked HQ item, and falls back gracefully when HQ is offline.
   - `adminPages.test.js`: `hq_item_groups` and `hq_price_list` fields in `OutletsPage`.
3. **Manual Live Verification:**
   - Test on live site (`erp.localhost` / tunnel) across Cashier, `Produk, Harga & HPP`, `Purchase Order` (HQ vs local supplier), `Purchase Receipt`, `Saldo Stok`, and `Stock Ledger`.
