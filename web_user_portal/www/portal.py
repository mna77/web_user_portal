"""Fallback for /portal. Normally the page is served by web_user_portal.portal.page.PortalPage."""
import frappe

no_cache = 1


def get_context(context):
	from web_user_portal.portal.page import page_parts

	try:
		parts = page_parts()
	except Exception:
		frappe.log_error(title="Web User Portal: page could not open")
		raise
	context.no_cache = 1
	context.no_breadcrumbs = 1
	context.portal_title = parts["title"]
	context.favicon_url = parts["favicon"]
	context.primary = parts["primary"]
	context.accent = parts["accent"]
	context.asset_version = parts["version"]
	context.boot_json = parts["boot_json"]
	return context
