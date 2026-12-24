# Design — HQ Real-Time PO Sync, VPS Readiness, Simple Mode PO Receipt Proof & ERPNext UOM Data

Date: 2026-12-24
Status: Approved (2026-12-24)

## 1. Intent & Why

ROPI POS 2 stays a standalone Frappe app (`required_apps = []`) while remaining connected to ERPNext HQ — currently hosted on Frappe Cloud (`Remote REST API` or local `Same-Site` dev) and planned to move to a self-hosted VPS later.

Four operational gaps need to be closed together:
1. **Simple Mode vs Full Inventory PO Clarity:** Outlets on Simple Mode (`enable_inventory = 0`) want a clean, uncluttered PO view (`Ordered` → `Completed`) without Payment/Delivery/Warehouse clutter, yet still need auditable **proof of goods received** (including handling missing/short items and optional photo evidence) without mutating cashier stock or HPP. Outlets on Full Inventory (`enable_inventory = 1`) want the full pipeline visible: **Ordered, Delivery, Receipts, Payment**.
2. **Real-Time HQ PO Status (Inbound ERPNext → POS 2):** Outbound PO submission already creates (and with `hq_auto_submit_so = 1`, submits) the ERPNext Sales Order immediately. Inbound status updates (Delivery Note / Sales Invoice created by HQ warehouse or finance) currently require clicking manual *Tarik Status HQ*. Outlets need near-real-time status updates to avoid confusion with HQ finance invoicing.
3. **Self-Hosted VPS (`Remote REST API`) Parity:** Currently `_apply_authoritative_hq_prices()` only locks HQ PO prices in `Same-Site` mode, and `OutletsPage.vue` lacks a connection tester for `Remote REST API`.
4. **ERPNext Master Data UOM Consistency:** Four powder items (`BB260050`–`BB260053`) in `erp.localhost` have blank `sales_uom` with `Harga Outlet` in `g`, causing POS 2 POs to price them per gram instead of per `Pack`; `BB260054` (`Pack`) and `BB26009` (`Botol`) also have blank `sales_uom`.

## 2. Goals, Non-Goals & Constraints

### Goals
- Keep strict ERPNext isolation (`required_apps = []`; all ERPNext hooks/queries fail-safe when ERPNext DocTypes do not exist).
- Simple Mode (`enable_inventory = 0`):
  - PO list & detail hide Payment (`payment_status`, `paid_amount`, `outstanding_amount`, `Pembayaran` section), Delivery, and Receipt-status clutter; `/purchasing/payables` is gated behind `requiresInventory: true` (matching `/purchasing/receipts`).
  - Provide per-item **"Konfirmasi Terima Barang"** inside `PoDetailDialog` backed by `POS 2 Purchase Receipt` (`skip_stock_update = 1`) so zero stock/HPP ledger entries are created while keeping full numbered receipt audit trails (`PR-...`, receiver, date, per-item qty, mandatory shortage notes when qty < remaining, optional private `proof_file` photo).
  - Support partial receipt + follow-up receipt + **"Tutup PO dengan Selisih"** (mandatory `shortage_close_reason`) when missing items will not be re-shipped.
- Full Inventory Mode (`enable_inventory = 1`):
  - Display the full pipeline across PO list & detail: **Ordered** (`status`), **Delivery** (`hq_delivery_status`), **Receipts** (`receipt_status` + `POS 2 Purchase Receipt` with stock/HPP updates & optional `proof_file`), and **Payment** (`payment_status` + `/purchasing/payables`).
- HQ Status Auto-Sync (3-layer):
  - **Layer 1 (Instant on Open):** Opening `PoDetailDialog` for an `Ordered` HQ PO with `hq_sales_order` silently pulls live status if `hq_last_synced_at` is missing or > 30s old.
  - **Layer 2 (Instant Push):**
    - `Same-Site`: guarded `doc_events` on `Sales Order`, `Delivery Note`, and `Sales Invoice` (`on_submit`, `on_cancel`, `on_update_after_submit`) immediately refresh linked `POS 2 Purchase Order` rows.
    - `Remote REST API`: whitelisted `receive_hq_so_webhook` verified with per-outlet `hq_webhook_secret` (`hmac.compare_digest` on `X-POS2-Webhook-Secret`), which performs a verified live status pull for the matching `hq_sales_order` (never trusting unverified webhook payload fields).
  - **Layer 3 (Background Scheduler Fallback):** `cron: {"*/5 * * * *": ["ropi_pos_2.hq_sync_jobs.sync_open_hq_purchase_orders"]}` refreshes open HQ POs (`status = "Ordered"`, `is_hq_order = 1`, `hq_sales_order != ""`) with per-PO error isolation.
- VPS Readiness:
  - Extend `_apply_authoritative_hq_prices()` to lock HQ PO prices for both `Same-Site` and `Remote REST API` (fail closed on submit if HQ price lookup fails while bridge is active).
  - Add Global Admin `test_hq_connection(outlet)` API + **"Test Koneksi HQ"** button in `OutletsPage.vue`.
- ERPNext Data Fix (`erp.localhost`):
  - Set `sales_uom = "Pack"` on `BB260050`, `BB260051`, `BB260052`, `BB260053`, `BB260054`, and `sales_uom = "Botol"` on `BB26009`.

### Non-Goals
- **ERPNext write boundary:** ROPI POS 2 ONLY creates/updates/cancels **Sales Orders** in ERPNext — never Delivery Notes, Sales Invoices, Stock Entries, or Purchase Receipts in ERPNext. All `POS 2 Purchase Receipt` / Simple Mode receipt confirmation records stay strictly local inside ROPI POS 2.
- No standalone receipt creation (without PO) in Simple Mode.
- No automatic stock/HPP mutation in Simple Mode upon PO confirmation.
- No custom Frappe app installed on Frappe Cloud ERPNext (standard built-in ERPNext Webhook DocType is sufficient for Layer 2 remote push).

## 3. Approaches Considered

### A. Simple Mode Goods Confirmation & Shortage Proof
1. **Approach 1 (Picked) — Reuse `POS 2 Purchase Receipt` with `skip_stock_update = 1` + `proof_file` + `close_po_with_shortage`:**
   - Reuses existing numbered `PR-...` audit trail, per-item `received_qty`, partial/follow-up receipt tracking, and private file scoping (`enforce_pos2_private_file`).
   - Clean upgrade path if an outlet later enables `enable_inventory = 1`.
   - Trade-off: adds 3 small fields (`POS 2 Purchase Receipt.proof_file`, `skip_stock_update`; `POS 2 Purchase Order.shortage_closed`, `shortage_close_reason`, `shortage_closed_by`, `shortage_closed_at`) and one guarded endpoint (`close_po_with_shortage`).
2. **Approach 2 (Rejected) — Header-only PO confirmation flag + text note:**
   - Smaller schema diff, but cannot track partial/follow-up deliveries or per-item shortages, and diverges from Full Inventory receipt records.

### B. Inbound HQ PO Status Sync (ERPNext → POS 2)
1. **Approach 1 (Picked) — 3-Layer Real-Time (Instant on PO open + Same-Site `doc_events` / Remote verified webhook + 5-min cron fallback):**
   - Zero-second updates on `Same-Site` and when Webhook is configured on Frappe Cloud/VPS; instant refresh whenever a manager opens a PO detail even without Webhook; 5-minute background consistency for PO list views.
2. **Approach 2 (Rejected) — 5-minute cron only:**
   - Up to 5-minute staleness when finance submits an invoice; manager still has to manually refresh when opening a PO.

## 4. Detailed Component Design

### 4.1 Schema Updates (Frappe DocTypes)
- **`POS 2 Outlet`:**
  - `hq_webhook_secret` (`Password`, optional, Global Admin only in Outlet settings, scrubbed by `scrub_hq_error`).
- **`POS 2 Purchase Receipt`:**
  - `proof_file` (`Attach Image` / `Data`, private outlet-scoped file uploaded via existing upload endpoint + `reattach_outlet_file`).
  - `skip_stock_update` (`Check`, default `0`; `1` when created in Simple Mode PO confirmation).
- **`POS 2 Purchase Order`:**
  - `shortage_closed` (`Check`, default `0`).
  - `shortage_close_reason` (`Small Text`).
  - `shortage_closed_by` (`Link` -> `User`).
  - `shortage_closed_at` (`Datetime`).

### 4.2 Backend APIs & Jobs
- **`ropi_pos_2/api/purchasing.py`:**
  - `create_purchase_receipt(outlet, data)`:
    - When `enable_inventory == 1`: unchanged full behavior (supports PO or standalone, updates stock & HPP) + supports optional `proof_file`.
    - When `enable_inventory == 0`: **only allowed when `purchase_order` is provided** (standalone receipts still blocked with `417`). Sets `skip_stock_update = 1`, skips `apply_stock_movements`, still updates `po_item.received_qty`, `po.receipt_status` (`Sebagian` / `Penuh`), sets `po.status = "Completed"` when full, requires `notes` if any PO line still has remaining qty > 0 after this receipt (short delivery), and attaches optional `proof_file`.
  - `close_po_with_shortage(outlet, name, reason)` (`POST`, `ROLE_MANAGER`):
    - Allowed for `status == "Ordered"` POs that have `receipt_status == "Sebagian"` (or any remaining qty > 0 after at least 1 receipt). Requires non-empty `reason`. Sets `status = "Completed"`, `shortage_closed = 1`, `shortage_close_reason`, `shortage_closed_by`, `shortage_closed_at`.
  - `receive_hq_so_webhook(outlet, sales_order)` (`POST`, `allow_guest=True`):
    - Validates `outlet` + `X-POS2-Webhook-Secret` header via `hmac.compare_digest` against `outlet_doc.get_password("hq_webhook_secret")`. Returns `403` on missing/invalid secret. Looks up matching `POS 2 Purchase Order` (`outlet`, `hq_sales_order`, `is_hq_order = 1`) and executes `pull_purchase_order_hq_status()` server-side to refresh status from ERPNext.
  - `_apply_authoritative_hq_prices()`:
    - Run for both `Same-Site` and `Remote REST API`. On `submit=1` (Ordered PO), raise `ValidationError` if HQ price lookup fails instead of silently accepting client prices.
- **`ropi_pos_2/api/admin.py`:**
  - `test_hq_connection(outlet)` (`POST`, Global Admin only): validates bridge config, calls `list_hq_warehouses` + `list_hq_catalog_items(limit=1)`, and returns `{ok, mode, warehouse_count, sample_item_count, price_list, error}` with scrubbed errors.
- **`ropi_pos_2/hq_sync_jobs.py` (new module):**
  - `sync_open_hq_purchase_orders()`: scheduled `*/5 * * * *`; queries up to 50 open HQ POs (`status = "Ordered"`, `is_hq_order = 1`, `hq_sales_order != ""`), pulls status per PO with isolated `try/except`, commits per PO, logs failures without raising.
  - `on_erpnext_hq_doc_change(doc, method=None)`: `doc_events` handler for `Sales Order`, `Delivery Note`, `Sales Invoice`; extracts referenced `Sales Order` name(s), finds linked `POS 2 Purchase Order` rows in `Same-Site` outlets, and updates `hq_so_status`, `hq_delivery_status`, `hq_invoice_status`, `hq_last_synced_at` cleanly (silently no-op during install/migrate or if `POS 2 Purchase Order` table is absent).
- **`ropi_pos_2/hooks.py`:**
  - Add `cron: {"*/5 * * * *": ["ropi_pos_2.hq_sync_jobs.sync_open_hq_purchase_orders"]}` to `scheduler_events`.
  - Add guarded `Sales Order`, `Delivery Note`, `Sales Invoice` handlers to `doc_events`.

### 4.3 Frontend SPA (`POS/`)
- **Router & Navigation (`router/index.js`, `AppShell.vue`):**
  - Gate `/purchasing/payables` with `requiresInventory: true` so Simple Mode shows only `Belanja -> Purchase Order`, while Full Inventory shows `Purchase Order`, `Purchase Receipt`, `Tagihan & Pembayaran`.
- **PO List (`PurchasingOrdersPage.vue`):**
  - Simple Mode (`enable_inventory = 0`): columns `No. PO`, `Tanggal`, `Supplier`, `Status`, `Sync HQ`, `Total` (hide `Status Terima`, `Status Bayar`, `Sisa Tagihan`, `Delivery`).
  - Full Inventory (`enable_inventory = 1`): columns include `Status` (`Ordered`), `Pengiriman HQ` (`hq_delivery_status`), `Status Terima` (`receipt_status`), `Status Bayar` (`payment_status`), `Sync HQ`, `Total`, `Sisa Tagihan`.
- **PO Detail (`PoDetailDialog.vue`) & Confirmation Sheet (`PoConfirmReceiptDialog.vue`):**
  - Auto-pull HQ status silently when opening an `Ordered` HQ PO whose `hq_last_synced_at` is older than 30s (or null).
  - Simple Mode: hide Payment summary/section; show **"Konfirmasi Terima Barang"** button when `status === "Ordered"` and remaining qty > 0, plus **"Tutup PO dengan Selisih"** when `receipt_status === "Sebagian"`; show **Riwayat Bukti Terima** cards (with receiver, qty, shortage notes, and proof photo link) and shortage-close banner if `shortage_closed === 1`.
  - Full Inventory Mode: show full Delivery (`hq_delivery_status`), Receipts (including proof photo link), and Payment sections; add optional proof photo upload to `ReceiptCreateDialog.vue`.
- **Admin Outlet (`OutletsPage.vue`):**
  - Add `hq_webhook_secret` password input (when `Remote REST API`) with copyable webhook URL hint, plus **"Test Koneksi HQ"** button showing live pass/fail summary.

### 4.4 ERPNext Data Fix (`erp.localhost`)
- Update `Item.sales_uom`: `Pack` for `BB260050`, `BB260051`, `BB260052`, `BB260053`, `BB260054`; `Botol` for `BB26009`.
- Verify `list_hq_catalog_items("CUST-260161")` returns `Pack`/`Botol` and converted pack/bottle `hq_rate`.

## 5. Verification Plan
- Frappe integration tests:
  - Simple Mode PO receipt confirmation (full, partial + follow-up, shortage notes required when short, zero stock/HPP mutation, standalone receipt still blocked, `close_po_with_shortage`, private `proof_file` scoping).
  - `Remote REST API` authoritative HQ price lock + fail-closed on submit.
  - `test_hq_connection`, `receive_hq_so_webhook` (valid/invalid secret), `sync_open_hq_purchase_orders`, and `Same-Site` `on_erpnext_hq_doc_change`.
- Vitest unit/component tests for `PurchasingOrdersPage`, `PoDetailDialog`, `PoConfirmReceiptDialog`, `OutletsPage`, and `router.test.js` (`/purchasing/payables` gated by `requiresInventory`).
- Live verification on `erp.localhost`: `bench migrate`, Vite production build, ERPNext UOM verification via `list_hq_catalog_items("CUST-260161")`, and updated live HTTP E2E sweep.
