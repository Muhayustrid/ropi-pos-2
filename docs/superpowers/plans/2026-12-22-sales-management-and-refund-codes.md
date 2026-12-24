# Sales Management Redesign, Penjualan Tree & Refund Codes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restructure the sidebar into an expandable **Penjualan** tree (*Manajemen Penjualan*, *Kode Refund*, *Promosi*), redesign *Manajemen Penjualan* to match the clean compact ROPI POS layout, and add an outlet-scoped **Kode Refund** subsystem with manual/automated rotation and atomic Cashier enforcement on Void and Return.

**Architecture:** Backend adds a manager-only outlet-scoped DocType (`POS 2 Refund Code`), 3 policy fields on `POS 2 Outlet`, and `refund_code_used` on `POS 2 Order`, backed by `ropi_pos_2/api/refund_codes.py` and wired into `shifts.py` (per-shift rotation), `hooks.py` (daily scheduler), and `orders.py` (`FOR UPDATE` consumption + `shift_label` list enrichment). Frontend updates `router/index.js` + `AppShell.vue` with a collapsible `.submenu` tree, refactors `TransactionsPage.vue` + void/return dialogs, and adds `RefundCodesPage.vue`.

**Tech Stack:** Frappe v16 (Python, MariaDB/InnoDB), Vue 3 + Pinia + Vue Router 4, Vitest + `@vue/test-utils`, Vite 8.

**Spec:** `docs/superpowers/specs/2026-12-22-sales-management-and-refund-codes-design.md`

## Global Constraints

- Do NOT run `git commit` or `git push` without explicit user authorization.
- Keep `POS 2 Refund Code` strictly in `MANAGER_MIN_DOCTYPES` so `POS 2 Cashier` can never read or list active refund codes.
- Default `POS 2 Outlet.require_cashier_refund_code` to `0` so existing outlets and tests remain backward-compatible until enabled.
- Preserve existing `/transactions` and `/promotions` paths so all deep links and cashier shortcuts keep working.
- Run frontend npm commands via `npm.cmd` in `D:\ropi-pos-2\POS`, Vitest with `--maxWorkers=4`, and Frappe bench commands inside Docker container `frappe16-backend-1` on site `erp.localhost`.
- Zero new third-party dependencies.

## Review Focus

- **Cashier code leak via Desk/REST or API**: A Cashier calling `ropi_pos_2.api.refund_codes.*` or `frappe.get_list("POS 2 Refund Code")` must be rejected with `PermissionError` (tested in Task 1 & Task 2).
- **Single-use code race / exhaustion**: A code with `max_uses = 1` used once must immediately auto-deactivate and reject a second Void/Return with an Indonesian validation message, even if tried concurrently (tested in Task 3).
- **Daily rotation without active scheduler worker**: When `refund_code_auto_mode = "Daily"`, opening the Kode Refund page on a new day must automatically deactivate stale auto-codes from previous days and generate today's code once idempotently without creating duplicates (tested in Task 2).
- **Outlet switch race & stale policy**: Switching outlets on `RefundCodesPage` or `TransactionsPage` must discard stale async responses and update `require_cashier_refund_code` enforcement immediately when Manager toggles the setting (tested in Task 5 & Task 6).
- **Date range validation & empty/special inputs on `Manajemen Penjualan`**: Selecting custom `Rentang` with `dateFrom > dateTo` must show a validation error instead of firing a broken API request; switching status tabs (`Semua / Lunas / Void / Return`) must keep KPI summary totals anchored to the active period rather than collapsing to zero (tested in Task 5).

---

## File Map

### Backend (`ropi_pos_2/`)
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_refund_code/__init__.py`
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_refund_code/pos_2_refund_code.json`
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_refund_code/pos_2_refund_code.py`
- Create: `ropi_pos_2/api/refund_codes.py`
- Create: `ropi_pos_2/ropi_pos_2/tests/test_refund_codes_api.py`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_outlet/pos_2_outlet.json`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_order/pos_2_order.json`
- Modify: `ropi_pos_2/hooks.py`
- Modify: `ropi_pos_2/security.py`
- Modify: `ropi_pos_2/api/auth.py`
- Modify: `ropi_pos_2/api/shifts.py`
- Modify: `ropi_pos_2/api/orders.py`
- Modify: `ropi_pos_2/ropi_pos_2/tests/test_security.py`
- Modify: `ropi_pos_2/ropi_pos_2/tests/test_orders_api.py`

### Frontend (`POS/src/`)
- Create: `POS/src/pages/RefundCodesPage.vue`
- Create: `POS/src/__tests__/refundCodesPage.test.js`
- Modify: `POS/src/router/index.js`
- Modify: `POS/src/components/layout/AppShell.vue`
- Modify: `POS/src/pages/TransactionsPage.vue`
- Modify: `POS/src/components/transactions/OrderVoidDialog.vue`
- Modify: `POS/src/components/transactions/OrderReturnDialog.vue`
- Modify: `POS/src/components/transactions/OrderDetailDialog.vue`
- Modify: `POS/src/stores/auth.js`
- Modify: `POS/src/utils/i18n.js`
- Modify: `POS/src/__tests__/router.test.js`
- Modify: `POS/src/__tests__/appShell.test.js`
- Modify: `POS/src/__tests__/transactionsAndExpensesPages.test.js`

---

### Task 1: Backend Schema (`POS 2 Refund Code`, Outlet/Order Fields, Security & Hooks)

**Files:**
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_refund_code/__init__.py`
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_refund_code/pos_2_refund_code.json`
- Create: `ropi_pos_2/ropi_pos_2/doctype/pos_2_refund_code/pos_2_refund_code.py`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_outlet/pos_2_outlet.json`
- Modify: `ropi_pos_2/ropi_pos_2/doctype/pos_2_order/pos_2_order.json`
- Modify: `ropi_pos_2/hooks.py`
- Modify: `ropi_pos_2/security.py`
- Modify: `ropi_pos_2/api/auth.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_security.py`

**Interfaces:**
- Produces:
  - DocType `POS 2 Refund Code` with fields: `outlet`, `refund_code`, `description`, `is_auto_generated`, `shift`, `rotation_date`, `max_uses`, `used_count`, `valid_from`, `valid_upto`, `is_active`, `last_used_at`, `last_used_by`, `last_used_order` and DB unique index `(outlet, refund_code)`.
  - `POS 2 Outlet` fields: `require_cashier_refund_code` (Check, default 0), `refund_code_auto_mode` (Select `Off\nDaily\nPer Shift`, default `Off`), `refund_code_length` (Int, default `6`).
  - `POS 2 Order` field: `refund_code_used` (Data, read-only).
  - `auth.OUTLET_OPERATIONAL_FIELDS` includes `require_cashier_refund_code`; `auth.OUTLET_MANAGEMENT_FIELDS` includes `refund_code_auto_mode` and `refund_code_length`.
  - `"POS 2 Refund Code"` in `security.OUTLET_SCOPED_DOCTYPES`, `security.MANAGER_MIN_DOCTYPES`, and `hooks._POS2_SCOPED_DOCTYPES`.

- [ ] **Step 1: Write failing security test for `POS 2 Refund Code` manager-only scoping**

Add a test method `test_refund_code_doctype_is_manager_only_and_outlet_scoped` in `ropi_pos_2/ropi_pos_2/tests/test_security.py` asserting:
- `"POS 2 Refund Code"` is in `OUTLET_SCOPED_DOCTYPES` and `MANAGER_MIN_DOCTYPES`.
- `"POS 2 Refund Code"` is registered in `hooks.permission_query_conditions` and `hooks.has_permission`.
- A `POS 2 Cashier` user gets `False` from `has_permission("POS 2 Refund Code", ptype="read", user=cashier)` while a `POS 2 Manager` on the same outlet gets `True`.

- [ ] **Step 2: Run test to verify it fails**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_security`
Expected: FAIL because `POS 2 Refund Code` is not yet defined or registered.

- [ ] **Step 3: Create `POS 2 Refund Code` DocType and extend `POS 2 Outlet` & `POS 2 Order` schemas**

- Create `pos_2_refund_code/__init__.py` (empty).
- Create `pos_2_refund_code/pos_2_refund_code.json` (autoname `hash`, module `Ropi POS 2`, InnoDB, fields from Spec Section 2.1, permissions matching `POS 2 Supplier` / manager-only pattern: `System Manager`, `POS 2 Admin`, `POS 2 Manager`).
- Create `pos_2_refund_code/pos_2_refund_code.py` with:
  - `on_doctype_update()` adding unique index `frappe.db.add_unique("POS 2 Refund Code", ["outlet", "refund_code"])`.
  - `POS2RefundCode.validate()` normalizing `self.refund_code = normalize_code(self.refund_code)`, validating length 4–24 and allowed chars `^[A-Z0-9_-]{4,24}$`, calling `validate_unique_per_outlet(self, "refund_code", "Kode refund")`, `validate_non_negative(self.max_uses, "Maksimum pemakaian")`, `validate_non_negative(self.used_count, "Jumlah pemakaian")`, and validating `valid_upto >= valid_from` when both are set.
- Add `require_cashier_refund_code`, `refund_code_auto_mode`, `refund_code_length` under `policy_section` in `pos_2_outlet.json`.
- Add `refund_code_used` under `audit_section` in `pos_2_order.json`.
- Register `"POS 2 Refund Code"` in `ropi_pos_2/hooks.py` (`_POS2_SCOPED_DOCTYPES` + `scheduler_events = {"daily": ["ropi_pos_2.api.refund_codes.rotate_daily_refund_codes"]}`) and `ropi_pos_2/security.py` (`OUTLET_SCOPED_DOCTYPES` + `MANAGER_MIN_DOCTYPES`).
- Add `require_cashier_refund_code` to `OUTLET_OPERATIONAL_FIELDS` and `refund_code_auto_mode`, `refund_code_length` to `OUTLET_MANAGEMENT_FIELDS` in `ropi_pos_2/api/auth.py`.

- [ ] **Step 4: Run migration and verify security & structure tests pass**

Run:
1. `docker exec frappe16-backend-1 bench --site erp.localhost migrate`
2. `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_security`
3. `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.tests.test_app_structure`
Expected: Migration succeeds cleanly; all tests PASS.

---

### Task 2: Backend Refund Codes API & Automation (`ropi_pos_2/api/refund_codes.py` + `shifts.py`)

**Files:**
- Create: `ropi_pos_2/api/refund_codes.py`
- Modify: `ropi_pos_2/api/shifts.py` (hook `rotate_shift_refund_code` inside `open_shift`)
- Test: `ropi_pos_2/ropi_pos_2/tests/test_refund_codes_api.py`

**Interfaces:**
- Consumes: `POS 2 Refund Code`, `POS 2 Outlet` policy fields from Task 1, `require_outlet_access`, `pos2_api_context`, `normalize_code`.
- Produces:
  - Whitelisted endpoints (all `ROLE_MANAGER` min):
    - `get_refund_code_overview(outlet: str, search: str | None = None, include_inactive: bool | int | str = 1) -> dict` returning `{"settings": {...}, "codes": [...]}`
    - `update_refund_code_settings(outlet: str, require_cashier_refund_code=None, refund_code_auto_mode=None, refund_code_length=None) -> dict` returning `{"settings": {...}, "active_auto_code": dict | None}`
    - `create_refund_code(outlet: str, refund_code: str | None = None, auto_generate: bool | int | str = 0, description: str | None = None, max_uses: bool | int | str = 0, valid_from: str | None = None, valid_upto: str | None = None) -> dict`
    - `toggle_refund_code(outlet: str, name: str, is_active: bool | int | str) -> dict`
    - `delete_refund_code(outlet: str, name: str) -> dict` returning `{"deleted": name}`
    - `rotate_refund_code_now(outlet: str) -> dict` returning serialized new auto-code
  - Internal helpers:
    - `ensure_daily_refund_code(outlet: str) -> dict | None`
    - `rotate_shift_refund_code(outlet: str, shift_name: str, shift_label: str = "") -> dict | None`
    - `rotate_daily_refund_codes() -> None` (Frappe daily scheduler target)
    - `validate_and_consume_refund_code(outlet: str, raw_code: str | None, *, order_name: str, actor: str, now_dt=None) -> str`

- [ ] **Step 1: Write failing tests in `ropi_pos_2/ropi_pos_2/tests/test_refund_codes_api.py`**

Cover:
1. `test_cashier_cannot_access_refund_code_management_endpoints`: Cashier calling `get_refund_code_overview`, `create_refund_code`, `update_refund_code_settings`, `rotate_refund_code_now`, `delete_refund_code` raises `frappe.PermissionError`.
2. `test_manual_and_auto_generate_crud_and_outlet_isolation`: Manager creates manual code (`"RF-1001"`), creates random code (`auto_generate=1`), rejects duplicate code, toggles `is_active` off/on, deletes code, and cannot toggle/delete a code from another outlet (`PermissionError`).
3. `test_daily_auto_rotation_creates_once_and_deactivates_stale`: Setting `refund_code_auto_mode = "Daily"` immediately generates one active auto-code for today (`is_auto_generated=1`, `rotation_date=today`, `valid_upto` end of today); calling `get_refund_code_overview` again does not duplicate it; a stale active auto-code with `rotation_date = yesterday` is deactivated automatically when `ensure_daily_refund_code` runs.
4. `test_per_shift_rotation_on_open_shift`: Setting `refund_code_auto_mode = "Per Shift"` and calling `shifts.open_shift()` deactivates any prior active auto-code and creates a new active auto-code linked to the opened shift.
5. `test_rotate_now_and_length_bounds`: `update_refund_code_settings` rejects `refund_code_length` outside `4..10` or invalid `refund_code_auto_mode`; `rotate_refund_code_now` replaces the previous auto-code with a new code of exact configured length using unambiguous chars.

- [ ] **Step 2: Run test to verify it fails**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_refund_codes_api`
Expected: FAIL with `ModuleNotFoundError: No module named 'ropi_pos_2.api.refund_codes'`.

- [ ] **Step 3: Implement `ropi_pos_2/api/refund_codes.py` and hook `shifts.py`**

- Implement unambiguous random code generator `_generate_unique_code(outlet, length)` using `secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789")` with retry loop against DB uniqueness.
- Implement `_compute_effective_status(row, now_dt)` returning `"Inactive"` (if `is_active == 0`), `"Exhausted"` (if `max_uses > 0 and used_count >= max_uses`), `"Expired"` (if `valid_upto` and `now_dt > valid_upto`), or `"Active"`.
- Implement all 6 whitelisted endpoints and 4 internal helpers matching the Interfaces block and Spec Section 2.3.
- In `validate_and_consume_refund_code`: normalize input, reject blank/missing/inactive/not-yet-valid/expired/exhausted with clear Indonesian `ValidationError`, lock row via `FOR UPDATE`, increment `used_count`, update `last_used_at` / `last_used_by` / `last_used_order`, auto-deactivate when `max_uses > 0 and next_used >= max_uses`, and return the normalized code.
- In `ropi_pos_2/api/shifts.py:open_shift`: after inserting the shift, call `rotate_shift_refund_code(clean_outlet, shift_doc.name, clean_label)`.

- [ ] **Step 4: Run refund codes & shifts tests to verify they pass**

Run:
1. `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_refund_codes_api`
2. `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_shifts_api`
Expected: All tests PASS.

---

### Task 3: Backend Order Enforcement & List Enrichment (`ropi_pos_2/api/orders.py`)

**Files:**
- Modify: `ropi_pos_2/api/orders.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_orders_api.py`

**Interfaces:**
- Consumes: `validate_and_consume_refund_code` from Task 2, `POS 2 Order.refund_code_used` & `POS 2 Outlet.require_cashier_refund_code` from Task 1.
- Produces:
  - `void_order(outlet: str, order: str, void_reason: str, refund_code: str | None = None) -> dict`
  - `create_return(outlet: str, order: str, items: list | str, return_reason: str, restore_stock_on_return: bool | int | str = 1, payment_method: str | None = None, refund_code: str | None = None) -> dict`
  - Serialized order rows from `list_orders` and `get_order_detail` include `shift_label: str` and `refund_code_used: str`.

- [ ] **Step 1: Write failing tests in `ropi_pos_2/ropi_pos_2/tests/test_orders_api.py`**

Add tests:
1. `test_cashier_void_and_return_require_refund_code_when_policy_enabled`:
   - Enable `allow_cashier_void = 1` and `require_cashier_refund_code = 1` on outlet.
   - Create a single-use code (`max_uses = 1`) and an expired/inactive code.
   - Cashier calling `void_order` without `refund_code`, with wrong code, or with inactive/expired code raises `frappe.ValidationError` and leaves order `Paid`.
   - Cashier calling `void_order` with valid single-use code succeeds, sets `order.refund_code_used`, increments `used_count` to `1`, and auto-deactivates the code (`is_active == 0`).
   - Second Cashier calling `create_return` with the same exhausted code raises `frappe.ValidationError`.
   - Cashier calling `create_return` with a fresh active code succeeds and records `refund_code_used` on the return order.
   - Manager calling `void_order` and `create_return` WITHOUT `refund_code` succeeds (bypass).
2. `test_list_orders_includes_shift_label_and_refund_code_used`:
   - Verify `list_orders` returns `shift_label` matching the order's `POS 2 Shift.shift_label` and `refund_code_used` when present.

- [ ] **Step 2: Run test to verify it fails**

Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_orders_api`
Expected: FAIL on the new tests (`TypeError: unexpected keyword argument 'refund_code'` / missing `shift_label`).

- [ ] **Step 3: Update `ropi_pos_2/api/orders.py`**

- Add `"refund_code_used"` to `ORDER_BASE_FIELDS` and `"require_cashier_refund_code"` to `_OUTLET_POLICY_FIELDS`.
- In `_serialize_order_list` and `_build_order_detail`: fetch `shift_labels` via `_fetch_outlet_label_map("POS 2 Shift", clean_outlet, ..., "shift_label")` and set `data["shift_label"] = shift_labels.get(data["shift"], "") if data["shift"] else ""` and `data["refund_code_used"] = data["refund_code_used"] or ""`.
- In `void_order`: add `refund_code: str | None = None`; when `access["role_level"] == ROLE_CASHIER and cint(locked_outlet.require_cashier_refund_code) == 1`, call `validate_and_consume_refund_code(clean_outlet, refund_code, order_name=locked_order.name, actor=frappe.session.user, now_dt=void_dt)` inside the savepoint and include `"refund_code_used": consumed_code` in `updates`.
- In `create_return`: add `refund_code: str | None = None`; when `access["role_level"] == ROLE_CASHIER and cint(locked_outlet.require_cashier_refund_code) == 1`, call `validate_and_consume_refund_code(clean_outlet, refund_code, order_name=return_doc.name, actor=frappe.session.user, now_dt=return_dt)` inside the savepoint and save `refund_code_used` on `return_doc`.

- [ ] **Step 4: Run backend order & auth tests to verify they pass**

Run:
1. `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_orders_api`
2. `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_auth_api`
Expected: All tests PASS.

---

### Task 4: Frontend Routing & Expandable `Penjualan` Sidebar Tree

**Files:**
- Create: `POS/src/pages/RefundCodesPage.vue` (minimal placeholder shell in Task 4, completed in Task 6, so router lazy import resolves cleanly)
- Modify: `POS/src/router/index.js`
- Modify: `POS/src/components/layout/AppShell.vue`
- Modify: `POS/src/utils/i18n.js`
- Test: `POS/src/__tests__/router.test.js`
- Test: `POS/src/__tests__/appShell.test.js`

**Interfaces:**
- Produces:
  - Route `/sales/refund-codes` (`name: "RefundCodes"`, `roles: MANAGER_ADMIN`, `meta: { title: "Kode Refund", group: "TRANSAKSI", parent: "Penjualan" }`).
  - Route `/transactions` updated `meta: { roles: ALL_ROLES, title: "Manajemen Penjualan", group: "TRANSAKSI", parent: "Penjualan" }`.
  - Route `/promotions` updated `meta: { roles: MANAGER_ADMIN, title: "Promosi", group: "TRANSAKSI", parent: "Penjualan" }`.
  - `AppShell.vue` renders parent button `[data-nav-parent="Penjualan"]` with `aria-expanded` and `.submenu` / `.submenu-item` tree children.

- [ ] **Step 1: Update failing tests in `POS/src/__tests__/router.test.js` and `POS/src/__tests__/appShell.test.js`**

- In `router.test.js`:
  - Update `EXPECTED_ROUTE_PATHS` to 24 routes including `"/sales/refund-codes"`, and verify Cashier is redirected away from `"/sales/refund-codes"` while Manager and Admin can navigate to it.
- In `appShell.test.js`:
  - Verify `Penjualan` parent button (`[data-nav-parent="Penjualan"]`) renders in sidebar.
  - For Cashier: `Penjualan` contains `/transactions` (`Manajemen Penjualan`) and hides `/sales/refund-codes` and `/promotions`.
  - For Manager & Admin: `Penjualan` contains all 3 child links (`/transactions`, `/sales/refund-codes`, `/promotions`).
  - Navigating to `/transactions` auto-expands `Penjualan` (`aria-expanded="true"`), and clicking the parent toggle collapses/re-expands it cleanly.

- [ ] **Step 2: Run router & AppShell tests to verify they fail**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/router.test.js src/__tests__/appShell.test.js` (workdir `D:\ropi-pos-2\POS`)
Expected: FAIL because `/sales/refund-codes` and `[data-nav-parent="Penjualan"]` do not exist yet.

- [ ] **Step 3: Implement routing & expandable sidebar tree**

- Add minimal `POS/src/pages/RefundCodesPage.vue` stub (will be built out in Task 6).
- Update `POS/src/router/index.js` with `RefundCodes` route and `parent: "Penjualan"` metadata on `Transactions`, `RefundCodes`, and `Promotions` under `group: "TRANSAKSI"`.
- Update `POS/src/components/layout/AppShell.vue`:
  - Add `RefundCodes: "key"` (or `"vpn_key"`) and `PARENT_ICONS = { Penjualan: "receipt_long" }`.
  - Build `visibleNavGroups` entries that preserve single items (`type: "link"`) and group consecutive/shared `meta.parent` routes into `{ type: "group", key, title, icon, children }`.
  - Track `expandedParents` reactive map; auto-expand any parent containing the current active route; toggle on click with `+` / `−` icon (`add` / `remove` in `.nav-toggle-icon`), and render children inside `<div class="submenu" :class="{ open: isParentExpanded(entry) }">` with `<router-link class="submenu-item">`.
- Add any needed nav i18n strings in `POS/src/utils/i18n.js`.

- [ ] **Step 4: Run router & AppShell tests to verify they pass**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/router.test.js src/__tests__/appShell.test.js`
Expected: PASS.

---

### Task 5: Redesign `Manajemen Penjualan` & Refund Code Prompts on Void/Return Dialogs

**Files:**
- Modify: `POS/src/pages/TransactionsPage.vue`
- Modify: `POS/src/components/transactions/OrderVoidDialog.vue`
- Modify: `POS/src/components/transactions/OrderReturnDialog.vue`
- Modify: `POS/src/components/transactions/OrderDetailDialog.vue`
- Modify: `POS/src/utils/i18n.js`
- Test: `POS/src/__tests__/transactionsAndExpensesPages.test.js`

**Interfaces:**
- Consumes:
  - `ropi_pos_2.api.orders.list_orders`, `get_order_detail`, `void_order`, `create_return`, `export_orders_csv` from Task 3.
  - `auth.activeOutlet.require_cashier_refund_code` from Task 1.
- Produces:
  - `OrderVoidDialog` prop `requireRefundCode: Boolean` (default `false`); emits `submit` with `{ reason, refundCode }` (or keeps clean payload contract consumed by `TransactionsPage.vue`) and renders `[data-void-refund-code]` when required.
  - `OrderReturnDialog` prop `requireRefundCode: Boolean` (default `false`); includes `refund_code` in emitted submit payload and renders `[data-return-refund-code]` when required.
  - `TransactionsPage.vue` period controls (`[data-period-preset="today|7d|30d|monthly|custom"]`), status underline tabs (`[data-status-tab="all|Paid|Voided|Returned"]`), 4 KPI cards (`[data-stat-orders]`, `[data-stat-sales]`, `[data-stat-voids]`, `[data-stat-returns]`), sortable `DataTable` with `No. Faktur`, `No. Antrian`, `Pelanggan`, `Tanggal`, `Slot Shift`, `Total`, `Dibayar`, `Metode Pembayaran`, `Status`, optional HPP/Laba, and clickable rows.

- [ ] **Step 1: Update & add failing tests in `POS/src/__tests__/transactionsAndExpensesPages.test.js`**

- Update existing `TransactionsPage` assertions where needed for default 30-day period params (`date_from`, `date_to`, `limit: 200`) and new tab/table structure while preserving HPP masking, CSV export, void/return flows, and outlet-switch lock reset coverage.
- Add tests:
  1. Period presets (`Hari ini`, `7 Hari`, `30 Hari` default, `Bulanan` month picker, `Rentang` custom range with invalid `dateFrom > dateTo` validation error).
  2. Status underline tabs (`Semua`, `Lunas`, `Void`, `Return`) filter table rows client-side while keeping all 4 KPI summary cards anchored to the period total, and column sorting toggles ascending/descending.
  3. Cashier Void & Return dialogs require `[data-void-refund-code]` / `[data-return-refund-code]` when `activeOutlet.require_cashier_refund_code === 1`, block blank code submission, send `refund_code` to `void_order` and `create_return`, and hide the input for Manager.
  4. `OrderDetailDialog` displays `detail.refund_code_used` when present.

- [ ] **Step 2: Run transactions test file to verify failures**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/transactionsAndExpensesPages.test.js`
Expected: FAIL on new period bar, status tabs, and refund code dialog assertions.

- [ ] **Step 3: Implement `Manajemen Penjualan` redesign & Void/Return dialog refund code support**

- Update `POS/src/utils/i18n.js`:
  - `transactions.title`: `"Manajemen Penjualan"`
  - Add clean Indonesian keys for period presets (`Hari ini`, `7 Hari`, `30 Hari`, `Bulanan`, `Rentang`), KPI subtitles (`transaksi tercatat`, `dari transaksi lunas`, `transaksi dibatalkan`, `dokumen return`), tab labels (`Semua`, `Lunas`, `Void`, `Return`), table columns (`No. Faktur`, `No. Antrian`, `Pelanggan`, `Tanggal`, `Slot Shift`, `Total`, `Dibayar`, `Metode Pembayaran`), and refund code input labels/validation.
- Update `OrderVoidDialog.vue` and `OrderReturnDialog.vue`:
  - Add `requireRefundCode: { type: Boolean, default: false }`.
  - Render uppercase monospace input for `Kode Refund` when `requireRefundCode` is true, validate non-empty, trim/uppercase, and include `refund_code` in payload.
- Update `OrderDetailDialog.vue`:
  - Show `Kode Refund` metadata row in audit block when `detail.refund_code_used` is set.
- Redesign `POS/src/pages/TransactionsPage.vue`:
  - Top header (`Manajemen Penjualan` + compact Export CSV & Refresh buttons).
  - Full-width segmented period bar matching ROPI POS (`Hari ini`, `7 Hari`, `30 Hari` default, `Bulanan` with month input, `Rentang` with inline/popover `Dari`–`Sampai` + `Terapkan`).
  - Clean search + `Filter` toolbar card (search input + Filter popover for Metode Pembayaran & custom date sync).
  - 4 compact horizontal KPI cards with soft pastel icon tiles (mint, soft blue, soft amber, soft rose), uppercase micro-label, bold tabular value, and 1-line subtitle.
  - Underline status tabs (`Semua`, `Lunas`, `Void`, `Return`) with counts derived from `orders` (period dataset) so switching tabs filters `filteredOrders` without resetting KPI cards.
  - Sortable `DataTable` (`v-model:sort`, `clickable`, `@open-row="openDetail"`) with zero-padded `queue_number`, `shift_label`, `tender_amount`, and compact action buttons (`@click.stop` so row click doesn't collide).

- [ ] **Step 4: Run transactions tests to verify they pass**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/transactionsAndExpensesPages.test.js`
Expected: PASS.

---

### Task 6: Frontend `Kode Refund` Page, Auth Store Sync, Full Tests & Live Build Verification

**Files:**
- Modify: `POS/src/pages/RefundCodesPage.vue`
- Modify: `POS/src/stores/auth.js` (add lightweight `patchActiveOutlet(patch)` helper)
- Modify: `POS/src/utils/i18n.js` (add `refundCodes.*` keys)
- Create: `POS/src/__tests__/refundCodesPage.test.js`

**Interfaces:**
- Consumes:
  - All 6 endpoints in `ropi_pos_2.api.refund_codes` from Task 2.
  - `CashierDialog`, `ConfirmDialog`, `DataTable`, `EmptyState`, `NoticeBanner`, `StatusBadge`.
- Produces:
  - `auth.patchActiveOutlet(patch: Record<string, unknown>)` updating `activeOutlet` and the matching entry in `outlets`.
  - Complete `RefundCodesPage.vue` with automation settings card, code list, copy button, toggle active, delete confirmation, and create modal.

- [ ] **Step 1: Write failing tests in `POS/src/__tests__/refundCodesPage.test.js`**

Cover:
1. Loads `get_refund_code_overview` for active outlet, displays automation settings (`require_cashier_refund_code`, `refund_code_auto_mode`, `refund_code_length`) and list of codes with status badges (`Aktif`, `Nonaktif`, `Habis`, `Kadaluarsa`).
2. Saving settings calls `update_refund_code_settings` and updates `auth.activeOutlet.require_cashier_refund_code` immediately.
3. Clicking `Putar Kode Sekarang` calls `rotate_refund_code_now` and refreshes the list.
4. Creating a manual code and creating an auto-generated code via the modal calls `create_refund_code` with exact payload (`refund_code` or `auto_generate: 1`, `max_uses`, `description`, `valid_from`, `valid_upto`).
5. Toggling a code calls `toggle_refund_code`, deleting opens `ConfirmDialog` and calls `delete_refund_code`, and switching outlets reloads codes and discards stale responses.

- [ ] **Step 2: Run new test file to verify it fails**

Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/refundCodesPage.test.js`
Expected: FAIL because `RefundCodesPage.vue` is still a stub.

- [ ] **Step 3: Implement `RefundCodesPage.vue`, `auth.patchActiveOutlet`, and `i18n` keys**

- Add `patchActiveOutlet(patch)` to `POS/src/stores/auth.js` and expose it in the store return object.
- Add `refundCodes.*` Indonesian labels to `POS/src/utils/i18n.js`.
- Build `POS/src/pages/RefundCodesPage.vue` matching the compact ROPI POS design language:
  - Header: `Kode Refund` + `+ Tambah Kode` button.
  - Compact Automation Settings card: toggle `Wajibkan Kode Refund untuk Kasir`, mode selector (`Nonaktif`, `Harian`, `Per Shift`), `Panjang Kode` (`4–10`), `Simpan Pengaturan`, and `Putar Kode Sekarang`.
  - Filter row: search input + `Tampilkan nonaktif / habis` checkbox + refresh button.
  - Clean `DataTable`: `Kode` (monospace + 1-click Copy with inline feedback), `Sumber` (`Otomatis` / `Manual`), `Keterangan`, `Pemakaian`, `Berlaku s/d`, `Status`, `Aksi` (Aktifkan/Nonaktifkan + Hapus via `ConfirmDialog`).
  - Add Code modal (`CashierDialog`): manual code input + `Generate Acak` button, `Keterangan`, `Batas Pemakaian` quick chips (`1× Pakai`, `5× Pakai`, `Tak Terbatas`) + number input, optional `Berlaku Mulai` & `Berlaku Sampai`.

- [ ] **Step 4: Run full verification (backend tests, full Vitest suite, production build & live check)**

Run:
1. `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_refund_codes_api`
2. `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_orders_api`
3. `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --module ropi_pos_2.ropi_pos_2.tests.test_security`
4. `npm.cmd run test:run -- --maxWorkers=4` (workdir `D:\ropi-pos-2\POS`) — all test files must pass.
5. `npm.cmd run build` (workdir `D:\ropi-pos-2\POS`) — clean Vite production build.
6. Verify `http://127.0.0.1:8080/ropi-pos-2` serves HTTP 200 with the latest built bundle and backend API responds cleanly.
