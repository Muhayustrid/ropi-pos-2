# PROJECT_STATE — ropi_pos_2

## Status
- Phase 1 (Foundation) in progress on branch `feat/phase1-foundation`.
- Task 1 complete: standalone Frappe v16 app scaffold (`ropi_pos_2`) with zero ERPNext/HRMS dependency, SPA route `/ropi-pos-2`, and role/settings install hooks.
- Task 2 complete: isolated Frappe-only Docker lab (`ropi-pos-2-lab`, site `ropi-pos-2.localhost` on port `8006`).
- Task 3 complete: `ropi_pos_2/validation.py` plus 13 master DocTypes and 4 child tables (`POS 2 Settings` through `POS 2 Coupon`) migrated and passing integration + structure tests.

## Next Steps
- Complete Task 4 (transaction/shift/utility DocTypes and `POS 2 Outlet.on_trash()` guard), Task 5 (security/desk guard/auth), and remaining Phase 1 tasks.

## Known Issues
- None. Role/outlet scoping hooks (`permission_query_conditions`, `has_permission`) and private media upload guards land in Task 5 / Phase 2.

## Changelog
- **2026-12-21:** Hardened master DocTypes (Fix Round 1): removed Cashier perms on Supplier/Expense Category, added `set_only_once` on `outlet` across all 10 outlet-scoped masters, split `POS 2 Outlet` permlevels (1 for `is_training`/non-secret HQ fields, 2 for HQ API credentials), added DB composite unique constraints on 7 masters (blank SKU normalized to `NULL`), and expanded tests to 13/13.
- **2026-12-21:** Added `ropi_pos_2.validation`, 13 master DocTypes, 4 child tables, DB indexes on `(outlet, barcode)` and `(outlet, phone)`, role sync in `POS 2 User Access`, and 9 Frappe integration tests.
- **2026-12-21:** Initialized `ropi_pos_2` standalone Frappe app scaffold, install hooks, and structural/AST tests.
