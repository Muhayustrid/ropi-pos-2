# PROJECT_STATE — ropi_pos_2

## Status
- Phase 1 (Foundation) in progress on branch `feat/phase1-foundation`.
- Task 1 complete: standalone Frappe v16 app scaffold (`ropi_pos_2`) with zero ERPNext/HRMS dependency, SPA route `/ropi-pos-2`, and role/settings install hooks.
- Task 2 complete: isolated Frappe-only Docker lab (`ropi-pos-2-lab`, site `ropi-pos-2.localhost` on port `8006`).
- Task 3 complete: `ropi_pos_2/validation.py` plus 13 master DocTypes and 4 child tables (`POS 2 Settings` through `POS 2 Coupon`) migrated and passing integration + structure tests.
- Task 4 complete: 4 transaction/utility/release DocTypes + 2 child tables (`POS 2 Shift`, `POS 2 Shift Payment`, `POS 2 Order`, `POS 2 Order Item`, `POS 2 Queue Counter`, `POS 2 APK Release`) and `POS2Outlet.on_trash()` guard migrated with exact DB unique indexes (`pos2_order_outlet_req_uniq`, `pos2_queue_outlet_date_uniq`), passing integration (9/9 + 13/13) and structure (3/3) tests.

## Next Steps
- Complete Task 5 (security/desk guard/auth) and remaining Phase 1 tasks.

## Known Issues
- None. Role/outlet scoping hooks (`permission_query_conditions`, `has_permission`) and private media upload guards (including APK 32 MB / private enforcement) land in Task 5 / Phase 2 / Phase 6. Concurrent shift-open protection is enforced at the validation layer today; API-layer locking lands in Phase 2.

## Changelog
- **2026-12-21:** Task 4 Fix Round 1 (`a5c5b5f`): added `POS2APKRelease.on_trash()` published delete guard, added `POS 2 Shift` composite index `outlet_cashier_status_index` (and bumped `pos_2_shift.json` `modified` for `bench migrate`), added `validate_same_outlet_batch` in `ropi_pos_2.validation` for `POS 2 Order` items and `POS 2 Shift` payments, and expanded `test_transaction_doctypes` to 10/10.
- **2026-12-21:** Added `POS 2 Shift`, `POS 2 Shift Payment`, `POS 2 Order` (with HPP/profit `permlevel: 1` snapshots and `pos2_order_outlet_req_uniq`), `POS 2 Order Item` (`permlevel: 1` HPP snapshots), `POS 2 Queue Counter` (`pos2_queue_outlet_date_uniq`), `POS 2 APK Release` (published immutability, Admin/System Manager only), `POS2Outlet.on_trash()` non-training delete guard, and 9 integration tests (`8981795`).
- **2026-12-21:** Hardened master DocTypes (Fix Round 1): removed Cashier perms on Supplier/Expense Category, added `set_only_once` on `outlet` across all 10 outlet-scoped masters, split `POS 2 Outlet` permlevels (1 for `is_training`/non-secret HQ fields, 2 for HQ API credentials), added DB composite unique constraints on 7 masters (blank SKU normalized to `NULL`), and expanded tests to 13/13.
- **2026-12-21:** Added `ropi_pos_2.validation`, 13 master DocTypes, 4 child tables, DB indexes on `(outlet, barcode)` and `(outlet, phone)`, role sync in `POS 2 User Access`, and 9 Frappe integration tests.
- **2026-12-21:** Initialized `ropi_pos_2` standalone Frappe app scaffold, install hooks, and structural/AST tests.
