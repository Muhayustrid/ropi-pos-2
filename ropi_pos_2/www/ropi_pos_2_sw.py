import os

import frappe

base_template_path = "www/ropi-pos-2-sw.js"

# Never cache rendered SW output so new builds propagate immediately.
no_cache = True

cache_headers = {"Cache-Control": "no-cache, no-store, must-revalidate"}


def get_context(context):
	context.base_template = None

	sw_path = os.path.join(frappe.get_app_path("ropi_pos_2"), "public", "pos", "sw.js")
	try:
		with open(sw_path, encoding="utf-8") as sw_file:
			context.service_worker_source = sw_file.read()
	except OSError:
		# PageDoesNotExistError maps to HTTP 404 in frappe.website.serve.handle_exception.
		frappe.throw(
			frappe._("Service worker bundle not built yet"),
			frappe.PageDoesNotExistError,
		)

	frappe.local.response_headers.update(cache_headers)
	# Scoped to /ropi-pos-2 so it never collides with pos_next's root service worker.
	frappe.local.response_headers["Service-Worker-Allowed"] = "/ropi-pos-2"
