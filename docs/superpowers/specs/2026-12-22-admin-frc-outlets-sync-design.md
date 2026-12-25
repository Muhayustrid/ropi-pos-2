# Admin FRC Outlet Provisioning & Live ERPNext Customer Sync

**Date:** 2026-12-22  
**Status:** Draft for review  
**Scope:** Backend (`hooks.py`, `ropi_pos_2/api/admin.py`, new helper module `ropi_pos_2/frc_sync.py`) + Frontend (`POS/src/pages/OutletsPage.vue`, `POS/src/utils/i18n.js`) + automated backend & frontend tests.

---

## 1. Purpose & Requirements

ROPI POS 2 needs a way for Global Admins to decide which franchise (FRC) outlets use the application, sourced directly from ERPNext native `Customer` records, without manual re-entry:

1. **FRC-only source list:** Pull only ERPNext `Customer` records whose `customer_name` contains `FRC` (case-insensitive, e.g., `Jambi (FRC)`, `Harapan indah (FRC)`). Non-FRC customers — including `Outlet Reguler` and test records inside `Outlet Franchise` that lack `FRC` in `customer_name` (`Administrator`, `Hendra Aryadi`, `UOM Probe`) — must be excluded.
2. **Automatic live reflection of new ERPNext FRCs:** Whenever a new FRC customer is added (or renamed) in ERPNext native, it must appear automatically in ROPI POS 2's Admin FRC outlet list with zero manual sync step.
3. **Opt-in Admin control:** All FRC customers default to **not enabled** in ROPI POS 2 until a Global Admin activates them. Unactivated FRCs do not appear in the outlet switcher, user-access dropdowns, or transactions. Global Admins can activate or deactivate any FRC outlet in one click while keeping existing POS data intact.
4. **Strict ERPNext isolation:** All access to ERPNext `Customer` is strictly **read-only**. ROPI POS 2 must never write to `Customer` or any ERPNext inventory/accounting DocType, and must remain installable and functional on sites without ERPNext (`required_apps = []`).

---

## 2. Architecture Overview

We adopt a **Hybrid Live-Read + Lightweight Doc Event** architecture:

- **Live read (`list_frc_customers`):** Queries ERPNext `tabCustomer` live on every load, filtered to `UPPER(customer_name) LIKE '%FRC%'`, and left-joins in Python against `POS 2 Outlet` via `POS 2 Outlet.hq_customer_name == Customer.name`.
  - Guarantees any FRC customer created via ERPNext Desk, CSV import, or REST API appears immediately in Admin without background jobs or stale mirror rows.
  - Keeps `POS 2 Outlet` clean: unactivated FRCs do not pollute `POS 2 Outlet` with dozens of unused records.
- **One-click opt-in (`set_frc_outlet_access`):**
  - Activating an FRC customer creates a linked `POS 2 Outlet` on first activation (pre-configured with `hq_bridge_mode = "Same-Site"` and `hq_customer_name = Customer.name`), or re-activates the existing linked `POS 2 Outlet` (`is_active = 1`) without duplicating data.
  - Deactivating sets `is_active = 0` on the linked `POS 2 Outlet` while preserving all orders, shifts, catalog items, and stock history.
- **Lightweight ERPNext `Customer` hook (`doc_events["Customer"]`):**
  - On `on_update`: if the updated `Customer` is linked to a `POS 2 Outlet` (`hq_customer_name = doc.name`) and `doc.customer_name` changed, sync `POS 2 Outlet.outlet_name` to match `doc.customer_name`.
  - On `after_insert` / `on_update` / `on_trash`: if the customer is an FRC customer (or linked to a `POS 2 Outlet`), emit a lightweight realtime signal `frappe.publish_realtime("pos2_frc_customers_updated")` (non-blocking, best-effort).
  - Never auto-deactivates a live `POS 2 Outlet` when `Customer.disabled` is toggled in ERPNext (prevents mid-shift disruption); instead, surfaces an explicit `Nonaktif di ERPNext` warning badge in the Admin FRC tab.

No new fields or DocType migrations on `POS 2 Outlet` are required because `POS 2 Outlet.hq_customer_name` (`Data`, `permlevel: 1`) already links an outlet to its ERPNext `Customer.name` and is already used by `hq_bridge.py` for Same-Site Sales Order creation.

---

## 3. Data & Matching Rules

### 3.1 FRC Customer Predicate
A single shared helper `is_frc_customer_name(customer_name: str | None) -> bool` in `ropi_pos_2/frc_sync.py`:
- Returns `True` iff `"FRC"` appears in `(customer_name or "").upper()`.
- SQL query filter uses `UPPER(COALESCE(customer_name, '')) LIKE '%FRC%'` (via parameterized Frappe Query Builder / `frappe.get_all` with `["like", "%FRC%"]` verified case-insensitively in Python as well, ensuring consistent behavior across DB collations).

### 3.2 Outlet-to-Customer Linking
- Link key: `POS 2 Outlet.hq_customer_name == Customer.name` (exact string match after `.strip()`).
- Because `Customer.name` is the immutable primary key (e.g., `CUST-260204`), renaming `Customer.customer_name` (e.g., `Jambi (FRC)` -> `Jambi Kota (FRC)`) preserves the link.
- If multiple `POS 2 Outlet` rows happen to share the same `hq_customer_name` (legacy manual setup), deterministic resolution prefers an active non-training outlet first, then earliest `name`.

### 3.3 Auto-Generated `outlet_code` on First Activation
Helper `derive_frc_outlet_code(customer_id: str, customer_name: str) -> str`:
1. Normalize `candidate = normalize_code(customer_id)` (e.g., `CUST-260204`).
2. If `candidate` matches `^[A-Z0-9][A-Z0-9_-]{1,23}$` and does not already exist as a `POS 2 Outlet.name`, use `candidate`.
3. Otherwise build a clean ASCII slug from `customer_name` (stripping `(FRC)` / `FRC`, collapsing non-alphanumerics to `-`), prefixed with `FRC-` and truncated to 20 chars (fallback `FRC-OUTLET`).
4. If that code already exists in `POS 2 Outlet`, append `-2`, `-3`, ... until unique.

### 3.4 Default Values on First Activation
When `set_frc_outlet_access(customer, enabled=1)` inserts a new `POS 2 Outlet`:
- `outlet_code`: `derive_frc_outlet_code(customer.name, customer.customer_name)`
- `outlet_name`: `customer.customer_name.strip()`
- `phone`: `(customer.mobile_no or "").strip()`
- `is_active`: `1`
- `is_training`: `0`
- `hq_bridge_mode`: `"Same-Site"`
- `hq_customer_name`: `customer.name`

All other operational defaults (`receipt_paper_width = "58mm"`, `require_shift = 1`, etc.) come from `POS 2 Outlet` DocType defaults.

---

## 4. Backend Design

### 4.1 New Module: `ropi_pos_2/frc_sync.py`
Focused, self-contained module owning ERPNext `Customer` read-only inspection and hook handling:
- `has_erpnext_customer_doctype() -> bool`: checks `bool(frappe.db.exists("DocType", "Customer"))`.
- `is_frc_customer_name(customer_name: str | None) -> bool`
- `derive_frc_outlet_code(customer_id: str, customer_name: str) -> str`
- `fetch_frc_customers(search: str = "") -> list[dict]`:
  - Returns `[]` if `not has_erpnext_customer_doctype()`.
  - Queries `Customer` fields `["name", "customer_name", "customer_group", "territory", "mobile_no", "disabled"]` ordered by `customer_name asc, name asc`.
  - Applies `is_frc_customer_name(row.customer_name)` and optional case-insensitive search across `name`, `customer_name`, `territory`.
- `sync_linked_outlet_from_customer(doc, method=None) -> None`:
  - Registered in `hooks.py` under `doc_events["Customer"]` for `after_insert`, `on_update`, `on_trash`.
  - Guards against `frappe.flags.in_install` / `in_migrate` / missing `POS 2 Outlet` table.
  - On `on_update`: finds linked `POS 2 Outlet` rows where `hq_customer_name = doc.name`; if `doc.customer_name` is non-empty and differs from `outlet.outlet_name`, updates `outlet_name` via `frappe.db.set_value("POS 2 Outlet", outlet_name_id, "outlet_name", new_name, update_modified=True)` (narrow DB update that does not touch operational settings or trigger ERPNext writes).
  - If `is_frc_customer_name(doc.customer_name)` or any linked outlet existed, emits `frappe.publish_realtime("pos2_frc_customers_updated", {"customer": doc.name})` wrapped in `try/except` so realtime failure never blocks ERPNext `Customer` saves.

### 4.2 Hooks Registration (`ropi_pos_2/hooks.py`)
Add `"Customer"` entry to `doc_events`:
```python
doc_events = {
	"File": {
		"before_insert": "ropi_pos_2.api.common.enforce_pos2_private_file",
	},
	"Customer": {
		"after_insert": "ropi_pos_2.frc_sync.sync_linked_outlet_from_customer",
		"on_update": "ropi_pos_2.frc_sync.sync_linked_outlet_from_customer",
		"on_trash": "ropi_pos_2.frc_sync.sync_linked_outlet_from_customer",
	},
}
```
Note: In Frappe, registering a `doc_events` key for a DocType that is not installed is inert (never fires if `Customer` does not exist), preserving `required_apps = []`.

### 4.3 Whitelisted Admin Endpoints (`ropi_pos_2/api/admin.py`)
Both endpoints require Global Admin (`require_global_admin()`).

1. `list_frc_customers(search: str | None = None, status: str | None = None) -> dict` (`methods=["GET", "POST"]`):
   - Validates `status` in `("all", "active", "inactive", "unregistered")` (default `"all"`).
   - If `not has_erpnext_customer_doctype()`, returns `{"available": False, "items": [], "summary": {"total": 0, "active": 0, "inactive": 0, "unregistered": 0}}`.
   - Fetches all FRC customers (unfiltered first to compute accurate `summary` counts, then applies `search` and `status` filter to `items`).
   - Fetches all `POS 2 Outlet` rows with non-empty `hq_customer_name` (`fields=["name", "outlet_code", "outlet_name", "is_active", "is_training", "hq_bridge_mode", "hq_customer_name"]`) and maps by `hq_customer_name.strip()`.
   - Each item in `items`:
     ```json
     {
       "customer_id": "CUST-260204",
       "customer_name": "Jambi (FRC)",
       "customer_group": "Outlet Franchise",
       "territory": "Indonesia",
       "mobile_no": "",
       "erpnext_disabled": 0,
       "pos_status": "active",
       "outlet": {
         "name": "CUST-260204",
         "outlet_code": "CUST-260204",
         "outlet_name": "Jambi (FRC)",
         "is_active": 1,
         "hq_bridge_mode": "Same-Site"
       }
     }
     ```
     (`outlet` is `null` when `pos_status == "unregistered"`.)

2. `set_frc_outlet_access(customer: str, enabled: int) -> dict` (`methods=["POST"]`):
   - Requires Global Admin (`require_global_admin()`).
   - Validates `has_erpnext_customer_doctype()`, parses `clean_customer = require_str(customer, "Customer FRC")` and `want_enabled = bool(_parse_flag(enabled, "Status akses FRC"))`.
   - Loads `Customer` (`name`, `customer_name`, `mobile_no`, `disabled`); raises `DoesNotExistError` / `ValidationError` if missing or `not is_frc_customer_name(cust.customer_name)`.
   - Looks up existing linked `POS 2 Outlet` where `hq_customer_name = cust.name`.
   - **When `want_enabled` is `True`:**
     - Rejects with `ValidationError` if `cint(cust.disabled) == 1` ("Customer FRC berstatus nonaktif di ERPNext dan tidak dapat diaktifkan.").
     - If linked outlet exists: sets `doc.is_active = 1`, syncs `doc.outlet_name = cust.customer_name.strip()` if blank, saves `doc`, returns `{"action": "activated", "customer_id": cust.name, "outlet": _serialize_outlet_doc(doc, include_hq=True)}`.
     - If no linked outlet exists: creates new `POS 2 Outlet` with defaults from Section 3.4, inserts `doc`, returns `{"action": "created", "customer_id": cust.name, "outlet": _serialize_outlet_doc(doc, include_hq=True)}`.
   - **When `want_enabled` is `False`:**
     - If no linked outlet exists: returns `{"action": "noop", "customer_id": cust.name, "outlet": None}` cleanly.
     - If linked outlet exists: sets `doc.is_active = 0`, saves `doc`, returns `{"action": "deactivated", "customer_id": cust.name, "outlet": _serialize_outlet_doc(doc, include_hq=True)}`.

---

## 5. Frontend Design (`POS/src/pages/OutletsPage.vue`)

### 5.1 Two-Tab Layout (Global Admin Only)
- When `isGlobalAdmin` is `true`, render a compact segmented tab strip directly below `PageHeader` (and above `FilterBar`):
  1. **`Outlet Terdaftar`** (`data-tab-outlets`): existing `POS 2 Outlet` management table, `Duplikasi Katalog`, `Tambah Outlet`, edit `FormPageSheet`, Training reset, and archive/activate actions.
  2. **`Outlet FRC (ERPNext)`** (`data-tab-frc`): shows a live count pill (e.g., `3 / 48 Aktif` once loaded).
- Non-global admins (outlet-scoped Manager/Admin) see only the existing registered outlets view without the FRC tab.

### 5.2 `Outlet FRC (ERPNext)` Tab UX
- **Toolbar (`FilterBar`):**
  - Instant search input (matches `customer_name`, `customer_id`, `outlet_code`, `territory`).
  - Status filter inside `FilterBar` popover (`Semua`, `Aktif di POS`, `Nonaktif di POS`, `Belum Aktif`).
  - Manual Refresh icon button.
- **Auto-refresh on view:**
  - Switching to the `Outlet FRC (ERPNext)` tab triggers `loadFrcCustomers()` immediately so newly added ERPNext FRCs always appear right away.
  - While the FRC tab is open, returning to the browser tab (`visibilitychange` -> `document.visibilityState === "visible"`) silently refreshes the list.
- **Unavailable state:** If `available === false` (site without ERPNext), displays a clear `EmptyState` explaining that ERPNext `Customer` integration is not active on this site.
- **Table columns:**
  1. **Outlet FRC:** `customer_name` (primary), `customer_id` + `territory` (meta), plus warning badge `Nonaktif di ERPNext` if `erpnext_disabled === 1`.
  2. **Outlet POS:** linked `outlet_code` (or `-` if unregistered) + `Same-Site` badge when linked.
  3. **Status Aplikasi:** `StatusBadge` (`Aktif di POS` green / `Nonaktif` gray / `Belum Aktif` outline/amber).
  4. **Aksi:**
     - If `pos_status === "active"`: `Atur` button (loads full outlet via existing `get_outlet` endpoint and opens `FormPageSheet`) + `Nonaktifkan` button (`data-frc-toggle="<customer_id>"`).
     - If `pos_status !== "active"`: `Aktifkan` primary button (`data-frc-toggle="<customer_id>"`, disabled when `erpnext_disabled === 1`), plus `Atur` button (via `get_outlet` -> `FormPageSheet`) if `outlet` already exists (`inactive`).
- **State sync after toggle:**
  - Calls `set_frc_outlet_access(customer_id, enabled)`.
  - Shows confirmation `NoticeBanner`.
  - Refreshes both `loadFrcCustomers()` and `loadOutlets()`, and calls `auth.bootstrap()` so the top-right header outlet switcher updates immediately without a page reload.

---

## 6. Error Handling & Edge Cases

- **No ERPNext installed:** `list_frc_customers` returns `available: false`; `set_frc_outlet_access` raises a clean `ValidationError`. Existing POS tests and deployments keep working unchanged.
- **Non-FRC customer submitted to `set_frc_outlet_access`:** Rejected with `ValidationError`.
- **Disabled ERPNext customer:** Cannot be activated (`ValidationError`); if already activated earlier, Admin can still deactivate it cleanly.
- **Concurrent double-click on Activate:** Frontend tracks `togglingCustomerId` per row; backend checks existing linked `POS 2 Outlet` before insert and handles unique `outlet_code` collision gracefully.
- **Non-Global-Admin access:** Both backend endpoints enforce `require_global_admin()`, returning `PermissionError` (`403`) for Cashier, Manager, and outlet-scoped Admin.
- **ERPNext `Customer` save resilience:** `sync_linked_outlet_from_customer` catches and logs non-fatal errors (or only updates when table/link exists) so ROPI POS 2 hooks can never break native ERPNext `Customer` creation or edits.

---

## 7. Testing Strategy

1. **Backend Integration Tests (`ropi_pos_2/ropi_pos_2/tests/test_frc_outlets.py`):**
   - `test_list_and_toggle_frc_outlets_permissions`: Manager and Cashier get `PermissionError` on both `list_frc_customers` and `set_frc_outlet_access`.
   - `test_list_frc_customers_filters_strictly_and_reflects_new_customer`: Verifies non-FRC customers (including inside `Outlet Franchise`) are excluded, and creating a new ERPNext `Customer` with `(FRC)` immediately appears in `list_frc_customers` with `pos_status == "unregistered"`.
   - `test_activate_deactivate_reactivate_idempotent_and_same_site_defaults`: Verifies first activation creates `POS 2 Outlet` with `hq_bridge_mode = "Same-Site"`, `hq_customer_name = customer.name`, `is_active = 1`; deactivation sets `is_active = 0`; reactivation reuses the same outlet without duplicate; disabled ERPNext customer cannot be activated.
   - `test_customer_rename_hook_updates_linked_outlet_name`: Updating `Customer.customer_name` in ERPNext updates linked `POS 2 Outlet.outlet_name` while preserving the link.
   - `test_graceful_fallback_without_customer_doctype`: Mocking `has_erpnext_customer_doctype` -> `False` returns `available: False` without crashing.
2. **Frontend Unit Tests (`POS/src/__tests__/adminPages.test.js`):**
   - Tab `Outlet FRC (ERPNext)` renders only for Global Admin and loads `list_frc_customers` on switch.
   - Search & status filtering narrow displayed FRC rows.
   - Clicking `Aktifkan` / `Nonaktifkan` calls `set_frc_outlet_access`, refreshes FRC list & registered outlets, and refreshes auth bootstrap.
   - Disabled ERPNext FRC button is disabled and shows `Nonaktif di ERPNext` badge.
3. **Live Verification on `erp.localhost`:**
   - Run full Vitest suite, Vite production build, backend Frappe tests, container restart + `clear-cache`, and verify `list_frc_customers` returns the 48 real FRC customers on `erp.localhost` and immediately picks up a newly inserted test FRC customer (cleaned up afterward).
