import frappe

no_cache = True


def get_context(context):
	context.base_template = None
	context.boot = {
		"site_name": frappe.local.site,
		"csrf_token": frappe.sessions.get_csrf_token(),
		"user": frappe.session.user,
	}
	return context
