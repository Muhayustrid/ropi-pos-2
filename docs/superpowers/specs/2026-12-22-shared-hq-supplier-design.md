# Shared HQ Supplier (`PT. JUARA ROTI INDONESIA`) & `Allowed To Transact With` Design

**Date:** 2026-12-22  
**Status:** Draft (pending user review)  
**Scope:** `ropi_pos_2` backend + `POS` frontend SPA (zero modifications to ERPNext core or JURI GROUP ERPNext inventory/accounting)

---

## 1. Objective & Problem Statement

Currently `POS 2 Supplier` requires a single `outlet` (`reqd: 1`, `set_only_once: 1`), so every newly activated FRC outlet starts with zero suppliers and requires manual entry of `PT. JUARA ROTI INDONESIA` (`is_hq_supplier = 1`) one outlet at a time.

**Goal:**
- Provide a single default global HQ supplier master **`PT. JUARA ROTI INDONESIA`** (`is_global = 1`, `is_hq_supplier = 1`) using an ERPNext-style **`Allowed To Transact With`** (`allowed_outlets`) child table so Global Admin manages one master record and controls which outlets may transact with it.
- Automatically enroll all existing FRC outlets on migration and automatically append newly activated FRC outlets when Global Admin activates them in `Admin → Outlet, HQ & Training`, while allowing Global Admin to check/uncheck any outlet manually at any time.
- Allow Global Admin to create additional global/shared suppliers if needed, while Outlet Managers continue to create/edit/delete their own local outlet suppliers and view allowed global suppliers read-only.
- Keep all purchasing transactions (`POS 2 Purchase Order`, `POS 2 Purchase Receipt`, `POS 2 Purchase Payment`) and payables 100% isolated per outlet.

---

## 2. Data Model

### 2.1 New Child DocType: `POS 2 Supplier Outlet`
- `module`: `Ropi POS 2`
- `istable`: `1`
- `editable_grid`: `1`
- `fields`:
  - `outlet`: `Link` → `POS 2 Outlet`, `reqd: 1`, `in_list_view: 1`, `label: "Outlet"`

### 2.2 Updated DocType: `POS 2 Supplier`
- `outlet`: `Link` → `POS 2 Outlet`, **`reqd: 0`** (changed from `1`), `set_only_once: 1`. Required when `is_global = 0`; forced empty (`None`) when `is_global = 1`.
- `is_global`: `Check`, `default: "0"`, `set_only_once: 1`, `label: "Is Global Supplier"`.
- `allowed_outlets`: `Table`, `options: "POS 2 Supplier Outlet"`, `depends_on: "eval:doc.is_global"`, `label: "Allowed To Transact With"`.
- Existing fields (`supplier_name`, `phone`, `address`, `notes`, `is_hq_supplier`, `is_active`) remain unchanged.

### 2.3 Validation Rules (`POS2Supplier.validate`)
- Normalize `supplier_name` and `phone` (`.strip()`).
- **When `cint(self.is_global) == 1`:**
  - Force `self.outlet = None`.
  - Validate case-insensitive uniqueness of `supplier_name` across all global suppliers (`is_global = 1`, excluding `self.name`).
  - Deduplicate `self.allowed_outlets` by `outlet` (preserving order) and verify each referenced `POS 2 Outlet` exists.
- **When `cint(self.is_global) == 0`:**
  - Require non-empty `self.outlet`.
  - Clear `self.allowed_outlets = []`.
  - Preserve `validate_unique_per_outlet(self, "supplier_name", "Nama supplier")` (case-insensitive per outlet).
- `on_doctype_update()` keeps `frappe.db.add_unique("POS 2 Supplier", ["outlet", "supplier_name"])` (valid for local rows) and adds an index on `POS 2 Supplier.is_global` plus index on `POS 2 Supplier Outlet.outlet`.

### 2.4 Default HQ Supplier Seeding & FRC Auto-Enrollment
Helper `ensure_default_hq_supplier(auto_allow_outlet: str | None = None, *, seed_existing_frc: bool = False)` in `ropi_pos_2/suppliers.py` (new focused module):
1. Guard if `POS 2 Supplier` or `POS 2 Supplier Outlet` DocTypes are not installed yet.
2. Locate existing default HQ global supplier: first `POS 2 Supplier` where `is_global = 1` and `is_hq_supplier = 1` (ordered by `creation asc`, `limit=1`).
3. If none exists:
   - Insert `POS 2 Supplier` with `supplier_name = "PT. JUARA ROTI INDONESIA"`, `is_global = 1`, `is_hq_supplier = 1`, `is_active = 1`.
   - Populate `allowed_outlets` with all active FRC outlets (`is_active = 1` and (`hq_customer_name` non-empty or `hq_bridge_mode != 'Off'`)).
4. If `seed_existing_frc=True` (only on initial creation in `after_migrate` / `after_install`): ensure active FRC outlets are enrolled when creating the default record (do not re-add outlets if the default record already exists, preserving manual admin removals).
5. If `auto_allow_outlet` is supplied (called from `admin.set_frc_outlet_access` when `action == "created"`): append `auto_allow_outlet` to `allowed_outlets` if not already present and save (`ignore_permissions=True`).
6. Legacy per-outlet HQ suppliers (e.g., `Pusat ROPI (HQ)` in `OUT-DLG`) are untouched so historical transactions remain intact.
7. Wire `ensure_default_hq_supplier(seed_existing_frc=True)` into `ropi_pos_2/install.py` (`after_install` and `after_migrate`).

---

## 3. Security, Permissions & Purchasing Isolation

### 3.1 Frappe Permission Layer (`ropi_pos_2/security.py`)
- `get_permission_query_conditions` for `POS 2 Supplier`:
  - Global Admin (`is_global_admin`): unrestricted (`""`).
  - Cashier (`role_level < Manager`) or no outlets: `"1=0"`.
  - Manager:
    ```sql
    (
      (`tabPOS 2 Supplier`.is_global = 0 AND `tabPOS 2 Supplier`.outlet IN (...))
      OR (
        `tabPOS 2 Supplier`.is_global = 1
        AND EXISTS (
          SELECT 1 FROM `tabPOS 2 Supplier Outlet` so
          WHERE so.parent = `tabPOS 2 Supplier`.name
            AND so.parenttype = 'POS 2 Supplier'
            AND so.outlet IN (...)
        )
      )
    )
    ```
- `has_permission` for `POS 2 Supplier`:
  - Global Admin: full read & write (`True`).
  - Manager:
    - If `cint(doc.get("is_global")) == 1`: allow **`read` only** when at least one of the manager's outlets is in `POS 2 Supplier Outlet` for `doc.name`; deny all `WRITE_PTYPES` (`create`, `write`, `delete`, `submit`, `cancel`).
    - If `cint(doc.get("is_global")) == 0`: unchanged outlet-scoped read/write rules.

### 3.2 Transaction Validation (`ropi_pos_2/suppliers.py` & Purchasing DocTypes)
Add shared helper `validate_supplier_for_outlet(outlet: str, supplier: str | None, field_label: str = "Supplier", *, allow_revoked_global: bool = False)`:
- If `supplier` is empty, return.
- Fetch `["name", "outlet", "is_global", "is_active"]` for `POS 2 Supplier`.
- If missing, let Frappe link validation handle (or throw `DoesNotExistError` in API helpers).
- If `cint(row.is_global) == 0`: require `row.outlet == outlet` (exact existing behavior).
- If `cint(row.is_global) == 1`:
  - If `allow_revoked_global=True`: allow (used only for existing documents whose supplier was not changed, or Receipts/Payments linked to an existing PO of the same outlet that already references this supplier).
  - Otherwise: require `frappe.db.exists("POS 2 Supplier Outlet", {"parent": row.name, "parenttype": "POS 2 Supplier", "outlet": outlet})`. If absent, throw `frappe.ValidationError` (`"Supplier global ini tidak diizinkan bertransaksi dengan outlet {outlet}."`).

Apply in:
- `POS2PurchaseOrder.validate()`: call `validate_supplier_for_outlet(self.outlet, self.supplier, "Supplier", allow_revoked_global=(not self.is_new() and not self.has_value_changed("supplier")))`.
- `POS2PurchaseReceipt.validate()`: call `validate_supplier_for_outlet(self.outlet, self.supplier, "Supplier", allow_revoked_global=bool(self.purchase_order))` (the existing check `po.supplier == self.supplier` already guarantees the supplier matches the outlet's PO).
- `POS2PurchasePayment.validate()`: call `validate_supplier_for_outlet(self.outlet, self.supplier, "Supplier", allow_revoked_global=bool(self.purchase_order or self.purchase_receipt))` (existing checks enforce supplier equality with PO/Receipt of the same outlet).

### 3.3 Purchasing API Updates (`ropi_pos_2/api/purchasing.py`)
- **`list_suppliers(outlet, search=None, include_inactive=0, include_all_global=0)`**:
  - Requires `ROLE_MANAGER` access on `outlet` (unchanged).
  - Returns local suppliers for `outlet` **plus**:
    - For **Global Admin** when `include_all_global=1` (used by `Admin → Supplier` page): **all** global suppliers (even those that do not yet include `outlet` in `allowed_outlets`), so Global Admin can manage every global supplier regardless of which outlet is selected in the header.
    - Otherwise (dropdowns in PO/Receipt/Payment/Payables, and all Manager requests): only global suppliers whose `allowed_outlets` includes `outlet`.
  - Applies `search` (`supplier_name` or `phone`) and `include_inactive` filter across both sets, sorted cleanly (global HQ first or alphabetical by `supplier_name`, `name`).
  - Each serialized supplier row includes:
    - Existing fields (`name`, `outlet`, `supplier_name`, `phone`, `address`, `notes`, `is_hq_supplier`, `is_active`, `creation`, `modified`)
    - `is_global` (`0` or `1`)
    - `allowed_outlets` (list of outlet codes: for Global Admin returns all allowed outlet codes; for Manager returns `[outlet]` if allowed, never leaking other outlet codes!)
    - `allowed_outlet_count` (int; only populated for Global Admin or omitted/1 for Manager so other outlets aren't leaked)
    - `can_edit` (`1` for Global Admin or local supplier; `0` for Manager viewing a global supplier)
- **`save_supplier(outlet, data)`**:
  - Checks `is_global`:
    - Creating a global supplier (`is_global=1` without `name`) or editing an existing global supplier (`doc.is_global == 1`): requires `require_global_admin()`. Sets `allowed_outlets` from `payload["allowed_outlets"]` (list of outlet codes, validated & deduplicated). Disallows flipping `is_global` on an existing record (`set_only_once`).
    - Creating/editing a local supplier (`is_global=0`): unchanged Manager-scoped outlet flow.
- **`delete_supplier(outlet, name)`**:
  - If target supplier has `is_global == 1`: requires `require_global_admin()`; reference checks scan across all outlets for `POS 2 Purchase Order`, `POS 2 Purchase Receipt`, `POS 2 Purchase Payment` (`delete_or_archive` archives to `is_active = 0` if referenced anywhere).
  - If local (`is_global == 0`): unchanged outlet-scoped behavior.
- **Purchasing queries & label maps**:
  - Replace `_validate_optional_outlet_doc(clean_outlet, "POS 2 Supplier", supplier, "Supplier")` in `list_purchase_orders`, `list_purchase_receipts`, `list_purchase_payments`, `list_payables` with `_validate_optional_outlet_supplier(clean_outlet, supplier)` allowing local outlet suppliers OR global suppliers (including historical global suppliers referenced in that outlet's docs).
  - Replace `_require_outlet_supplier(outlet, supplier)` (used by `save_purchase_order`, `create_purchase_receipt`, `record_purchase_payment`) to accept local suppliers of `outlet` OR active global suppliers whose `allowed_outlets` includes `outlet` (and allow revoked global suppliers when creating a receipt/payment linked to an existing PO/Receipt of `outlet`).
  - Replace `_fetch_label_map("POS 2 Supplier", outlet, ...)` calls with `_fetch_supplier_names(outlet, names)` that queries matching `POS 2 Supplier` rows where `(outlet = clean_outlet OR is_global = 1)` so historical global supplier names always render properly even if later unchecked from `allowed_outlets`.

### 3.4 Admin Isolation (`ropi_pos_2/api/admin.py`)
- `set_frc_outlet_access`: when `action == "created"`, call `ensure_default_hq_supplier(auto_allow_outlet=doc.name)`.
- `duplicate_outlet_catalog`: `_copy_simple_masters` already filters `{"outlet": src}`, which naturally excludes `is_global = 1` (whose `outlet` is `None`); add explicit `"is_global": 0` filter for clarity and safety.
- `reset_training_outlet`: already filters `{"outlet": clean_outlet}` so global suppliers are never touched; also remove `clean_outlet` from `POS 2 Supplier Outlet`? No — training outlets shouldn't be in FRC defaults anyway, and resetting training data should not alter global master config.

---

## 4. Frontend UI (`POS/src/pages/PurchasingSuppliersPage.vue` & `i18n.js`)

### 4.1 Supplier List (`Admin → Supplier`)
- Remove inline `Aksi` column (consistent with Katalog & Outlets pages): clicking a row opens `FormPageSheet` directly (`@row-click="openEditDialog"`).
- Columns: `Nama Supplier` (with `HQ` badge when `is_hq_supplier`), `Cakupan` (`Global (N outlet)` badge for Admin / `Global` for Manager vs `Lokal`), `Telepon`, `Alamat`, `Status`.
- For Global Admin (`auth.isGlobalAdmin`):
  - Pass `include_all_global: 1` to `list_suppliers` so all global suppliers are always visible & manageable regardless of which outlet is active in the header.
  - Also allow opening `Admin → Supplier` even if viewing any outlet; load full outlet list via existing `ropi_pos_2.api.admin.list_outlets` (cached in page state when sheet opens) to populate the `Diizinkan Bertransaksi Dengan` selector.

### 4.2 Create / Edit / View Sheet (`FormPageSheet`)
- Header actions:
  - When `can_edit` (Global Admin or local supplier): `Hapus` (on existing record) + `Batal` + `Simpan`.
  - When Manager opens a global supplier (`!can_edit`): read-only view with info banner (*"Supplier global ini dikelola oleh Admin Pusat dan tidak dapat diubah dari level outlet."*) and `Tutup` button only.
- Scope controls (Global Admin only):
  - When creating a new supplier: checkbox **"Supplier Global (Lintas Outlet)"** (`form.is_global`). Read-only indicator when editing an existing supplier (`set_only_once`).
  - When `form.is_global` is active: show **`Diizinkan Bertransaksi Dengan` (*Allowed To Transact With*)** panel:
    - Search input to filter outlets by name/code.
    - Quick action buttons: **"Pilih Semua Outlet FRC"** (selects all active outlets with `hq_bridge_mode !== 'Off'` or `hq_customer_name`) and **"Hapus Semua"**.
    - Scrollable checklist of outlets showing `outlet_name`, `outlet_code`, and `FRC` badge (plus `Nonaktif` badge if inactive), showing live count badge (`N outlet dipilih`).
- PO / Receipt / Payment / Payables pages:
  - Continue calling `list_suppliers(outlet)` (with default `include_all_global=0`), so only suppliers permitted for that outlet appear in transaction dropdowns automatically. Zero changes needed in `PoFormDialog.vue` — choosing `PT. JUARA ROTI INDONESIA` (`is_hq_supplier = 1`) immediately activates the HQ catalog picker and HQ Warehouse selector (`Gudang Jakarta` / `Gudang Barang Jadi`).

---

## 5. Verification & Testing Strategy

### 5.1 Backend Tests (Frappe `bench run-tests`)
Add dedicated integration test module `ropi_pos_2/ropi_pos_2/tests/test_shared_hq_supplier.py` covering:
1. `ensure_default_hq_supplier` seeds `PT. JUARA ROTI INDONESIA` (`is_global=1`, `is_hq_supplier=1`) once idempotently and enrolls existing FRC outlets without re-adding manually removed outlets.
2. `set_frc_outlet_access(..., enabled=1)` on a new FRC customer automatically appends the new outlet to `PT. JUARA ROTI INDONESIA`'s `allowed_outlets`.
3. `list_suppliers` visibility & privacy: Global Admin sees all global suppliers with `include_all_global=1` and full `allowed_outlets`; Manager sees only global suppliers allowed for their outlet, with `can_edit=0` and zero leakage of other outlet codes; Manager cannot edit or delete global suppliers (`PermissionError`); Cashier remains denied.
4. End-to-end purchasing flow with shared global HQ supplier: allowed FRC outlet creates/submits PO (syncs HQ SO), creates Receipt, records Payment, sees `PT. JUARA ROTI INDONESIA` in `list_purchase_orders` / `list_purchase_receipts` / `list_purchase_payments` / `list_payables` and filters by supplier.
5. Disallowed outlet is blocked from creating a new PO/Receipt/Payment with the global supplier (`ValidationError` / `PermissionError`).
6. Revocation safety: after Global Admin removes an outlet from `allowed_outlets`, new POs are blocked, while an in-flight `Ordered` PO can still receive goods, record payment, and display `PT. JUARA ROTI INDONESIA` cleanly.
7. `delete_supplier` archives global supplier when referenced by any outlet's PO, and deletes when unreferenced; `duplicate_outlet_catalog` never duplicates global suppliers.
8. Update any existing tests in `test_master_doctypes.py` / `test_catalog_extensions_api.py` / `test_purchasing_api.py` affected by `POS 2 Supplier.outlet` becoming optional for global suppliers.

### 5.2 Frontend Tests (Vitest)
Update `POS/src/__tests__/purchasingPages.test.js` (or supplier tests) to cover:
- Row-click opens `FormPageSheet` without inline `Aksi` column.
- Global Admin sees `Cakupan` badge (`Global (N outlet)` / `Lokal`), toggles `Supplier Global`, uses **"Pilih Semua Outlet FRC"** & manual outlet checkboxes, and saves `is_global` + `allowed_outlets`.
- Manager sees allowed global supplier in read-only sheet (`can_edit = 0`, no Save/Delete) while still creating/editing/deleting local suppliers.

### 5.3 Live Verification
- `bench --site erp.localhost migrate` + `bench clear-cache` + container restart.
- Verify `PT. JUARA ROTI INDONESIA` is seeded with `CUST-260161` in `allowed_outlets` on `erp.localhost`.
- Build frontend (`npm.cmd run build`) and verify HTTP `200` on local + tunnel URLs.
