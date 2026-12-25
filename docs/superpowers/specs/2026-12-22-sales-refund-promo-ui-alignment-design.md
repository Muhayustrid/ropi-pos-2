# Sales Management, Refund Codes, Promotions & Customer UI Alignment Design

## Goal

Align the ROPI POS 2 Sales Management, Refund Codes, Promotions & Coupons, and Cashier customer-entry flows with the compact ROPI POS reference screenshots while adopting an ERPNext-native multi-condition filter popover across sales pages.

## Scope & Decisions

1. **Shared Period Bar & ERPNext-Native Filter Popover**
   - Extract `POS/src/components/ui/PeriodBar.vue` and `POS/src/utils/periodPresets.js` for consistent segmented period controls (`Hari ini`, `7 Hari`, `30 Hari`, `Bulanan`, `Rentang`) plus inline month/range sub-controls across `TransactionsPage.vue`, `RefundCodesPage.vue`, and `PromotionsPage.vue`.
   - Create `POS/src/components/ui/ErpFilterPopover.vue` and `POS/src/utils/erpFilters.js` providing an ERPNext List View–style filter builder inside the `Filter` button popover:
     - Each condition row contains `[Field select] [Operator select] [Value control] [Remove ×]`.
     - Supported operators depend on field type:
       - `text`: `=` (`Sama dengan`), `!=` (`Tidak sama`), `like` (`Mengandung`)
       - `select`: `=` (`Sama dengan`), `!=` (`Tidak sama`)
       - `number`: `=`, `!=`, `>=`, `<=`
     - Actions: `+ Tambah Filter`, `Hapus Semua`, `Terapkan`, plus live count badge on the `Filter` trigger button.
     - Pure client-side evaluator (`applyErpFilters(rows, conditions, fieldDefs)`) handles all filter matching uniformly across the loaded period dataset while preserving server-side date/search/payment filtering where available.

2. **Refund Codes Redesign & Single-Active Auto-Expire**
   - **Backend (`ropi_pos_2/api/refund_codes.py`)**:
     - Enforce single active code per outlet: creating or rotating a code (`create_refund_code`, `rotate_refund_code_now`, `ensure_daily_refund_code`, `rotate_shift_refund_code`) atomically sets `is_active = 0` on all previously active `POS 2 Refund Code` rows for that outlet before inserting the new code, so any older code immediately expires and cannot be redeemed.
     - Extend `get_refund_code_overview(outlet, search=None, include_inactive=1, date_from=None, date_to=None)` to filter the returned `codes` list by `creation` date window (`date_from`..`date_to`) when provided, and always return `active_code` (the single currently usable active code for the outlet, or `None`) alongside `settings` and `codes`.
     - Existing `POS 2 Refund Code` security (`MANAGER_MIN_DOCTYPES`), Cashier Void/Return enforcement (`validate_and_consume_refund_code` with `FOR UPDATE`), and Daily/Per-Shift automation remain intact.
   - **Frontend (`POS/src/pages/RefundCodesPage.vue`)**:
     - Header: `Kode Refund` title on left; compact `Pengaturan` icon/button on right opening a clean settings dialog (`Wajibkan Kode Refund untuk Kasir`, `Otomatisasi Rotasi`, `Panjang Kode`).
     - `PeriodBar` (default `Hari ini`) directly under the title.
     - Search card (`Cari kode refund...`) + ERPNext-native `Filter` button (fields: `Status`, `Sumber`, `Kode`, `Keterangan`).
     - 2-column grid below (stacks on `< 900px`):
       - **Left card ("Kode refund hari ini")**: centered large blue active code (or `Tidak tersedia` when none), helper caption (`Kode aktif hanya menampilkan kode yang Anda buat.` / expiry note), primary blue `Salin kode` button (disabled when no active code, shows inline copied feedback), and outline `Buat baru` button (1-click calls `rotate_refund_code_now`, immediately generating a fresh random code and expiring any previous active code).
       - **Right panel**: list of refund codes matching the active period, search, and ERPNext filter conditions (showing monospace code, status badge `Aktif` / `Hangus` / `Habis` / `Kadaluarsa`, source tag, creation timestamp, usage count, and last user), or centered empty card `Tidak ada kode refund yang sesuai.`.

3. **Sales Management Table & Slide-Over Transaction Detail Drawer**
   - **Table (`POS/src/pages/TransactionsPage.vue`)**:
     - Use shared `PeriodBar` (default `30 Hari`) + search card with ERPNext-native `Filter` popover (fields: `Metode Pembayaran`, `Status`, `Total`, `Pelanggan`, `Kasir`).
     - Remove the `Aksi` column completely; display clear `Status` badges (`Lunas`, `Void`, `Return`) alongside invoice number, queue number, customer, date, shift slot, total, paid, payment method (and HPP/Gross Profit for Manager/Admin).
     - Clicking any row opens the Transaction Detail slide-over drawer.
   - **Slide-Over Detail Drawer (`POS/src/components/transactions/OrderDetailDialog.vue`)**:
     - Redesign as a right-hand slide-over drawer (`max-width: 480px`, full viewport height, smooth backdrop) matching the ROPI POS reference screenshot:
       - Top bar: `Detail Transaksi` + square `×` close button.
       - Soft tinted metadata card (`#f8fafc`): `Status` (green for Lunas, amber/red for Void/Return), `No. Struk`, `No. Antrian`, `Tanggal`, `Pembayaran`, `Customer`, plus conditional rows for `Shift`, `Kode Refund`, `Alasan Void`, `Alasan Return`, `Catatan`.
       - `Item` section: clean rounded cards per order line showing item name, package selections/notes, `qty × unit_price` subtitle on left, and `line_total` right-aligned.
       - Totals block: `Subtotal`, optional discount/service/tax/rounding rows, bold blue `Total`, `Bayar`, green `Kembali`, plus compact HPP / Laba Kotor block for Manager/Admin and Return history list if present.
       - Sticky bottom action stack (full-width buttons):
         1. Primary blue `Cetak Struk` (customer receipt)
         2. Secondary outline `Cetak Struk Dapur` (kitchen slip, shown for non-return orders)
         3. Secondary outline `Return` (shown when `detail.can_return`)
         4. Danger outline `Void` (shown when `detail.can_void`)

4. **Promotions & Coupons Alignment**
   - **`POS/src/pages/PromotionsPage.vue`**:
     - Add shared `PeriodBar` (`Hari ini`, `7 Hari`, `30 Hari`, `Bulanan`, `Rentang`, default `30 Hari`) matching Sales Management.
     - Add search card (`Cari promo atau kode kupon...`) + ERPNext-native `Filter` popover (fields tailored to active tab: `Status`, `Tipe Diskon`, `Cakupan` / `Kode Kupon`, `Minimal Belanja`).
     - Period filtering matches records whose validity window overlaps the selected period (records without `valid_from` and `valid_upto` always match as evergreen; records with bounds match if `valid_from <= periodEnd` and `valid_upto >= periodStart`).
     - Keep underline tabs (`Promo` / `Kupon`) with counts, create/edit/delete modals, and `Tampilkan nonaktif` filter capability.

5. **Remove Customer Feature (UI Only)**
   - Remove the `/customers` route from `POS/src/router/index.js`, remove `Customers` icon/navigation from `POS/src/components/layout/AppShell.vue`, and remove `POS/src/pages/CustomersPage.vue` plus `POS/src/__tests__/customersPage.test.js` (update `router.test.js`, `appShell.test.js`, `cashierPage.test.js`).
   - Simplify `POS/src/components/cashier/CashierCustomerPicker.vue` into a single clean free-text customer name input bound to `cart.buyerName` (`Nama pelanggan (opsional)`), removing the customer picker modal, search API call, and inline create customer form.
   - Keep `POS 2 Customer` DocType, backend APIs, and `POS 2 Order.customer` link passive in the backend so historical order records and existing backend tests remain intact.

## Architecture & File Map

- **Backend**:
  - `ropi_pos_2/api/refund_codes.py`: single-active invalidation on code creation/rotation + `date_from`/`date_to` filtering + `active_code` response field.
  - `ropi_pos_2/ropi_pos_2/tests/test_refund_codes_api.py`: verify creating/rotating a code deactivates all prior active codes (cannot be redeemed by Cashier), plus `active_code` and date-range filtering in `get_refund_code_overview`.
- **Frontend Shared**:
  - `POS/src/utils/periodPresets.js`: shared period preset definitions & date-range computation (`today`, `7d`, `30d`, `monthly`, `custom`).
  - `POS/src/utils/erpFilters.js`: ERPNext-style operator metadata & pure filter matcher.
  - `POS/src/components/ui/PeriodBar.vue`: shared segmented period bar + month/custom-range sub-bar.
  - `POS/src/components/ui/ErpFilterPopover.vue`: shared search + ERPNext-native `Filter` popover builder.
- **Frontend Pages & Components**:
  - `POS/src/pages/RefundCodesPage.vue`: 2-column ROPI POS layout + 1-click `Buat baru` + settings dialog.
  - `POS/src/pages/TransactionsPage.vue`: `PeriodBar` + `ErpFilterPopover`, no `Aksi` column, row click opens drawer.
  - `POS/src/components/transactions/OrderDetailDialog.vue`: right-hand slide-over drawer with stacked print/return/void actions.
  - `POS/src/pages/PromotionsPage.vue`: `PeriodBar` + `ErpFilterPopover` + underline tabs alignment.
  - `POS/src/components/cashier/CashierCustomerPicker.vue`: single free-text `buyerName` input.
  - `POS/src/router/index.js`, `POS/src/components/layout/AppShell.vue`, `POS/src/utils/i18n.js`: remove Customers UI route/nav and add new UI strings.
  - Delete `POS/src/pages/CustomersPage.vue` and `POS/src/__tests__/customersPage.test.js` (and remove stale test cases in `cashierPage.test.js`, `router.test.js`, `appShell.test.js`).

## Testing & Verification Plan

- Backend Frappe tests: `test_refund_codes_api`, `test_orders_api` (refund code tests).
- Frontend Vitest: unit tests for `erpFilters` & `periodPresets`, updated `refundCodesPage.test.js`, `transactionsAndExpensesPages.test.js`, `promotionsPage.test.js`, `cashierPage.test.js`, `router.test.js`, `appShell.test.js`, full `npm.cmd run test:run -- --maxWorkers=4`.
- Material Symbols ligature check on `material-symbols-rounded-subset.ttf` for all new/edited icons.
- Production Vite build (`npm.cmd run build`), Frappe cache clear + backend container restart, and live HTTP check on `http://localhost:8080/ropi-pos-2`.
