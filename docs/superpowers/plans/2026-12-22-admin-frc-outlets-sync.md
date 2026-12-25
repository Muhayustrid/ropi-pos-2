# Admin FRC Outlet Provisioning & Live ERPNext Customer Sync Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enable Global Admins in ROPI POS 2 to manage which ERPNext franchise (`FRC`) customers use the app via a live-read tab inside `Admin → Outlet, HQ & Training`, with automatic real-time appearance of new ERPNext FRC customers and automatic name sync for linked outlets.

**Architecture:** Read ERPNext `tabCustomer` live (read-only, filtered to `FRC` in `customer_name`), join against `POS 2 Outlet` via existing `hq_customer_name == Customer.name`, provision or toggle `POS 2 Outlet` (`Same-Site` + `hq_customer_name`) on one-click Admin opt-in, and register lightweight `doc_events["Customer"]` hooks to sync renamed customer display names and broadcast realtime updates without ever writing to ERPNext `Customer`.

**Tech Stack:** Frappe v16 (Python, `frappe.qb` / `frappe.get_all`, `doc_events`, `IntegrationTestCase`), Vue 3 (`<script setup>`), Pinia, Vitest (`@vue/test-utils`), Vite.

**Spec:** `docs/superpowers/specs/2026-12-22-admin-frc-outlets-sync-design.md`

## Global Constraints

- Zero writes to ERPNext `Customer` or any ERPNext inventory/accounting DocType; all ERPNext reads are strictly read-only.
- Keep `required_apps = []` intact: every ERPNext `Customer` touchpoint checks `has_erpnext_customer_doctype()` and degrades safely when `Customer` is absent.
- Strict FRC predicate: only `Customer` rows where `"FRC"` appears in `(customer_name or "").upper()`.
- Both Admin endpoints enforce `require_global_admin()`; non-global users receive `PermissionError`.
- Use only bundled Material Symbols icons present in `POS/src/assets/fonts/material-symbols-rounded-subset.ttf` (`storefront`, `refresh`, `edit`, `add`, `sync`, `save`, `content_copy`, `inventory_2`, `restore`).
- Do not commit or push until explicitly authorized by the user.

## Review Focus

- **Customer named with spaces or punctuation (e.g., `Bandung Selatan (FRC)` as `Customer.name`):** `derive_frc_outlet_code` must produce a clean uppercase slug (`FRC-BANDUNG-SELATAN`), never an un-normalized code with spaces, and append `-2`/`-3` on collision — pinned in Task 1.
- **Customer inside `Outlet Franchise` without `FRC` in `customer_name` (e.g., `UOM Probe`):** must be excluded from `list_frc_customers` and rejected with `ValidationError` if passed directly to `set_frc_outlet_access` — pinned in Task 2.
- **Disabled ERPNext FRC customer:** must appear in `list_frc_customers` with `erpnext_disabled = 1`, fail activation with `ValidationError`, still allow deactivation if already linked, and render a disabled activate button + `Nonaktif di ERPNext` badge in UI — pinned in Tasks 2 & 3.
- **Repeated activation / deactivation cycle + concurrent/legacy duplicate `hq_customer_name`:** activating an inactive linked outlet must reuse the existing `POS 2 Outlet` without inserting a duplicate, and deterministic linking prefers active non-training outlets — pinned in Task 2.
- **Stale async response when switching tabs or searching rapidly in `OutletsPage.vue`:** request sequence guard (`frcLoadSeq`) drops outdated responses so an earlier slow fetch never overwrites a newer search/toggle state — pinned in Task 3.

---

### Task 1: FRC Customer Reader, Code Derivation & `Customer` Sync Hook

**Files:**
- Create: `ropi_pos_2/frc_sync.py`
- Modify: `ropi_pos_2/hooks.py:57-61`
- Create: `ropi_pos_2/ropi_pos_2/tests/test_frc_outlets.py`

**Interfaces:**
- Consumes: `ropi_pos_2.validation.normalize_code`
- Produces:
  - `ropi_pos_2.frc_sync.has_erpnext_customer_doctype() -> bool`
  - `ropi_pos_2.frc_sync.is_frc_customer_name(customer_name: str | None) -> bool`
  - `ropi_pos_2.frc_sync.derive_frc_outlet_code(customer_id: str, customer_name: str) -> str`
  - `ropi_pos_2.frc_sync.fetch_frc_customers(search: str = "") -> list[dict]`
  - `ropi_pos_2.frc_sync.sync_linked_outlet_from_customer(doc, method=None) -> None`

- [ ] **Step 1: Write the failing unit/integration tests for `frc_sync` and the `Customer` rename hook**

Create `ropi_pos_2/ropi_pos_2/tests/test_frc_outlets.py` with tests:
- `test_is_frc_customer_name_and_code_derivation`:
  - `is_frc_customer_name("Jambi (FRC)")` is `True`, `is_frc_customer_name("bandung frc")` is `True`, `is_frc_customer_name("UOM Probe")` is `False`, `is_frc_customer_name(None)` is `False`.
  - `derive_frc_outlet_code("CUST-260204", "Jambi (FRC)")` returns `"CUST-260204"` when unused.
  - `derive_frc_outlet_code("Bandung Selatan (FRC)", "Bandung Selatan (FRC)")` returns `"FRC-BANDUNG-SELATAN"`.
  - When `"CUST-COLLIDE"` already exists in `POS 2 Outlet`, `derive_frc_outlet_code("CUST-COLLIDE", "Bandung (FRC)")` returns `"FRC-BANDUNG"` (and appends `"-2"` if `"FRC-BANDUNG"` also exists).
- `test_customer_rename_hook_updates_linked_outlet_name`:
  - Creates an ERPNext `Customer` (`customer_name="Tes Rename (FRC)"`) and a linked `POS 2 Outlet` with `hq_customer_name=cust.name`, `outlet_name="Tes Rename (FRC)"`.
  - Updates `cust.customer_name = "Tes Rename Baru (FRC)"` and saves `cust`.
  - Asserts `frappe.db.get_value("POS 2 Outlet", outlet.name, "outlet_name") == "Tes Rename Baru (FRC)"` and `hq_customer_name == cust.name`.
- `test_fetch_frc_customers_graceful_without_customer_doctype`:
  - Patches `ropi_pos_2.frc_sync.has_erpnext_customer_doctype` to return `False`; asserts `fetch_frc_customers()` returns `[]`.

- [ ] **Step 2: Run the test module to verify it fails**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_frc_outlets`
Expected: FAIL (`ModuleNotFoundError: No module named 'ropi_pos_2.frc_sync'`)

- [ ] **Step 3: Implement `ropi_pos_2/frc_sync.py` and register `doc_events["Customer"]` in `ropi_pos_2/hooks.py`**

In `ropi_pos_2/frc_sync.py`:
- Implement `has_erpnext_customer_doctype() -> bool` using `bool(frappe.db.exists("DocType", "Customer"))`.
- Implement `is_frc_customer_name(customer_name: str | None) -> bool` checking `"FRC" in (customer_name or "").upper()`.
- Implement `derive_frc_outlet_code(customer_id: str, customer_name: str) -> str`:
  - Clean code regex `^[A-Z0-9][A-Z0-9_-]{1,23}$` on `normalize_code(customer_id)`. If matched and not in `POS 2 Outlet`, return it.
  - Otherwise strip `(?i)\(?frc\)?` from `customer_name`, convert non-`[A-Za-z0-9]+` runs to `-`, trim `-`, uppercase, build `f"FRC-{slug}"[:20].rstrip("-")` (fallback `"FRC-OUTLET"`), and increment `-2`, `-3`, ... while `frappe.db.exists("POS 2 Outlet", candidate)`.
- Implement `fetch_frc_customers(search: str = "") -> list[dict]`:
  - Guard `has_erpnext_customer_doctype()`.
  - Query `Customer` (`fields=["name", "customer_name", "customer_group", "territory", "mobile_no", "disabled"]`, `filters={"customer_name": ["like", "%FRC%"]}`, `order_by="customer_name asc, name asc"`, `limit=0`).
  - Filter in Python with `is_frc_customer_name(row.customer_name)` and optional `search` substring match across `name`, `customer_name`, `territory`.
- Implement `sync_linked_outlet_from_customer(doc, method=None) -> None`:
  - Return early if `frappe.flags.in_install` or `frappe.flags.in_migrate` or not `frappe.db.table_exists("POS 2 Outlet")`.
  - Find linked `POS 2 Outlet` rows (`hq_customer_name = doc.name`, `fields=["name", "outlet_name"]`).
  - On `method == "on_update"`: if `(doc.customer_name or "").strip()` differs from `row.outlet_name`, call `frappe.db.set_value("POS 2 Outlet", row.name, "outlet_name", new_name, update_modified=True)`.
  - If `linked_rows` or `is_frc_customer_name(doc.customer_name)`: best-effort `frappe.publish_realtime("pos2_frc_customers_updated", {"customer": doc.name})` inside `try/except`.

In `ropi_pos_2/hooks.py`:
- Add `"Customer"` with `after_insert`, `on_update`, `on_trash` pointing to `"ropi_pos_2.frc_sync.sync_linked_outlet_from_customer"`.

- [ ] **Step 4: Run tests to verify Task 1 passes**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_frc_outlets`
Expected: PASS (3/3 tests pass)

---

### Task 2: Global Admin Endpoints `list_frc_customers` & `set_frc_outlet_access`

**Files:**
- Modify: `ropi_pos_2/api/admin.py` (imports + 2 new whitelisted endpoints + helper `_resolve_linked_outlet_map`)
- Modify: `ropi_pos_2/ropi_pos_2/tests/test_frc_outlets.py`

**Interfaces:**
- Consumes: `ropi_pos_2.frc_sync.{has_erpnext_customer_doctype, is_frc_customer_name, derive_frc_outlet_code, fetch_frc_customers}`
- Produces:
  - `@frappe.whitelist(methods=["GET", "POST"]) def list_frc_customers(search: str | None = None, status: str | None = None) -> dict`
  - `@frappe.whitelist(methods=["POST"]) def set_frc_outlet_access(customer: str, enabled: int) -> dict`

- [ ] **Step 1: Add failing API tests to `ropi_pos_2/ropi_pos_2/tests/test_frc_outlets.py`**

Add tests:
- `test_list_and_toggle_frc_outlets_require_global_admin`:
  - Cashier, Manager, and scoped Admin (non-global) all raise `frappe.PermissionError` on both `list_frc_customers` and `set_frc_outlet_access`.
- `test_list_frc_customers_filters_strictly_and_reflects_new_customer`:
  - Inserts a new ERPNext `Customer` `"Uji Non FRC Probe"` (in `Outlet Franchise` without `FRC`) and `"Uji Baru (FRC)"`.
  - Calls `list_frc_customers()` as Global Admin: asserts `"Uji Baru (FRC)"` is present with `pos_status == "unregistered"`, `outlet is None`, and `"Uji Non FRC Probe"` is absent.
  - Asserts `list_frc_customers(status="unregistered")` includes it while `list_frc_customers(status="active")` excludes it; invalid `status="bogus"` raises `frappe.ValidationError`.
  - Asserts `set_frc_outlet_access("Uji Non FRC Probe", 1)` raises `frappe.ValidationError`.
- `test_activate_deactivate_reactivate_idempotent_and_disabled_guard`:
  - Inserts ERPNext `Customer` `"Uji Aktif (FRC)"` (`mobile_no="08123456789"`).
  - Calls `set_frc_outlet_access(cust.name, 1)` → asserts `action == "created"`, `outlet["is_active"] == 1`, `outlet["hq_bridge_mode"] == "Same-Site"`, `outlet["hq_customer_name"] == cust.name`, `outlet["outlet_name"] == "Uji Aktif (FRC)"`, `outlet["phone"] == "08123456789"`.
  - Calls `set_frc_outlet_access(cust.name, 0)` → asserts `action == "deactivated"`, `outlet["is_active"] == 0`.
  - Calls `set_frc_outlet_access(cust.name, 1)` again → asserts `action == "activated"`, reuses the exact same `outlet["name"]` (no duplicate `POS 2 Outlet`).
  - Inserts disabled ERPNext `Customer` `"Uji Tutup (FRC)"` (`disabled=1`) → asserts `set_frc_outlet_access(disabled_cust.name, 1)` raises `frappe.ValidationError`, while `set_frc_outlet_access(disabled_cust.name, 0)` returns `action == "noop"`.
- `test_list_frc_customers_unavailable_when_erpnext_absent`:
  - Patches `ropi_pos_2.api.admin.has_erpnext_customer_doctype` to return `False` → asserts `list_frc_customers()` returns `{"available": False, "items": [], "summary": {"total": 0, "active": 0, "inactive": 0, "unregistered": 0}}` and `set_frc_outlet_access("X", 1)` raises `frappe.ValidationError`.

- [ ] **Step 2: Run tests to verify new API tests fail**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_frc_outlets`
Expected: FAIL (`ImportError` / `AttributeError` for `list_frc_customers` / `set_frc_outlet_access`)

- [ ] **Step 3: Implement `list_frc_customers` and `set_frc_outlet_access` in `ropi_pos_2/api/admin.py`**

- Add constant `VALID_FRC_STATUS_FILTERS = ("all", "active", "inactive", "unregistered")`.
- Add helper `_resolve_linked_outlet_map() -> dict[str, dict]`:
  - Fetches `POS 2 Outlet` rows where `hq_customer_name` is non-empty (`["!=", ""]`), ordered by `is_active desc, is_training asc, name asc`, and keeps first match per stripped `hq_customer_name`.
- Implement `list_frc_customers(search: str | None = None, status: str | None = None) -> dict`:
  - `require_global_admin()`.
  - Validate `clean_status = (optional_str(status, "Filter status FRC") or "all").lower()` against `VALID_FRC_STATUS_FILTERS`.
  - If `not has_erpnext_customer_doctype()`, return unavailable shape.
  - Fetch all FRC customers (`fetch_frc_customers()`), compute `summary` across all FRC rows (`total`, `active`, `inactive`, `unregistered`), then filter by `search` (if provided) and `clean_status`.
- Implement `set_frc_outlet_access(customer: str, enabled: int) -> dict`:
  - `require_global_admin()`.
  - Validate `has_erpnext_customer_doctype()`, `clean_customer = require_str(customer, "Customer FRC")`, `want_enabled = bool(_parse_flag(enabled, "Status akses FRC"))`.
  - Load `Customer` (`name`, `customer_name`, `mobile_no`, `disabled`); throw `DoesNotExistError` if missing, `ValidationError` if `not is_frc_customer_name(cust.customer_name)`.
  - Look up existing linked `POS 2 Outlet` (same deterministic priority: `is_active desc, is_training asc, name asc`).
  - Handle `want_enabled=True` (reject if `cint(cust.disabled) == 1`; reactivate existing or create new with `Same-Site` + `hq_customer_name = cust.name`) and `want_enabled=False` (noop if missing, else set `is_active = 0`).

- [ ] **Step 4: Run backend tests to verify Task 2 passes**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_frc_outlets`
Expected: PASS (all 7 tests pass)

---

### Task 3: Admin `Outlet FRC (ERPNext)` Tab UI, i18n, Tests & Live Verification

**Files:**
- Modify: `POS/src/utils/i18n.js` (add `outlets.tabRegistered`, `outlets.tabFrc`, `outlets.frc*` strings)
- Modify: `POS/src/pages/OutletsPage.vue` (2-tab strip for Global Admin, FRC `FilterBar` + `DataTable` + 1-click toggle + `Atur` via `get_outlet` + `visibilitychange` refresh + `frcLoadSeq` stale guard)
- Modify: `POS/src/__tests__/adminPages.test.js` (add Global Admin FRC tab tests)

**Interfaces:**
- Consumes:
  - `ropi_pos_2.api.admin.list_frc_customers({ search, status })`
  - `ropi_pos_2.api.admin.set_frc_outlet_access({ customer, enabled })`
  - `ropi_pos_2.api.admin.get_outlet({ outlet })`
  - `useAuthStore().bootstrap()`
- Produces:
  - Global Admin two-tab UI inside `OutletsPage.vue` (`data-tab-outlets`, `data-tab-frc`, `data-frc-status-filter`, `data-frc-row="<customer_id>"`, `data-frc-toggle="<customer_id>"`, `data-frc-configure="<customer_id>"`)

- [ ] **Step 1: Add failing frontend tests to `POS/src/__tests__/adminPages.test.js`**

Add tests inside `describe("OutletsPage", ...)`:
- `hides FRC tab for non-global admin and shows it for global admin`:
  - Scoped Admin (`isGlobalAdmin: false`): `[data-tab-frc]` does not exist.
  - Global Admin (`isGlobalAdmin: true`): `[data-tab-outlets]` and `[data-tab-frc]` render; clicking `[data-tab-frc]` calls `ropi_pos_2.api.admin.list_frc_customers` and renders FRC rows (`Jambi (FRC)`, `Tutup (FRC)` with `Nonaktif di ERPNext` badge and disabled toggle button).
- `supports FRC search, status filter, one-click activate/deactivate, and auth bootstrap refresh`:
  - Global Admin switches to `[data-tab-frc]`, filters by status (`unregistered`) and search (`Jambi`), clicks `[data-frc-toggle="CUST-260204"]` -> asserts `ropi_pos_2.api.admin.set_frc_outlet_access` called with `{ customer: "CUST-260204", enabled: 1 }`, followed by reloading `list_frc_customers`, `list_outlets`, and `ropi_pos_2.api.auth.get_context` (`auth.bootstrap()`).
  - Clicking `[data-frc-configure="CUST-260204"]` on an already-linked FRC row calls `get_outlet` and opens `FormPageSheet`.

- [ ] **Step 2: Run Vitest on `adminPages.test.js` to verify new tests fail**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/adminPages.test.js` (workdir: `D:\ropi-pos-2\POS`)
Expected: FAIL (`[data-tab-frc]` not found)

- [ ] **Step 3: Add Indonesian i18n copy in `POS/src/utils/i18n.js` and implement the FRC tab in `POS/src/pages/OutletsPage.vue`**

In `POS/src/utils/i18n.js`:
- Add keys under `outlets.*`: `tabRegistered`, `tabFrc`, `frcCountBadge`, `frcSearchPlaceholder`, `frcStatusLabel`, `frcStatusAll`, `frcStatusActive`, `frcStatusInactive`, `frcStatusUnregistered`, `frcColCustomer`, `frcColOutlet`, `frcColStatus`, `frcStatusBadgeActive`, `frcStatusBadgeInactive`, `frcStatusBadgeUnregistered`, `frcDisabledErpnext`, `frcEnableAction`, `frcDisableAction`, `frcConfigureAction`, `frcActivatedNotice`, `frcCreatedNotice`, `frcDeactivatedNotice`, `frcUnavailableTitle`, `frcUnavailableBody`, `frcEmptyTitle`, `frcEmptyBody`.

In `POS/src/pages/OutletsPage.vue`:
- Add `activeTab` ref (`"registered" | "frc"`), `frcAvailable`, `frcLoading`, `frcItems`, `frcSummary`, `frcSearch`, `frcStatusFilter` (`"all"`), `frcFilterOpen`, `togglingCustomerId`, and `frcLoadSeq` (stale-response guard).
- Render segmented tabs (`data-tab-outlets`, `data-tab-frc`) when `isGlobalAdmin` is `true`, keeping `PageHeader` actions (`Duplikasi Katalog`, `Tambah Outlet`) cleanly accessible.
- Load `list_frc_customers()` on mount (when `isGlobalAdmin`) so the FRC count pill populates immediately, on tab switch to `"frc"`, and on `visibilitychange` when `document.visibilityState === "visible"` and `activeTab === "frc"` (clean up listener in `onBeforeUnmount`).
- Implement `toggleFrcAccess(row)` calling `set_frc_outlet_access`, updating `notice`, then running `await Promise.all([loadFrcCustomers(), loadOutlets(), auth.bootstrap()])`.
- Implement `openFrcOutletConfig(row)` fetching full outlet via `get_outlet({ outlet: row.outlet.name })` and opening `openEditDialog(fullOutlet)`.

- [ ] **Step 4: Run full frontend tests, production build, backend tests, and live verification**

1. Frontend unit tests + Vite build (workdir `D:\ropi-pos-2\POS`):
   `npm.cmd run test:run -- --maxWorkers=4; if ($LASTEXITCODE -eq 0) { npm.cmd run build }`
   Expected: All Vitest files & tests pass, Vite build succeeds.
2. Backend Frappe tests (run sequentially):
   - `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_frc_outlets`
   - `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_admin_api --test test_outlets_crud_and_hq_secret_write_only`
   Expected: All pass.
3. Restart `frappe16-backend-1`, run `bench --site erp.localhost clear-cache`, verify live `list_frc_customers()` on `erp.localhost` returns all 48 real FRC customers (excluding the 3 non-FRC records), verify HTTP `200` on local + tunnel URLs with the new JS bundle hash, and update `PROJECT_STATE.md`.
