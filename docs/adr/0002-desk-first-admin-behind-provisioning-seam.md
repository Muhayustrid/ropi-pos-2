---
status: accepted
date: 2026-12-28
---

# Native Frappe Desk as Primary Admin Surface with Flexible Role Profiles Behind One Provisioning Seam

All administrative invariants, outlet readiness defaults, and user-access lifecycle rules live inside a single deep **Outlet & Access Provisioning** module invoked identically by Frappe DocType controllers/Desk actions and thin SPA adapters. Native Frappe Desk is the primary full administrative surface (handling `Outlet`, `Outlet FRC`, `Jembatan HQ`, `Supplier`, `Outlet Training`, `Profil Role`, APK releases, and user provisioning), while the cashier SPA exposes only a streamlined operational outlet settings surface so novice users are not overwhelmed by ERP configuration.

Authorization uses **3 built-in roles** — **`Admin`** (global), **`Admin Outlet`** (outlet-scoped, replacing the former overlapping `POS 2 Manager` + scoped `Admin` split), and **`Cashier`** — backed by a configurable **`POS 2 Role Profile`** DocType in Frappe Desk. Administrators can adjust granular capabilities, define or rename custom non-`Cashier` roles, and reassign any user's role at any time. Users assigned a `Profil Role` with `allow_desk_access = 1` (default ON for `Admin` and `Admin Outlet`, configurable for custom roles) are automatically provisioned as `System User` accounts (`desk_access = 1`) with `block_modules` restricting Desk visibility exclusively to module `Ropi POS 2` and scoped to their assigned outlets; `Cashier` and roles with `allow_desk_access = 0` stay `Website User` accounts blocked from `/desk` and `/app` by `desk_guard.py`. Existing `POS 2 Manager` records auto-migrate to `Admin Outlet`.

## Considered Options

- **Option 1 (Chosen):** Native Frappe Desk as full admin center + 3 built-in roles (`Admin`, `Admin Outlet`, `Cashier`) backed by editable `POS 2 Role Profile` capabilities + streamlined SPA outlet settings, all behind one provisioning and access-policy seam.
- **Option 2 (Rejected):** Hardcode 4 static tiers (`Admin Global`, `Admin Outlet`, `Manajer`, `Kasir`) across Python/Vue, which created overlapping `Admin Outlet` vs `Manajer` responsibilities and prevented adding or tuning custom outlet roles without code changes.
- **Option 3 (Rejected):** Remove all admin screens from the SPA entirely, which forces outlet owners/admins on tablets or Android APK to leave the POS app for routine store profile, receipt, or cashier updates.

## Consequences

- Saving or modifying `POS 2 Outlet`, `POS 2 User Access`, `POS 2 Role Profile`, `POS 2 Settings`, or `POS 2 Product` from Frappe Desk enforces the exact same guards, auto-seeded defaults, session revocations, and role/user-type sync as the SPA.
- Switching a user's `Profil Role` anytime automatically re-syncs their base Frappe Role, `User.user_type`, `block_modules`, and active sessions without recreating the user account.
- Custom non-`Cashier` roles work immediately without manual Frappe Role Permission Manager setup because DocType permissions rely on 3 base Frappe Roles while `access_policy.py` enforces exact `POS 2 Role Profile` capabilities uniformly across Desk, REST, endpoints, and SPA.
