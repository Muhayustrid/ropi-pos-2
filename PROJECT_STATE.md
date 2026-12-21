# PROJECT_STATE — ropi_pos_2

## Status
- **Phase 1 (Foundation) complete on branch `feat/phase1-foundation`, pending final review and browser visual verification.**
- Task 1 complete: standalone Frappe v16 app scaffold (`ropi_pos_2`) with zero ERPNext/HRMS dependency, SPA route `/ropi-pos-2`, and role/settings install hooks.
- Task 2 complete: isolated Frappe-only Docker lab (`ropi-pos-2-lab`, site `ropi-pos-2.localhost` on port `8006`).
- Task 3 complete: `ropi_pos_2/validation.py` plus 13 master DocTypes and 4 child tables (`POS 2 Settings` through `POS 2 Coupon`) migrated with DB unique constraints and role/outlet hardening.
- Task 4 complete: 4 transaction/utility/release DocTypes + 2 child tables (`POS 2 Shift`, `POS 2 Shift Payment`, `POS 2 Order`, `POS 2 Order Item`, `POS 2 Queue Counter`, `POS 2 APK Release`) and `POS2Outlet.on_trash()` / `POS2APKRelease.on_trash()` guards migrated with exact DB unique indexes.
- Task 5 complete: multi-outlet permission query conditions, `has_permission` hooks for 16 DocTypes, scoped Desk guard (`302` HTTPException in WSGI), and `POS 2 User Access` privilege-escalation hardening.
- Task 6 complete: auth/context API (`ropi_pos_2.api.auth`), `/ropi-pos-2` SPA route handler, `/ropi-pos-2-sw.js` endpoint (`Service-Worker-Allowed: /ropi-pos-2`, `Cache-Control: no-cache`), credential scrubbing, and WSGI auth round-trip tests.
- Task 7 complete: Vue 3 + Vite + Pinia + Tailwind SPA scaffold under `POS/`, `cashier-v2` stylesheet port, 23 spec routes with role guards, `LoginPage.vue`, `i18n.js` helpers, and offline-ready bundled fonts.
- Task 8 complete: `AppShell.vue` with 5 role-filtered navigation groups (`TRANSAKSI`, `STOK & BELANJA`, `KEUANGAN & LAPORAN`, `KATALOG`, `ADMIN`), outlet switcher, `MODE TRAINING` badge, shift status pill, user menu + logout, responsive mobile drawer, 10 clean reusable UI components in `POS/src/components/ui/` (zero `frappe-ui` / `pos_next` coupling), shared `useFormSheetLayout` composable, polished `PlaceholderPage.vue`, and Vitest coverage (23/23 passing alongside 43/43 Frappe integration tests and 3/3 structure tests).

## Next Steps
- Complete final Phase 1 review and browser visual verification on `http://ropi-pos-2.localhost:8006/ropi-pos-2`.
- Start Phase 2: master data management APIs/UI, outlet & HQ settings, menu duplication, and training mode workflows.

## Known Issues
- `POS/vite.config.js:20` still has a stale comment mentioning `scope "/"` (runtime header and `POS/src/main.js` correctly use `/ropi-pos-2`).
- `ropi_pos_2/api/auth.py` currently includes `is_training` only in `OUTLET_MANAGEMENT_FIELDS` (Manager/Admin); Cashiers will not see the `MODE TRAINING` badge in `AppShell.vue` until `is_training` is exposed in `OUTLET_OPERATIONAL_FIELDS` (if desired).
- Private media upload guards (including APK 32 MB / private enforcement) and API-layer locking for concurrent shift opens land in Phase 2 / Phase 6.
- Four UI SFCs (`AppShell.vue`, `CashierDialog.vue`, `DataTable.vue`, `NoticeBanner.vue`) exceed 300 lines due to scoped responsive CSS; template/script sections remain compact.
- Frappe test run logs one upstream `V17FrappeDeprecationWarning` (`limit_page_length` in `frappe/model/qb_query.py:163`).

## Changelog
- **2026-12-21:** Task 8: added `AppShell.vue` (5 role-filtered nav groups derived from `appRoutes`, outlet switcher with error rollback, `MODE TRAINING` badge, shift pill, user menu/logout, responsive drawer), 10 clean UI components in `POS/src/components/ui/` (`PageHeader`, `StatCard`, `DataTable`, `FilterBar`, `NoticeBanner`, `EmptyState`, `StatusBadge`, `ConfirmDialog`, `CashierDialog`, `IndonesianNumberInput`), `useFormSheetLayout.js`, polished `PlaceholderPage.vue`, `App.vue` layout switching, Indonesian i18n keys, and Vitest tests (`appShell.test.js`, `indonesianNumberInput.test.js`). Verified 23/23 Vitest, 3/3 structure, 43/43 Frappe integration tests, Vite build, and live HTTP checks (`SPA 200`, assets `200`, SW `200` with `Service-Worker-Allowed: /ropi-pos-2` and `Cache-Control: no-cache`).
- **2026-12-21:** Task 7 (`2e33382`, `6c4fb95`): scaffolded Vue 3 SPA, `cashier-v2` styles, 23 routes, `LoginPage.vue`, and fixed Task 7 review findings.
- **2026-12-21:** Task 6 (`5b1ca44`, `438de21`): added auth/context API, `/ropi-pos-2` SPA web routes, `pwd` scrubbing, Desk redirect stripping, and WSGI auth round-trip test.
- **2026-12-21:** Task 5 (`36956f2`, `28203c2`): added multi-outlet permissions for 16 DocTypes, scoped Desk guard (`302` HTTPException), and hardened `POS 2 User Access`.
- **2026-12-21:** Task 4 Fix Round 1 (`a5c5b5f`): added `POS2APKRelease.on_trash()` published delete guard, added `POS 2 Shift` composite index `outlet_cashier_status_index` (and bumped `pos_2_shift.json` `modified` for `bench migrate`), added `validate_same_outlet_batch` in `ropi_pos_2.validation` for `POS 2 Order` items and `POS 2 Shift` payments, and expanded `test_transaction_doctypes` to 10/10.
- **2026-12-21:** Added `POS 2 Shift`, `POS 2 Shift Payment`, `POS 2 Order` (with HPP/profit `permlevel: 1` snapshots and `pos2_order_outlet_req_uniq`), `POS 2 Order Item` (`permlevel: 1` HPP snapshots), `POS 2 Queue Counter` (`pos2_queue_outlet_date_uniq`), `POS 2 APK Release` (published immutability, Admin/System Manager only), `POS2Outlet.on_trash()` non-training delete guard, and 9 integration tests (`8981795`).
- **2026-12-21:** Hardened master DocTypes (Fix Round 1, `b418d5c`): removed Cashier perms on Supplier/Expense Category, added `set_only_once` on `outlet` across all 10 outlet-scoped masters, split `POS 2 Outlet` permlevels (1 for `is_training`/non-secret HQ fields, 2 for HQ API credentials), added DB composite unique constraints on 7 masters (blank SKU normalized to `NULL`), and expanded tests to 13/13.
- **2026-12-21:** Added `ropi_pos_2.validation`, 13 master DocTypes, 4 child tables, DB indexes on `(outlet, barcode)` and `(outlet, phone)`, role sync in `POS 2 User Access`, and 9 Frappe integration tests (`d90258c`).
- **2026-12-21:** Initialized `ropi_pos_2` standalone Frappe app scaffold, install hooks, and structural/AST tests (`9b065eb`).
