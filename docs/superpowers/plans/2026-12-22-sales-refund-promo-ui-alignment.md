# Sales Management, Refund Codes, Promotions & Customer UI Alignment Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Align Refund Codes, Sales Management + Slide-over Transaction Detail Drawer, Promotions & Coupons, and Cashier customer-name input with the ROPI POS reference screenshots while adding an ERPNext-native multi-condition filter popover across sales pages.

**Architecture:** Build two shared UI primitives (`PeriodBar.vue` + `periodPresets.js` and `ErpFilterPopover.vue` + `erpFilters.js`) so Sales Management, Refund Codes, and Promotions share identical period selection and ERPNext-style multi-condition filtering. Enforce single-active auto-expire on the backend in `ropi_pos_2/api/refund_codes.py`, reshape `OrderDetailDialog.vue` into a right-hand slide-over drawer with stacked print/return/void buttons while removing the table `Aksi` column, and strip the Customer master UI while keeping `POS 2 Customer` passive in the backend.

**Tech Stack:** Frappe 16 / Python (`ropi_pos_2`), Vue 3 + Pinia + Vue Router (`POS`), Vitest, Vite 8.

**Spec:** `docs/superpowers/specs/2026-12-22-sales-refund-promo-ui-alignment-design.md`

## Global Constraints

- Only use Material Symbols ligatures verified present in `POS/src/assets/fonts/material-symbols-rounded-subset.ttf` (233 ligatures; verify before building).
- Keep `POS 2 Customer` DocType, `POS 2 Order.customer`, and backend customer endpoints intact and passive so historical orders and backend tests never break.
- Run Vitest with `npm.cmd run test:run -- --maxWorkers=4` in `D:\ropi-pos-2\POS`; run Frappe `bench run-tests` commands sequentially inside `frappe16-backend-1`.
- Never commit or push without explicit user authorization.
- All UI copy is Indonesian via `POS/src/utils/i18n.js`; code comments/plans/specs stay English.

## Review Focus

- Creating or rotating a refund code must deactivate ALL prior active codes in that outlet (both manual and auto-generated), not only `is_auto_generated = 1`, and must NOT touch codes in another outlet.
- Clicking `Buat baru` when an active code already exists must immediately replace it so the old code fails Cashier redemption in `validate_and_consume_refund_code`.
- `ErpFilterPopover` must ignore incomplete rows (missing value) on apply, support numeric comparisons (`>=`, `<=`) cleanly even when values arrive as formatted strings/numbers, and reset cleanly on outlet switch.
- `OrderDetailDialog` slide-over drawer must trap/handle Escape & backdrop clicks safely without closing while printing/submitting Void/Return, and show `Cetak Struk`, `Cetak Struk Dapur` (non-return only), `Return` (`can_return`), and `Void` (`can_void`).
- Removing Customer UI must leave `CashierPage` able to submit an order with a typed `buyer_name` (and empty `buyer_name` defaulting to `Walk-in Customer` display) with zero calls to `list_customers` or `save_customer`.

---

## File Structure

- **Backend**:
  - Modify `ropi_pos_2/api/refund_codes.py` — single-active invalidation helper, `date_from`/`date_to` filtering, `active_code` in overview payload.
  - Modify `ropi_pos_2/ropi_pos_2/tests/test_refund_codes_api.py` — test single-active expiration across manual + rotate + toggle + cross-outlet isolation + date filter.
- **Shared Frontend Primitives**:
  - Create `POS/src/utils/periodPresets.js` — preset list (`today`, `7d`, `30d`, `monthly`, `custom`) and date-range resolver.
  - Create `POS/src/utils/erpFilters.js` — ERPNext-style field/operator definitions and pure row matcher `applyErpFilters`.
  - Create `POS/src/components/ui/PeriodBar.vue` — segmented period bar + inline month/range pickers.
  - Create `POS/src/components/ui/ErpFilterPopover.vue` — search input + ERPNext-native multi-row `Filter` popover.
  - Create `POS/src/__tests__/erpFiltersAndPeriod.test.js` — unit tests for `periodPresets`, `erpFilters`, and `ErpFilterPopover`.
- **Refund Codes Page**:
  - Modify `POS/src/pages/RefundCodesPage.vue` — 2-column ROPI POS layout, `PeriodBar`, `ErpFilterPopover`, 1-click `Buat baru`, compact Settings dialog.
  - Modify `POS/src/__tests__/refundCodesPage.test.js` — test 2-column active card, 1-click generate, copy, history filter, settings dialog.
- **Sales Management & Slide-Over Detail Drawer**:
  - Modify `POS/src/components/transactions/OrderDetailDialog.vue` — right-hand slide-over drawer matching Image 2 with stacked `Cetak Struk`, `Cetak Struk Dapur`, `Return`, `Void`.
  - Modify `POS/src/pages/TransactionsPage.vue` — adopt `PeriodBar` + `ErpFilterPopover`, remove `Aksi` column, keep Status badges & row-click drawer open.
  - Modify `POS/src/__tests__/transactionsAndExpensesPages.test.js` — assert no action column buttons on table rows, drawer actions, and ERPNext filter popover.
- **Promotions & Coupons Alignment**:
  - Modify `POS/src/pages/PromotionsPage.vue` — adopt `PeriodBar` (default `30d`) + `ErpFilterPopover` + underline tabs alignment.
  - Modify `POS/src/__tests__/paymentPromoCustomerPages.test.js` — remove CustomersPage suite, add Promotions period + ERPNext filter tests.
- **Customer UI Removal**:
  - Delete `POS/src/pages/CustomersPage.vue`.
  - Modify `POS/src/components/cashier/CashierCustomerPicker.vue` — single free-text `buyerName` input.
  - Modify `POS/src/router/index.js`, `POS/src/components/layout/AppShell.vue`, `POS/src/utils/i18n.js`.
  - Modify `POS/src/__tests__/router.test.js`, `POS/src/__tests__/appShell.test.js`, `POS/src/__tests__/cashierPage.test.js`.

---

### Task 1: Backend Single-Active Refund Code Auto-Expire & Date Filtering

**Files:**
- Modify: `ropi_pos_2/api/refund_codes.py`
- Test: `ropi_pos_2/ropi_pos_2/tests/test_refund_codes_api.py`

**Interfaces:**
- Produces:
  - `get_refund_code_overview(outlet: str, search: str | None = None, include_inactive: bool | int | str = 1, date_from: str | None = None, date_to: str | None = None) -> dict` returning `{ "settings": dict, "active_code": dict | None, "codes": list[dict] }`
  - `create_refund_code(...) -> dict` (deactivates all prior active codes in `outlet` before insert)
  - `rotate_refund_code_now(outlet: str) -> dict` (deactivates ALL prior active codes in `outlet` — manual and auto — before inserting new active code)
  - `toggle_refund_code(outlet: str, name: str, is_active: ...) -> dict` (when activating, deactivates other active codes in `outlet`)

- [ ] **Step 1: Write failing backend tests in `ropi_pos_2/ropi_pos_2/tests/test_refund_codes_api.py`**
  - Update `test_manual_and_auto_generate_crud_and_outlet_isolation` to assert creating a second code deactivates the first (`is_active == 0`, `effective_status == "Inactive"`), and activating the first deactivates the second, without touching `outlet_b`.
  - Add `test_rotate_now_expires_previous_code_for_cashier_and_overview_supports_date_filter`:
    - Create/rotate code A in `outlet_a` and code B in `outlet_b`.
    - Rotate again in `outlet_a` -> code C active, code A `is_active == 0`, code B in `outlet_b` still `is_active == 1`.
    - `validate_and_consume_refund_code(outlet_a, code_a)` raises `frappe.ValidationError`; `code_c` succeeds.
    - `get_refund_code_overview(outlet_a, date_from=today(), date_to=today())` returns `active_code["refund_code"] == code_c` and excludes rows created outside the date window.

- [ ] **Step 2: Run backend tests to verify failure**
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_refund_codes_api`
  - Expected: FAIL on single-active assertions and missing `date_from`/`active_code`.

- [ ] **Step 3: Implement single-active invalidation and overview filtering in `ropi_pos_2/api/refund_codes.py`**
  - Add `_deactivate_active_codes(outlet: str, exclude_name: str | None = None) -> None` that updates all `POS 2 Refund Code` rows with `outlet = outlet` and `is_active = 1` (excluding `exclude_name` if given) to `is_active = 0`.
  - Call `_deactivate_active_codes(clean_outlet)` inside `create_refund_code`, `_insert_auto_code` (used by `rotate_refund_code_now`, `ensure_daily_refund_code`, `rotate_shift_refund_code`), and inside `toggle_refund_code` when `next_active == 1`.
  - Update `get_refund_code_overview` to accept optional `date_from` and `date_to` (validated via `getdate`), compute `active_code` (first code with `effective_status == "Active"`, independent of date filter), and filter `codes` by `date_from <= getdate(row.creation) <= date_to` when bounds are supplied.

- [ ] **Step 4: Run backend tests to verify pass**
  - Run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_refund_codes_api`
  - Also run: `docker exec frappe16-backend-1 bench --site erp.localhost run-tests --app ropi_pos_2 --module ropi_pos_2.ropi_pos_2.tests.test_orders_api --test test_cashier_void_and_return_enforce_refund_code_while_manager_bypasses`
  - Expected: All PASS.

---

### Task 2: Shared `PeriodBar` & ERPNext-Native `ErpFilterPopover`

**Files:**
- Create: `POS/src/utils/periodPresets.js`
- Create: `POS/src/utils/erpFilters.js`
- Create: `POS/src/components/ui/PeriodBar.vue`
- Create: `POS/src/components/ui/ErpFilterPopover.vue`
- Modify: `POS/src/utils/i18n.js`
- Test: `POS/src/__tests__/erpFiltersAndPeriod.test.js`

**Interfaces:**
- Produces:
  - `PERIOD_PRESETS`: `[{ key: "today" | "7d" | "30d" | "monthly" | "custom", labelKey }]`
  - `resolvePresetRange(presetKey, { month, customFrom, customTo, now }) -> { dateFrom: string, dateTo: string }`
  - `dateRangeOverlaps(validFrom, validUpto, periodFrom, periodTo) -> boolean`
  - `getOperatorsForField(fieldDef) -> Array<{ value: "=" | "!=" | "like" | ">=" | "<=", labelKey: string }>`
  - `applyErpFilters(rows, conditions, fieldDefs) -> Array`
  - `<PeriodBar v-model:preset="..." v-model:date-from="..." v-model:date-to="..." @change="..." />`
  - `<ErpFilterPopover v-model:search="..." v-model:conditions="..." :fields="..." :placeholder="..." @search-input="..." @apply="..." @reset="..." />`

- [ ] **Step 1: Write failing unit tests in `POS/src/__tests__/erpFiltersAndPeriod.test.js`**
  - Test `resolvePresetRange` for `today`, `7d`, `30d`, `monthly` (`2026-12`), and `custom`.
  - Test `dateRangeOverlaps` for evergreen (`null`/`null`), open-ended, overlapping, and non-overlapping windows.
  - Test `applyErpFilters` with `=`, `!=`, `like` (case-insensitive), `>=`, `<=` (numeric coercion), and ignoring incomplete rows with empty value.
  - Mount `ErpFilterPopover`: open popover on `Filter` click, add condition row (`+ Tambah Filter`), pick field/operator/value, click `Terapkan`, verify `update:conditions` & `apply` emit, badge count updates, and `Hapus Semua` clears all conditions.

- [ ] **Step 2: Run test to verify failure**
  - Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/erpFiltersAndPeriod.test.js`
  - Expected: FAIL (modules missing).

- [ ] **Step 3: Implement `periodPresets.js`, `erpFilters.js`, `PeriodBar.vue`, `ErpFilterPopover.vue`, and i18n keys**
  - Add concise Indonesian i18n keys (`filters.add`, `filters.clearAll`, `filters.apply`, `filters.opEq`, `filters.opNeq`, `filters.opLike`, `filters.opGte`, `filters.opLte`, `filters.valuePlaceholder`, `filters.emptyHint`, `filters.removeRow`).
  - Keep `PeriodBar.vue` visually identical to the ROPI POS segmented white bar (`Hari ini | 7 Hari | 30 Hari | Bulanan | Rentang`) with active blue pill (`#0070cc`).
  - Build `ErpFilterPopover.vue` matching the ERPNext List View popover style (crisp white card shadow anchored under the `Filter` button, condition rows in compact 1-line grid, `+ Tambah Filter` ghost button, footer with `Hapus Semua` & blue `Terapkan`).

- [ ] **Step 4: Run test to verify pass**
  - Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/erpFiltersAndPeriod.test.js`
  - Expected: PASS.

---

### Task 3: Redesign `RefundCodesPage.vue` (Image 1 Layout + 1-Click Generate)

**Files:**
- Modify: `POS/src/pages/RefundCodesPage.vue`
- Modify: `POS/src/utils/i18n.js`
- Test: `POS/src/__tests__/refundCodesPage.test.js`

**Interfaces:**
- Consumes: `PeriodBar.vue`, `ErpFilterPopover.vue`, `ropi_pos_2.api.refund_codes.{get_refund_code_overview, rotate_refund_code_now, update_refund_code_settings}`

- [ ] **Step 1: Update `POS/src/__tests__/refundCodesPage.test.js` with failing expectations for the new ROPI POS layout**
  - Assert default period preset is `today` (`Hari ini`) and sends `date_from`/`date_to` to `get_refund_code_overview`.
  - Assert left card displays `Tidak tersedia` with disabled `[data-rc-copy-active]` when `active_code` is null, and displays the active code with enabled copy button when present.
  - Assert clicking `[data-rc-generate-now]` (`Buat baru`) directly calls `rotate_refund_code_now` (1 click, no create modal), updates the active card, and refreshes the history list.
  - Assert right panel shows empty message `Tidak ada kode refund yang sesuai.` when filtered list is empty, and shows history rows when codes exist.
  - Assert ERPNext filter popover filters the history panel by status/source.
  - Assert clicking `[data-rc-open-settings]` opens the compact Settings dialog and saves policy settings synced to `auth.activeOutlet`.

- [ ] **Step 2: Run test to verify failure**
  - Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/refundCodesPage.test.js`
  - Expected: FAIL.

- [ ] **Step 3: Refactor `POS/src/pages/RefundCodesPage.vue` to match Image 1**
  - Header: `Kode Refund` title + compact `Pengaturan` button (`tune` / `settings` icon — verify in font subset).
  - `PeriodBar` (default `today`) -> `ErpFilterPopover` (`Cari kode refund...`, fields: Status, Sumber, Kode, Keterangan).
  - 2-column grid (`minmax(280px, 340px) minmax(0, 1fr)`):
    - Left card: `Kode refund hari ini`, big blue display code (`#0070cc`, monospace/bold) or `Tidak tersedia`, caption `Kode aktif hanya menampilkan kode yang Anda buat.` (or usage/expiry summary when active), 2 buttons side-by-side (`Salin kode` primary blue, `Buat baru` outline white).
    - Right panel: clean card showing history items (code, status badge `Aktif` / `Hangus` / `Habis` / `Kadaluarsa`, source pill, timestamp, usage count, last user) or centered muted `Tidak ada kode refund yang sesuai.`.
  - Compact `CashierDialog` for Settings (require toggle, auto-rotation mode, code length).

- [ ] **Step 4: Run test to verify pass**
  - Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/refundCodesPage.test.js`
  - Expected: PASS.

---

### Task 4: Sales Management Table Cleanup & Slide-Over `OrderDetailDialog` (Image 2)

**Files:**
- Modify: `POS/src/components/transactions/OrderDetailDialog.vue`
- Modify: `POS/src/pages/TransactionsPage.vue`
- Modify: `POS/src/utils/i18n.js`
- Test: `POS/src/__tests__/transactionsAndExpensesPages.test.js`

**Interfaces:**
- Consumes: `PeriodBar.vue`, `ErpFilterPopover.vue`, `printCustomerReceipt`, `printKitchenSlip`

- [ ] **Step 1: Update `POS/src/__tests__/transactionsAndExpensesPages.test.js` with failing expectations**
  - Assert `TransactionsPage` table does NOT render inline `Void`/`Return`/`Lihat` action buttons inside table rows (`[data-open-void]`, `[data-open-return]`, `[data-open-detail]` removed from table; clicking the row opens the slide-over drawer).
  - Assert `OrderDetailDialog` renders as slide-over drawer (`[data-order-detail-drawer]`) with info card (`Status`, `No. Struk`, `No. Antrian`, `Tanggal`, `Pembayaran`, `Customer`), item cards (`qty × price`), totals (`Subtotal`, `Total`, `Bayar`, `Kembali`), and stacked action buttons: `[data-detail-print-receipt]`, `[data-detail-print-kitchen]`, `[data-detail-return]`, `[data-detail-void]`.
  - Assert ERPNext filter popover filters transactions by payment method / status / total / customer / cashier.

- [ ] **Step 2: Run test to verify failure**
  - Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/transactionsAndExpensesPages.test.js`
  - Expected: FAIL.

- [ ] **Step 3: Redesign `OrderDetailDialog.vue` into right-hand slide-over drawer & update `TransactionsPage.vue`**
  - In `OrderDetailDialog.vue`:
    - Teleport right-anchored drawer overlay (`role="dialog"`, `aria-modal="true"`, backdrop click & Escape guard when `!busy && !printingKind`).
    - Match Image 2 visual hierarchy: crisp white 480px panel, header `Detail Transaksi` + square `×` button, soft `#f8fafc` info card with key-value rows (Status green `#16a34a` for Lunas, amber/red for Void/Return), `Item` section with rounded item cards (`qty × unit_price` muted subtitle, right-aligned line total), Totals section with large blue `Total` (`#0070cc`), `Bayar`, green `Kembali`, optional Manager/Admin HPP summary & returns list, and full-width bottom buttons: primary blue `Cetak Struk`, outline `Cetak Struk Dapur`, outline `Return`, outline danger `Void`.
  - In `TransactionsPage.vue`:
    - Replace duplicated period bar & `FilterBar` with shared `PeriodBar` + `ErpFilterPopover`.
    - Remove `actions` column from `columns` and remove `#cell-actions` slot; keep clear `Status` column (`Lunas`, `Void`, `Return`) and clickable rows.

- [ ] **Step 4: Run test to verify pass**
  - Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/transactionsAndExpensesPages.test.js`
  - Expected: PASS.

---

### Task 5: Align `PromotionsPage.vue` with `PeriodBar` & ERPNext Filter Popover

**Files:**
- Modify: `POS/src/pages/PromotionsPage.vue`
- Modify: `POS/src/utils/i18n.js`
- Test: `POS/src/__tests__/paymentPromoCustomerPages.test.js`

**Interfaces:**
- Consumes: `PeriodBar.vue`, `ErpFilterPopover.vue`, `dateRangeOverlaps`

- [ ] **Step 1: Add failing Promotions period & ERPNext filter tests in `POS/src/__tests__/paymentPromoCustomerPages.test.js`**
  - Assert `PromotionsPage` renders `PeriodBar` (`Hari ini`, `7 Hari`, `30 Hari`, `Bulanan`, `Rentang`) and `ErpFilterPopover`.
  - Assert switching period preset filters promos/coupons by validity window overlap (keeping unbounded/evergreen items visible and hiding out-of-range bounded promos).
  - Assert applying ERPNext filter conditions (e.g. `discount_type = Percent`, `min_order_amount >= 50000`, `promo_name like ...`) filters rows cleanly on both Promo and Kupon tabs.

- [ ] **Step 2: Run test to verify failure**
  - Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/paymentPromoCustomerPages.test.js`
  - Expected: FAIL.

- [ ] **Step 3: Update `POS/src/pages/PromotionsPage.vue`**
  - Add header (`Promosi` + `Tambah Promo`/`Tambah Kupon` + refresh), `PeriodBar` (default `30d`), `ErpFilterPopover` (search + tab-specific fields: Status, Tipe Diskon, Cakupan / Kode Kupon, Minimal Belanja), and clean underline tabs (`Promo` / `Kupon`) matching `TransactionsPage`.
  - Apply period overlap + search + ERPNext filter conditions reactively; preserve all existing create/edit/delete modals and API calls.

- [ ] **Step 4: Run test to verify pass**
  - Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/paymentPromoCustomerPages.test.js`
  - Expected: PASS.

---

### Task 6: Remove Customer Feature UI & Simplify Cashier Customer Name Input

**Files:**
- Delete: `POS/src/pages/CustomersPage.vue`
- Modify: `POS/src/components/cashier/CashierCustomerPicker.vue`
- Modify: `POS/src/router/index.js`
- Modify: `POS/src/components/layout/AppShell.vue`
- Modify: `POS/src/utils/i18n.js`
- Test: `POS/src/__tests__/cashierPage.test.js`, `POS/src/__tests__/router.test.js`, `POS/src/__tests__/appShell.test.js`, `POS/src/__tests__/paymentPromoCustomerPages.test.js`

**Interfaces:**
- Modifies: `CashierCustomerPicker.vue` keeps the same tag name (no props required) so `CashierCartPanel.vue` needs zero breaking edits, rendering a single free-text input bound to `cart.buyerName`.

- [ ] **Step 1: Update tests to assert Customer UI removal & free-text buyer name input**
  - `router.test.js`: remove `/customers` from `ALL_ROUTE_PATHS` and role-allowed list (23 routes total), assert `/customers` redirects/falls back instead of matching a Customers route.
  - `appShell.test.js`: assert `Pelanggan` link does NOT appear in sidebar for Cashier, Manager, or Admin.
  - `paymentPromoCustomerPages.test.js`: remove the `CustomersPage` describe block.
  - `cashierPage.test.js`: replace customer picker modal / `list_customers` / `save_customer` tests with free-text `buyerName` input test (`[data-buyer-name-input]`) verifying typing customer name populates `cart.buyerName` and sends `buyer_name` on checkout without calling `list_customers` or `save_customer`.

- [ ] **Step 2: Run affected tests to verify failure**
  - Run: `npm.cmd run test:run -- --maxWorkers=4 src/__tests__/router.test.js src/__tests__/appShell.test.js src/__tests__/cashierPage.test.js`
  - Expected: FAIL while `/customers` route & modal picker still exist.

- [ ] **Step 3: Remove Customer UI and simplify `CashierCustomerPicker.vue`**
  - Delete `POS/src/pages/CustomersPage.vue`.
  - Remove `CustomersPage` import & `/customers` route from `POS/src/router/index.js`.
  - Remove `Customers: "people"` from `ROUTE_ICONS` in `POS/src/components/layout/AppShell.vue`.
  - Simplify `POS/src/components/cashier/CashierCustomerPicker.vue` to a single clean full-width text input with `person` icon bound to `cart.buyerName` (`placeholder="Nama pelanggan (opsional)"`) plus a subtle inline clear `×` button when non-empty.

- [ ] **Step 4: Run full verification suite, font check, production build, and live HTTP check**
  - Run full Vitest suite: `npm.cmd run test:run -- --maxWorkers=4` (all files pass).
  - Verify every Material Symbols ligature used in modified Vue files exists in `POS/src/assets/fonts/material-symbols-rounded-subset.ttf`.
  - Run backend tests: `test_refund_codes_api`, `test_orders_api` (refund code tests).
  - Build production bundle: `npm.cmd run build` in `D:\ropi-pos-2\POS`.
  - Clear Frappe cache & restart backend: `docker exec frappe16-backend-1 bench --site erp.localhost clear-cache; docker restart frappe16-backend-1`.
  - Verify `http://127.0.0.1:8080/ropi-pos-2` returns `200` with new asset hash, and update `PROJECT_STATE.md`.
