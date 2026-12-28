---
status: accepted
date: 2026-12-28
---

# Single-Drawer Shift Lifecycle, Product-Direct Pricing, and Unified Outlet Inventory

We replace per-user concurrent shifts, the mandatory `POS 2 Price List` catalog gate, and the split "Simple Mode vs Full Inventory Mode" dichotomy with three cohesive domain rules:

1. **Single-Drawer Shift (`Laci Tunggal`):** `POS 2 Shift` enforces at most one open shift per `Outlet` (serialized via outlet lock), supports previous-shift `Handover Kas`, optional per-outlet `Slot Shift` schedules, `Admin Outlet` / `can_join_shift` join on an active shift, shift-linked cash `Pengeluaran Shift`, and optional `Hitung Buta` closing reconciliation — while keeping the shift gate inline on the Cashier view so all other pages stay accessible.
2. **Product-Direct Selling Price (`Harga Produk`):** `POS 2 Product.price` is immediately sellable at the Cashier without configuring a `POS 2 Price List`; `POS 2 Price List` becomes an optional `Daftar Harga Override` (with an idempotent migrate backfill copying existing active price-list rates into `price` where `price == 0`).
3. **Unified FreeKasir-Style `Inventory Mandiri`:** Instead of switching all navigation between two opaque modes, every outlet uses one plain-language inventory workflow (`Kelola Stok` toggle per product, `Stok Masuk`, `Stok Keluar`, `Stock Opname`, `Laporan Stok`, and 1-step PO HQ receiving into `Stok Masuk`) backed by `inventory_engine.py`, while bakery BOM production and supplier payables become explicit optional toggles (default OFF).

## Considered Options

- **Option 1 (Chosen):** Single-drawer shift + product-direct pricing + unified lightweight inventory, preserving existing DocType names (`POS 2 Order`, `POS 2 Shift`, `POS 2 Stock Entry`, `POS 2 Stock Ledger`) for safe database migration.
- **Option 2 (Rejected):** Keep per-cashier shifts and Simple/Full inventory mode toggle while layering onboarding tutorials on top, which leaves the underlying setup cliffs, drawer ambiguity, and ungated Simple Mode read endpoints intact.
- **Option 3 (Rejected):** Rename or split DocTypes to mirror `pos_next` (`POS Opening Shift` / `POS Closing Shift`) and `kasirgratisan` (`StockIn` / `StockOut`), which would break existing site data and risk DocType collisions with `pos_next`.

## Consequences

- Existing `POS 2 Order`, `POS 2 Shift`, `POS 2 Stock Entry`, and `POS 2 Stock Ledger` records remain forward-compatible via additive fields (`shift` link on `POS 2 Expense`, `Draft` status on `POS 2 Order`, `handover_from` / `shift_slot` on `POS 2 Shift`, optional schedule/feature toggles on `POS 2 Outlet`).
- Two cashiers on the same outlet can no longer run overlapping drawers simultaneously; managers covering a register join the active shift instead of creating a parallel shift.
- Outlets previously relying on `active_price_list` will keep working seamlessly after migrate backfill while new outlets become sellable in under one minute.
