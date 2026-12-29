app_name = "ropi_pos_2"
app_title = "ROPI POS 2"
app_publisher = "Roti Ropi"
app_description = "Standalone POS and Outlet Operations SPA for Frappe v16"
app_email = "dev@rotiropi.local"
app_license = "agpl-3.0"

required_apps = []

add_to_apps_screen = [
	{
		"name": "ropi_pos_2",
		"logo": "/assets/ropi_pos_2/images/ropi-pos-2.svg",
		"title": "ROPI POS 2",
		"route": "/desk/ropi-pos-2",
		"has_permission": "ropi_pos_2.security.has_app_permission",
	}
]

after_install = "ropi_pos_2.install.after_install"
after_migrate = "ropi_pos_2.install.after_migrate"

website_route_rules = [
	{"from_route": "/ropi-pos-2/<path:app_path>", "to_route": "ropi-pos-2"},
]

_POS2_SCOPED_DOCTYPES = (
	"POS 2 Outlet",
	"POS 2 Role Profile",
	"POS 2 User Access",
	"POS 2 APK Release",
	"POS 2 Unit",
	"POS 2 Category",
	"POS 2 Product",
	"POS 2 Package",
	"POS 2 Price List",
	"POS 2 Global Price List",
	"POS 2 Payment Method",
	"POS 2 Customer",
	"POS 2 Supplier",
	"POS 2 Expense Category",
	"POS 2 Promo",
	"POS 2 Coupon",
	"POS 2 Shift",
	"POS 2 Order",
	"POS 2 Queue Counter",
	"POS 2 Stock Ledger",
	"POS 2 HPP History",
	"POS 2 Stock Entry",
	"POS 2 Purchase Order",
	"POS 2 Purchase Receipt",
	"POS 2 Purchase Payment",
	"POS 2 Expense",
)

permission_query_conditions = {
	doctype: "ropi_pos_2.security.get_permission_query_conditions"
	for doctype in _POS2_SCOPED_DOCTYPES
}
has_permission = {
	**{
		doctype: "ropi_pos_2.security.has_permission"
		for doctype in _POS2_SCOPED_DOCTYPES
	},
	# Single DocType: register has_permission only (no permission_query_conditions).
	"POS 2 Settings": "ropi_pos_2.security.has_permission",
}
before_request = ["ropi_pos_2.desk_guard.block_desk_for_pos2_users"]
doc_events = {
	"File": {
		"before_insert": "ropi_pos_2.api.common.enforce_pos2_private_file",
	},
	"Customer": {
		"after_insert": "ropi_pos_2.frc_sync.sync_linked_outlet_from_customer",
		"on_update": "ropi_pos_2.frc_sync.sync_linked_outlet_from_customer",
		"on_trash": "ropi_pos_2.frc_sync.sync_linked_outlet_from_customer",
	},
	"Sales Order": {
		"on_submit": "ropi_pos_2.hq_sync_jobs.on_erpnext_hq_doc_change",
		"on_cancel": "ropi_pos_2.hq_sync_jobs.on_erpnext_hq_doc_change",
		"on_update_after_submit": "ropi_pos_2.hq_sync_jobs.on_erpnext_hq_doc_change",
	},
	"Delivery Note": {
		"on_submit": "ropi_pos_2.hq_sync_jobs.on_erpnext_hq_doc_change",
		"on_cancel": "ropi_pos_2.hq_sync_jobs.on_erpnext_hq_doc_change",
	},
	"Sales Invoice": {
		"on_submit": "ropi_pos_2.hq_sync_jobs.on_erpnext_hq_doc_change",
		"on_cancel": "ropi_pos_2.hq_sync_jobs.on_erpnext_hq_doc_change",
	},
}
scheduler_events = {
	"cron": {
		"*/5 * * * *": [
			"ropi_pos_2.hq_sync_jobs.sync_open_hq_purchase_orders",
		],
	},
}

jenv = {
	"methods": [
		"ropi_pos_2.print_recap.pos2_format_rupiah",
		"ropi_pos_2.print_recap.pos2_get_shift_eod_recap",
		"ropi_pos_2.print_recap.pos2_get_order_receipt_context",
	],
}
