app_name = "ropi_pos_2"
app_title = "ROPI POS 2"
app_publisher = "Roti Ropi"
app_description = "Standalone POS and Outlet Operations SPA for Frappe v16"
app_email = "dev@rotiropi.local"
app_license = "agpl-3.0"

required_apps = []

after_install = "ropi_pos_2.install.after_install"
after_migrate = "ropi_pos_2.install.after_migrate"

website_route_rules = [
	{"from_route": "/ropi-pos-2/<path:app_path>", "to_route": "ropi-pos-2"},
]

permission_query_conditions = {}
has_permission = {}
before_request = []
