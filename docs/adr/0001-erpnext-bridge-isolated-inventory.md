---
status: accepted
date: 2026-12-28
---

# Keep Outlet Inventory and Sales 100% Isolated Behind the HQ Bridge Seam

ROPI POS 2 integrates with ERPNext solely across an explicit **HQ Bridge** seam for three concerns: Franchise outlet identity (`Outlet FRC`), HQ purchasing catalog lookup, and `Order Pembelian HQ` (`POS 2 Purchase Order` → ERPNext `Sales Order`, plus `Delivery Note` / `Sales Invoice` status pull). All outlet sales (`Faktur POS`), `Inventory Mandiri`, weighted-average `HPP Rata-Rata`, shift cash reconciliation, and outlet expenses remain strictly inside `ropi_pos_2` with zero writes to ERPNext Stock Ledger or General Ledger and zero Python imports of `erpnext` or `hrms`.

## Considered Options

- **Option 1 (Chosen):** Keep `required_apps = []` and isolate all outlet sales, stock, and HPP inside `ropi_pos_2`, limiting ERPNext coupling to the optional HQ Bridge seam.
- **Option 2 (Rejected):** Post outlet sales and stock movements directly to ERPNext `POS Invoice` and `Stock Ledger Entry` (like `pos_next`), which couples franchise outlets to HQ's Chart of Accounts, warehouse tree, and ERPNext accounting periods.

## Consequences

- `ropi_pos_2` continues to run and test cleanly on Frappe-only sites and safely coexists on the same site as ERPNext and `pos_next`.
- Receiving an `Order Pembelian HQ` updates only the outlet's `Inventory Mandiri` and `HPP Rata-Rata`; HQ's own inventory moves exclusively via ERPNext's `Delivery Note`.
- Any future request to mirror outlet sales or stock into ERPNext accounting must explicitly supersede this ADR rather than sneaking writes into `hq_bridge.py` or `inventory_engine.py`.
