# HQ Real-Time PO Sync, VPS Readiness, Simple Mode PO Receipt Proof & ERPNext UOM Data — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver 3-layer real-time inbound HQ PO status sync (with Remote REST API price lock & connection test for VPS portability), Simple Mode per-item PO receipt proof with shortage handling (without stock/HPP mutation) vs Full Inventory 4-stage pipeline, and ERPNext `sales_uom` data fixes.

**Architecture:** Extend existing `POS 2 Purchase Receipt` (`proof_file`, `skip_stock_update`) and `POS 2 Purchase Order` (`shortage_closed*`) so Simple Mode reuses numbered receipt proofs without touching stock ledgers. Keep ERPNext write scope strictly limited to Sales Orders while adding a dedicated `ropi_pos_2/hq_sync_jobs.py` module for `Same-Site` `doc_events`, verified remote webhook pulls, and 5-minute cron fallback. Gate `/purchasing/payables` and Simple Mode PO columns/panels behind `enable_inventory` while adding `hq_delivery_status` visibility in Full Inventory mode.

**Tech Stack:** Frappe v16 (Python 3, MariaDB, `IntegrationTestCase`), Vue 3 + Pinia + Vue Router + Vitest + Vite (`POS/`).

**Spec:** `docs/superpowers/specs/2026-12-24-hq-realtime-sync-and-simple-po-receipt-design.md`

## Global Constraints

- Strict ERPNext isolation: `required_apps = []`; all ERPNext `doc_events`/queries must safely no-op when ERPNext DocTypes do not exist.
- ERPNext write boundary: ROPI POS 2 ONLY creates/updates/cancels **Sales Orders** in ERPNext — never Delivery Notes, Sales Invoices, or Stock records.
- Every `@frappe.whitelist` endpoint must declare explicit `methods=[...]` and Python type hints on all parameters.
- Proof files must be private outlet-scoped Frappe `File` rows validated via `validate_outlet_media_url(..., purpose="proof")` and `reattach_outlet_file(..., purpose="proof")`.
- Never log or leak `hq_api_key`, `hq_api_secret`, or `hq_webhook_secret`; always scrub with `scrub_hq_error()`.
- Do not commit or push without explicit user authorization and commit message approval.

## Review Focus

1. **Simple Mode standalone receipt bypass:** Calling `create_purchase_receipt` with `enable_inventory = 0` and no `purchase_order` must still fail with `ValidationError` (417) — only PO-linked receipt confirmation is allowed in Simple Mode.
2. **Short delivery without notes:** Submitting a Simple Mode PO receipt where at least one PO line still has `remaining > 0` after the receipt and `notes` is blank must fail with `ValidationError` so shortage proof is never silent.
3. **Spoofed/missing webhook secret or cross-outlet SO:** Calling `receive_hq_so_webhook` with a wrong/empty `X-POS2-Webhook-Secret` header or an unconfigured `hq_webhook_secret` must fail with `PermissionError` (403) using constant-time `hmac.compare_digest`, and must pull status from ERPNext rather than trusting request body fields.
4. **Remote REST API HQ price lock fail-closed:** Submitting (`submit = 1`) an HQ PO on a `Remote REST API` outlet when HQ catalog lookup fails must raise `ValidationError` instead of silently accepting client-supplied `unit_cost`.
5. **Training reset proof cleanup:** `reset_training_data` must clean up private `proof_file` rows attached to `POS 2 Purchase Receipt` so training resets leave zero orphaned private files.

---

### Task 1: Schema Updates & Private Proof File Support for Purchase Receipts

**Files:**
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_outlet/pos_2_outlet.json`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_purchase_receipt/pos_2_purchase_receipt.json`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_purchase_order/pos_2_purchase_order.json`
- Modify: `ropi_pos_2/api/common.py` (`_PROOF_TARGET_DOCTYPES`)
- Modify: `ropi_pos_2/api/admin.py` (`TRANSACTION_PROOF_DOCTYPES`, `OUTLET_HQ_FIELDS`, `_apply_outlet_fields`, `_serialize_outlet_doc`)
- Test: `ropi_pos_2/ropi_pos_2/tests/test_inventory_mode.py`

**Interfaces:**
- Produces:
  - `POS 2 Outlet.hq_webhook_secret` (`Password`), serialized only as boolean `has_hq_webhook_secret` in `_serialize_outlet_doc(..., include_hq=True)`.
  - `POS 2 Purchase Receipt.proof_file` (`Data`), `skip_stock_update` (`Check`, default `0`).
  - `POS 2 Purchase Order.shortage_closed` (`Check`, default `0`), `shortage_close_reason` (`Small Text`), `shortage_closed_by` (`Link` → `User`), `shortage_closed_at` (`Datetime`).
  - `reattach_outlet_file(outlet, file_url, "POS 2 Purchase Receipt", name, purpose="proof")` accepted by `api/common.py`.
  - `reset_training_data` deletes private `File` docs attached to `POS 2 Purchase Receipt`.

- [ ] **Step 1: Add DocType fields and update proof allowlists**
  - Add `hq_webhook_secret` (`Password`) to `pos_2_outlet.json`.
  - Add `proof_file` (`Data`) and `skip_stock_update` (`Check`, default `0`) to `pos_2_purchase_receipt.json`.
  - Add `shortage_closed`, `shortage_close_reason`, `shortage_closed_by`, `shortage_closed_at` to `pos_2_purchase_order.json`.
  - Add `"POS 2 Purchase Receipt"` to `_PROOF_TARGET_DOCTYPES` in `ropi_pos_2/api/common.py` and `TRANSACTION_PROOF_DOCTYPES` in `ropi_pos_2/api/admin.py`.
  - Handle `hq_webhook_secret` write/clear and `has_hq_webhook_secret` serialization in `ropi_pos_2/api/admin.py` (never returning the secret plaintext).
- [ ] **Step 2: Run bench migrate on `erp.localhost`**
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost migrate`
  - Expected: Exit code 0; new columns exist on `tabPOS 2 Outlet`, `tabPOS 2 Purchase Receipt`, `tabPOS 2 Purchase Order`.

---

### Task 2: Simple Mode PO Receipt Confirmation, Shortage Close & Proof Photo Backend

**Files:**
- Modify: `ropi_pos_2/api/purchasing.py` (`create_purchase_receipt`, `_parse_receipt_payload`, `_serialize_purchase_receipt`, `_serialize_purchase_order`, `close_po_with_shortage`)
- Test: `ropi_pos_2/ropi_pos_2/tests/test_inventory_mode.py`

**Interfaces:**
- Consumes: Task 1 schema fields & `reattach_outlet_file(..., purpose="proof")`.
- Produces:
  - `create_purchase_receipt(outlet: str, data: dict | str) -> dict`:
    - When `enable_inventory == 0`: requires `purchase_order` (standalone raises `ValidationError`), sets `skip_stock_update = 1`, skips `apply_stock_movements` (zero stock/HPP mutation), updates `po_item.received_qty`, `po.receipt_status` (`Sebagian`/`Penuh`), sets `po.status = "Completed"` when full, requires non-empty `notes` if any PO line still has remaining > 0 after this receipt, validates & reattaches optional `proof_file`.
    - When `enable_inventory == 1`: full stock/HPP movement behavior unchanged + optional `proof_file`.
  - `close_po_with_shortage(outlet: str, name: str, reason: str) -> dict` (`@frappe.whitelist(methods=["POST"])`, `ROLE_MANAGER`):
    - Requires `po.status == "Ordered"`, `po.receipt_status == "Sebagian"`, non-empty `reason`; sets `status = "Completed"`, `shortage_closed = 1`, `shortage_close_reason`, `shortage_closed_by`, `shortage_closed_at`.
  - Serialized PO `receipts` array includes `notes`, `proof_file`, `skip_stock_update`, `created_by_name`; PO header includes `shortage_closed`, `shortage_close_reason`, `shortage_closed_by`, `shortage_closed_at`.

- [ ] **Step 1: Write failing tests in `test_inventory_mode.py`**
  - `test_simple_mode_po_receipt_proof_partial_shortage_and_close`:
    - Standalone receipt still blocked (`417`) when `enable_inventory == 0`.
    - PO-linked partial receipt without `notes` fails with `ValidationError`.
    - PO-linked partial receipt with `notes` + `proof_file` succeeds (`skip_stock_update == 1`), leaves `POS 2 Product.current_stock` and `POS 2 Stock Ledger` untouched, sets `po.receipt_status == "Sebagian"` and `po.status == "Ordered"`.
    - `close_po_with_shortage` transitions PO to `Completed` with `shortage_closed == 1` and audit fields populated.
    - Full PO-linked receipt on a second PO auto-completes (`status == "Completed"`, `receipt_status == "Penuh"`) with zero stock mutation.
    - `reset_training_data` cleans up private receipt `proof_file`.
- [ ] **Step 2: Run targeted test to confirm FAIL**
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_inventory_mode`
- [ ] **Step 3: Implement backend changes in `ropi_pos_2/api/purchasing.py`**
- [ ] **Step 4: Re-run `test_inventory_mode` and `test_purchasing_api` to confirm PASS**

---

### Task 3: 3-Layer Real-Time HQ PO Status Sync, Remote REST Price Lock & Connection Test

**Files:**
- Create: `ropi_pos_2/hq_sync_jobs.py`
- Modify: `ropi_pos_2/hooks.py` (`scheduler_events`, `doc_events`)
- Modify: `ropi_pos_2/api/purchasing.py` (`_apply_authoritative_hq_prices`, `receive_hq_so_webhook`, `_extract_outlet_hq_secrets`)
- Modify: `ropi_pos_2/api/admin.py` (`test_hq_connection`)
- Test: `ropi_pos_2/ropi_pos_2/tests/test_hq_po_lifecycle.py`

**Interfaces:**
- Consumes: Task 1 (`hq_webhook_secret`), existing `hq_bridge.pull_purchase_order_hq_status`, `hq_bridge.fetch_hq_items_by_codes`, `hq_bridge.list_hq_warehouses`, `hq_bridge.list_hq_catalog_items`.
- Produces:
  - `ropi_pos_2.hq_sync_jobs.sync_open_hq_purchase_orders(limit: int = 50) -> dict`: returns `{checked, updated, failed}`.
  - `ropi_pos_2.hq_sync_jobs.on_erpnext_hq_doc_change(doc, method: str | None = None) -> None`: handles `Sales Order`, `Delivery Note`, `Sales Invoice` in `Same-Site` mode (no-op if not `Same-Site` or table missing).
  - `ropi_pos_2.api.purchasing.receive_hq_so_webhook(outlet: str, sales_order: str) -> dict` (`@frappe.whitelist(allow_guest=True, methods=["POST"])`): verifies `X-POS2-Webhook-Secret` via `hmac.compare_digest` against `hq_webhook_secret`, performs server-side `pull_purchase_order_hq_status`.
  - `ropi_pos_2.api.admin.test_hq_connection(outlet: str) -> dict` (`@frappe.whitelist(methods=["POST"])`, Global Admin): returns `{ok, mode, warehouse_count, sample_item_count, price_list, error}`.
  - `_apply_authoritative_hq_prices(..., fail_closed: bool)`: runs for both `Same-Site` and `Remote REST API`; raises `ValidationError` on `submit=1` if HQ price lookup fails.

- [ ] **Step 1: Write failing tests in `test_hq_po_lifecycle.py`**
  - `test_remote_rest_authoritative_hq_price_lock_and_fail_closed`
  - `test_receive_hq_so_webhook_secret_validation_and_pull`
  - `test_sync_open_hq_purchase_orders_and_samesite_doc_hook`
  - `test_admin_test_hq_connection`
- [ ] **Step 2: Run targeted test to confirm FAIL**
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_hq_po_lifecycle`
- [ ] **Step 3: Implement `ropi_pos_2/hq_sync_jobs.py`, `hooks.py`, `api/purchasing.py`, and `api/admin.py`**
- [ ] **Step 4: Re-run `test_hq_po_lifecycle` and `test_hq_catalog_bridge` to confirm PASS**

---

### Task 4: Frontend SPA — Simple Mode vs Full Inventory PO Pipeline, Proof Confirm Sheet, Auto-Pull on Open & Outlet HQ Test

**Files:**
- Create: `POS/src/components/purchasing/PoConfirmReceiptDialog.vue`
- Modify: `POS/src/router/index.js` (`requiresInventory: true` on `/purchasing/payables`)
- Modify: `POS/src/components/layout/AppShell.vue` (verify payables link gated by `requiresInventory`)
- Modify: `POS/src/pages/PurchasingOrdersPage.vue` (Simple vs Full columns incl. `hq_delivery_status`, auto-pull on detail open if stale > 30s, wire confirm receipt + shortage close + proof upload)
- Modify: `POS/src/components/purchasing/PoDetailDialog.vue` (Simple Mode hides payment & shows Confirm Receipt + Shortage Close + Bukti Terima history with proof link; Full Inventory shows Delivery, Receipts, Payment)
- Modify: `POS/src/components/purchasing/ReceiptCreateDialog.vue` (add optional proof photo upload)
- Modify: `POS/src/pages/OutletsPage.vue` (`hq_webhook_secret` field + `Test Koneksi HQ` button)
- Modify: `POS/src/utils/i18n.js` (Indonesian labels for all new strings)
- Test: `POS/src/__tests__/purchasingPages.test.js`, `POS/src/__tests__/router.test.js`, `POS/src/__tests__/adminPages.test.js`, `POS/src/__tests__/appShell.test.js`

**Interfaces:**
- Consumes: Task 2 (`create_purchase_receipt` with `proof_file`, `close_po_with_shortage`) and Task 3 (`test_hq_connection`, `hq_webhook_secret`).
- Produces: Complete SPA UI & Vitest regression coverage.

- [ ] **Step 1: Add/update failing Vitest specs** for:
  - `/purchasing/payables` blocked in Simple Mode (`router.test.js` & `appShell.test.js`).
  - Simple Mode PO table hides Payment/Delivery/Receipt columns; Full Inventory table shows Delivery, Receipt, Payment (`purchasingPages.test.js`).
  - Simple Mode PO detail opens `PoConfirmReceiptDialog`, requires notes when short, supports proof upload, calls `close_po_with_shortage`, and auto-pulls stale HQ PO on open (`purchasingPages.test.js`).
  - `OutletsPage` renders `Test Koneksi HQ` button and calls `ropi_pos_2.api.admin.test_hq_connection` (`adminPages.test.js`).
- [ ] **Step 2: Run Vitest to confirm FAIL**
  - Run: `npm.cmd run test:run -- --maxWorkers=4` in `POS/`
- [ ] **Step 3: Implement frontend changes across router, pages, dialogs, and i18n**
- [ ] **Step 4: Run Vitest + Vite production build (`npm.cmd run build`) and confirm 100% PASS**

---

### Task 5: ERPNext Master Data UOM Fix & End-to-End Verification

**Files:**
- Live ERPNext DB (`erp.localhost`): `Item.sales_uom` for `BB260050`–`BB260054` (`Pack`), `BB26009` (`Botol`)
- Scratch E2E script: `e2e_live.mjs` (extend with Simple Mode PO receipt proof, shortage close, auto-pull & webhook check)

- [ ] **Step 1: Update `sales_uom` on the 6 ERPNext items on `erp.localhost`** and verify `list_hq_catalog_items("CUST-260161")` returns `Pack`/`Botol` with converted rates (`BB260050` ~34,006/Pack, `BB260051` ~58,486/Pack, `BB260052` ~113,514/Pack, `BB260053` ~218,378/Pack, `BB260054` 117,351/Pack, `BB26009` 9,000/Botol).
- [ ] **Step 2: Restart Docker backend + clear cache** (`docker restart frappe16-backend-1` + `bench --site erp.localhost clear-cache`).
- [ ] **Step 3: Run full verification suite**:
  - Frappe backend tests (`test_inventory_mode`, `test_hq_po_lifecycle`, `test_purchasing_api`, `test_admin_api`).
  - Vitest (`npm.cmd run test:run -- --maxWorkers=4`) + `npm.cmd run build`.
  - Live HTTP E2E against `http://localhost:8080` covering all new endpoints + clean `TRN-01` & `CUST-260161` post-run check.
