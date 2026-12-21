# PROJECT_STATE — ropi_pos_2

## Status
- **Phase 2 (Self-Service Master Data, Dynamic Payment Methods, Duplicate Catalog & Training Mode) complete on branch `feat/phase2-master-training`; pending Final Whole-Branch Review and merge to `main`.**
- Phase 1 complete and merged to `main` (`bea8bbc`).
- Phase 2 Task 1 (`b081756`, `5e16bdc`): `ropi_pos_2/api/common.py`, `File.before_insert` private media hook, controller hardenings (`pos_2_promo.py`, `pos_2_package.py`, `pos_2_payment_method.py`).
- Phase 2 Task 2 (`f7f4c99`, `dedb045`): `ropi_pos_2/api/catalog.py` Part 1 (13 endpoints: Units, Categories, Products w/ Cashier `hpp` masking & `current_stock` guard, Packages w/ 3 batch queries, `upload_media`).
- Phase 2 Task 3 (`a56d473`, `5db4d0f`): `ropi_pos_2/api/catalog.py` Part 2 (14 endpoints: Payment Methods, Promos, Coupons, Customers), `purchasing.py` (3), `finance.py` (3) — 20 endpoints total.
- Phase 2 Task 4 (`cfe5da8`, `4142ca7`): `ropi_pos_2/api/admin.py` (15 endpoints: Outlets + HQ masking, `duplicate_outlet_catalog` w/ savepoint rollback & private clone, training seed/reset HTTP 403 guard, Users w/ System Manager anti-escalation + password scrub + coexistence deactivation, Site Settings).
- Phase 2 Task 5 (`0c295e4`, `5891419`): `uploadFile`, `icons.js`, `ImageUploadField.vue`, `CatalogTaxonomyPage`, `CatalogProductsPage`, `CatalogPackagesPage`.
- Phase 2 Task 6 (`4630045`): `masterHelpers.js`, `CatalogPaymentsPage`, `PromotionsPage`, `CustomersPage` (role-gated Cashier vs Manager), `PurchasingSuppliersPage`, `FinanceExpensesPage`.
- Phase 2 Task 7 (`ffa6a7a`, `948a200`): `OutletsPage`, `UsersPage` (with `is_system_manager` batch field in `admin.py`), `SettingsPage`, `adminPages.test.js`.
- Phase 2 Task 8 verification: 60/60 Vitest (9 files), clean Vite build (48 precache entries), 3/3 structure tests, 78/78 Frappe integration tests, empty `private/files` & `public/files`, live HTTP checks (`outlets 200 no-store`, `SW 200 /ropi-pos-2 no-cache`, 3 assets `200`).

## Next Steps
- Complete Phase 2 Final Whole-Branch Review (plus fix wave if needed) and fast-forward merge `feat/phase2-master-training` to `main`.
- Start Phase 3: Cashier SPA (grid/list catalog, package builder, desktop cart + mobile bottom-sheet), Shift open/close/force-close, server-priced idempotent checkout, and Web/BT thermal receipt printing.

## Known Issues
- Task 6 follow-up queued for Phase 2 final review fix wave: disable `data-include-inactive` checkbox in `CatalogPaymentsPage.vue` while `reordering` is true.
- Four UI SFCs (`AppShell.vue`, `CashierDialog.vue`, `DataTable.vue`, `NoticeBanner.vue`) and `OutletsPage.vue` (1903 lines) exceed 300 lines due to multi-dialog forms and scoped responsive CSS.
- Frappe test run logs one upstream `V17FrappeDeprecationWarning` (`limit_page_length` in `frappe/model/qb_query.py:163`).

## Changelog
- **2026-12-21:** Phase 2 (`b081756`..`948a200`): completed Tasks 1–8 covering shared media/validation helpers (`api/common.py`, private media hook), 48 whitelisted endpoints across `catalog.py`, `purchasing.py`, `finance.py`, and `admin.py`, 11 functional Vue SPA master/admin pages (`CatalogTaxonomy`, `CatalogProducts`, `CatalogPackages`, `CatalogPayments`, `Promotions`, `Customers`, `PurchasingSuppliers`, `FinanceExpenses`, `Outlets`, `Users`, `Settings`), and full E2E verification (60/60 Vitest, 78/78 Frappe integration tests, 3/3 structure tests, Vite build clean, live HTTP `200` checks).
- **2026-12-21:** Task 8: added `AppShell.vue` (5 role-filtered nav groups derived from `appRoutes`, outlet switcher with error rollback, `MODE TRAINING` badge, shift pill, user menu/logout, responsive drawer), 10 clean UI components in `POS/src/components/ui/` (`PageHeader`, `StatCard`, `DataTable`, `FilterBar`, `NoticeBanner`, `EmptyState`, `StatusBadge`, `ConfirmDialog`, `CashierDialog`, `IndonesianNumberInput`), `useFormSheetLayout.js`, polished `PlaceholderPage.vue`, `App.vue` layout switching, Indonesian i18n keys, and Vitest tests (`appShell.test.js`, `indonesianNumberInput.test.js`). Verified 23/23 Vitest, 3/3 structure, 43/43 Frappe integration tests, Vite build, and live HTTP checks (`SPA 200`, assets `200`, SW `200` with `Service-Worker-Allowed: /ropi-pos-2` and `Cache-Control: no-cache`).
- **2026-12-21:** Task 7 (`2e33382`, `6c4fb95`): scaffolded Vue 3 SPA, `cashier-v2` styles, 23 routes, `LoginPage.vue`, and fixed Task 7 review findings.
- **2026-12-21:** Task 6 (`5b1ca44`, `438de21`): added auth/context API, `/ropi-pos-2` SPA web routes, `pwd` scrubbing, Desk redirect stripping, and WSGI auth round-trip test.
- **2026-12-21:** Task 5 (`36956f2`, `28203c2`): added multi-outlet permissions for 16 DocTypes, scoped Desk guard (`302` HTTPException), and hardened `POS 2 User Access`.
- **2026-12-21:** Task 4 Fix Round 1 (`a5c5b5f`): added `POS2APKRelease.on_trash()` published delete guard, added `POS 2 Shift` composite index `outlet_cashier_status_index` (and bumped `pos_2_shift.json` `modified` for `bench migrate`), added `validate_same_outlet_batch` in `ropi_pos_2.validation` for `POS 2 Order` items and `POS 2 Shift` payments, and expanded `test_transaction_doctypes` to 10/10.
- **2026-12-21:** Added `POS 2 Shift`, `POS 2 Shift Payment`, `POS 2 Order` (with HPP/profit `permlevel: 1` snapshots and `pos2_order_outlet_req_uniq`), `POS 2 Order Item` (`permlevel: 1` HPP snapshots), `POS 2 Queue Counter` (`pos2_queue_outlet_date_uniq`), `POS 2 APK Release` (published immutability, Admin/System Manager only), `POS2Outlet.on_trash()` non-training delete guard, and 9 integration tests (`8981795`).
- **2026-12-21:** Hardened master DocTypes (Fix Round 1, `b418d5c`): removed Cashier perms on Supplier/Expense Category, added `set_only_once` on `outlet` across all 10 outlet-scoped masters, split `POS 2 Outlet` permlevels (1 for `is_training`/non-secret HQ fields, 2 for HQ API credentials), added DB composite unique constraints on 7 masters (blank SKU normalized to `NULL`), and expanded tests to 13/13.
- **2026-12-21:** Added `ropi_pos_2.validation`, 13 master DocTypes, 4 child tables, DB indexes on `(outlet, barcode)` and `(outlet, phone)`, role sync in `POS 2 User Access`, and 9 Frappe integration tests (`d90258c`).
- **2026-12-21:** Initialized `ropi_pos_2` standalone Frappe app scaffold, install hooks, and structural/AST tests (`9b065eb`).
