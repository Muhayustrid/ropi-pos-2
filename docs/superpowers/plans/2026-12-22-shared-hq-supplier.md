# Shared HQ Supplier (`PT. JUARA ROTI INDONESIA`) & `Allowed To Transact With` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add ERPNext-style global/shared suppliers with an `Allowed To Transact With` (`allowed_outlets`) outlet table, auto-seeded default **`PT. JUARA ROTI INDONESIA`** HQ supplier auto-enrolled for FRC outlets, full security/purchasing isolation, and row-click `FormPageSheet` UI.

**Architecture:** Introduce child DocType `POS 2 Supplier Outlet` and `is_global` + `allowed_outlets` on `POS 2 Supplier` (with `outlet` optional for global rows), centralize global supplier validation and default HQ seeding in a new focused module `ropi_pos_2/suppliers.py`, update `security.py`, purchasing DocTypes, `purchasing.py`, `admin.py`, and `install.py`, and upgrade `PurchasingSuppliersPage.vue` with scope badges and an `Allowed To Transact With` checklist for Global Admin.

**Tech Stack:** Frappe v16 (Python, MariaDB), Vue 3 + Vite + Vitest.

**Spec:** `docs/superpowers/specs/2026-12-22-shared-hq-supplier-design.md`

## Global Constraints
- Zero modifications to ERPNext core or JURI GROUP ERPNext inventory/accounting tables.
- Keep `required_apps = []`.
- All purchasing transactions (`PO`, `Receipt`, `Payment`, `Payables`) remain 100% isolated per outlet.
- Managers see only global suppliers allowed for their outlet, strictly read-only, without leaking other outlet codes.
- All UI copy in Indonesian; code/comments/plans in English.
- Do not commit or push without explicit user authorization.

## Review Focus
1. **Manager privacy & write bypass:** Manager calling `list_suppliers(outlet, include_all_global=1)` must NOT see disallowed global suppliers or other outlets' codes in `allowed_outlets`; calling `save_supplier` or `delete_supplier` on a global supplier must raise `PermissionError`.
2. **Revoked global supplier with in-flight PO:** Unchecking an outlet from `PT. JUARA ROTI INDONESIA` must block NEW POs/standalone receipts/payments for that outlet while allowing existing `Ordered` POs to complete Receipts, Payments, and keep displaying `PT. JUARA ROTI INDONESIA` in list/detail views.
3. **Flipping `is_global` on edit:** Trying to convert an existing local supplier to global or global to local via `save_supplier` must fail cleanly (`ValidationError`).
4. **Idempotent seeding respecting manual removal:** Running `ensure_default_hq_supplier(seed_existing_frc=True)` again on migrate must NOT create a duplicate or re-add an FRC outlet that Global Admin manually removed; reactivating an already-existing FRC outlet must likewise respect manual removal.
5. **Global supplier deletion safety:** `delete_supplier` on a global supplier referenced by ANY outlet's PO/Receipt/Payment must archive (`is_active = 0`), not hard-delete.

---

### Task 1: Schema, `ropi_pos_2/suppliers.py`, Security & DocType Validation

**Files:**
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_supplier_outlet/__init__.py`
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_supplier_outlet/pos_2_supplier_outlet.json`
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_supplier_outlet/pos_2_supplier_outlet.py`
- Create: `ropi_pos_2/suppliers.py`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_supplier/pos_2_supplier.json`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_supplier/pos_2_supplier.py`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_purchase_order/pos_2_purchase_order.py`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_purchase_receipt/pos_2_purchase_receipt.py`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_purchase_payment/pos_2_purchase_payment.py`
- Modify: `ropi_pos_2/security.py`
- Modify: `ropi_pos_2/install.py`

**Interfaces:**
- Produces (`ropi_pos_2/suppliers.py`):
  - `DEFAULT_HQ_SUPPLIER_NAME = "PT. JUARA ROTI INDONESIA"`
  - `is_supplier_allowed_for_outlet(supplier_row, outlet: str, *, allow_revoked_global: bool = False) -> bool`
  - `validate_supplier_for_outlet(outlet: str, supplier: str | None, field_label: str = "Supplier", *, allow_revoked_global: bool = False) -> None`
  - `get_allowed_global_supplier_names(outlet: str) -> list[str]`
  - `get_supplier_allowed_outlets_map(supplier_names: list[str]) -> dict[str, list[str]]`
  - `ensure_default_hq_supplier(auto_allow_outlet: str | None = None, *, seed_existing_frc: bool = False) -> str | None`

- [ ] **Step 1:** Create `POS 2 Supplier Outlet` child DocType files (`__init__.py`, `.json`, `.py`) mirroring `POS 2 User Access Outlet`.
- [ ] **Step 2:** Update `pos_2_supplier.json` (`outlet` `reqd: 0`, add `is_global` `Check` `set_only_once: 1` and `allowed_outlets` `Table` → `POS 2 Supplier Outlet`) and `pos_2_supplier.py` (`validate` handling global vs local uniqueness, deduplicating `allowed_outlets`, adding index on `is_global` and `POS 2 Supplier Outlet.outlet`).
- [ ] **Step 3:** Create `ropi_pos_2/suppliers.py` implementing all exported helpers above.
- [ ] **Step 4:** Update `pos_2_purchase_order.py`, `pos_2_purchase_receipt.py`, and `pos_2_purchase_payment.py` to use `validate_supplier_for_outlet(...)` with `allow_revoked_global` for existing POs / PO-linked receipts / PO-or-receipt-linked payments.
- [ ] **Step 5:** Update `ropi_pos_2/security.py` (`get_permission_query_conditions` and `has_permission`) so Managers can read allowed global suppliers and never write them, while Global Admin has full access and Cashiers remain denied.
- [ ] **Step 6:** Wire `ensure_default_hq_supplier(seed_existing_frc=True)` into `ropi_pos_2/install.py` (`after_install`, `after_migrate`) and run `bench --site erp.localhost migrate`.

---

### Task 2: Purchasing & Admin API Endpoints + Backend Integration Tests

**Files:**
- Modify: `ropi_pos_2/api/purchasing.py`
- Modify: `ropi_pos_2/api/admin.py`
- Create: `ropi_pos_2/ropi_pos_2/tests/test_shared_hq_supplier.py`

**Interfaces:**
- Consumes: `ropi_pos_2/suppliers.py` helpers.
- Produces:
  - `purchasing.list_suppliers(outlet, search=None, include_inactive=0, include_all_global=0) -> list[dict]` (each row adds `is_global`, `allowed_outlets`, `allowed_outlet_count`, `can_edit`).
  - `purchasing.save_supplier(outlet, data) -> dict` (Global Admin can create/edit global suppliers + `allowed_outlets`; forbids flipping `is_global` on existing docs).
  - `purchasing.delete_supplier(outlet, name) -> dict` (Global Admin only for global suppliers, scanning cross-outlet references).

- [ ] **Step 1:** Update `ropi_pos_2/api/purchasing.py` (`SUPPLIER_FIELDS`, `list_suppliers`, `save_supplier`, `delete_supplier`, `_require_outlet_supplier`, `_validate_optional_outlet_supplier`, `_fetch_supplier_names`, and callers across PO/Receipt/Payment/Payables).
- [ ] **Step 2:** Update `ropi_pos_2/api/admin.py` (`set_frc_outlet_access` calling `ensure_default_hq_supplier(auto_allow_outlet=doc.name)` on `action == "created"`, and `duplicate_outlet_catalog` filtering local suppliers `is_global = 0`).
- [ ] **Step 3:** Write comprehensive integration tests in `ropi_pos_2/ropi_pos_2/tests/test_shared_hq_supplier.py` covering all 5 Review Focus items + full FRC PO/Receipt/Payment lifecycle with `PT. JUARA ROTI INDONESIA`.
- [ ] **Step 4:** Run `test_shared_hq_supplier`, `test_frc_outlets`, `test_hq_po_lifecycle`, `test_master_doctypes`, `test_catalog_extensions_api`, and `test_purchasing_api` sequentially on `erp.localhost`.

---

### Task 3: Frontend UI (`PurchasingSuppliersPage.vue` + `i18n.js`) & Vitest + Live Deploy

**Files:**
- Modify: `POS/src/utils/i18n.js`
- Modify: `POS/src/pages/PurchasingSuppliersPage.vue`
- Modify: `POS/src/__tests__/paymentPromoCustomerPages.test.js`

- [ ] **Step 1:** Add Indonesian i18n strings in `POS/src/utils/i18n.js` for global scope badges (`Global`, `Lokal`, `Cakupan`), `Supplier Global (Lintas Outlet)`, `Diizinkan Bertransaksi Dengan`, quick actions (`Pilih Semua Outlet FRC`, `Hapus Semua`), and manager read-only banner.
- [ ] **Step 2:** Update `POS/src/pages/PurchasingSuppliersPage.vue`:
  - Remove inline `Aksi` column; open `FormPageSheet` on `@row-click`.
  - Add `Cakupan` column showing `Global (N outlet)` / `Global` vs `Lokal`.
  - For Global Admin (`auth.isGlobalAdmin`): fetch `list_suppliers(..., include_all_global: 1)`, load outlets via `admin.list_outlets` for the `Diizinkan Bertransaksi Dengan` checklist (search + `Pilih Semua Outlet FRC` + `Hapus Semua` + outlet rows with `FRC` badge), and show `Hapus` in sheet header.
  - For Manager on global supplier (`!form.can_edit`): read-only form with info banner and `Tutup` button only.
- [ ] **Step 3:** Update & expand Vitest tests in `POS/src/__tests__/paymentPromoCustomerPages.test.js` covering row-click sheet, Global Admin `is_global` + `allowed_outlets` + `Pilih Semua Outlet FRC`, and Manager read-only global view.
- [ ] **Step 4:** Run full Vitest suite (`npm.cmd run test:run -- --maxWorkers=4`), production build (`npm.cmd run build`), restart backend + `bench clear-cache`, verify live `PT. JUARA ROTI INDONESIA` seed on `erp.localhost` and HTTP `200` on local + tunnel, and update `PROJECT_STATE.md`.
