import frappe
from frappe.utils import cint

MANAGER_ROLE = "Web Portal Manager"


def before_install():
	_create_role()


def after_install():
	_create_role()
	_settings_defaults()
	from web_user_portal.portal import defaults

	defaults.create_all()
	_clear()


def after_migrate():
	_create_role()
	_settings_defaults()
	from web_user_portal.portal import defaults

	defaults.create_roles()
	_clear()


def _create_role():
	if not frappe.db.exists("Role", MANAGER_ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": MANAGER_ROLE, "desk_access": 1}).insert(ignore_permissions=True)


def _settings_defaults():
	"""Single DocTypes do not get their defaults until saved once: fill only never-saved values."""
	if not frappe.db.exists("DocType", "Web Portal Settings"):
		return
	saved = {r[0] for r in frappe.db.sql("select field from `tabSingles` where doctype=%s", ("Web Portal Settings",))}
	settings = frappe.get_single("Web Portal Settings")
	changed = False
	for df in settings.meta.fields:
		if df.default is None or df.fieldname in saved:
			continue
		if df.fieldtype in ("Table", "Section Break", "Column Break", "Tab Break", "HTML", "Button"):
			continue
		settings.set(df.fieldname, cint(df.default) if df.fieldtype in ("Check", "Int") else df.default)
		changed = True
	if changed:
		settings.flags.ignore_permissions = True
		settings.flags.ignore_mandatory = True
		settings.save()


def _clear():
	from web_user_portal.portal.access import clear_config_cache

	clear_config_cache()


def website_user_home_page(user):
	"""After login, customers and suppliers with portal access go straight to the portal."""
	if frappe.db.exists("Web Portal User", {"user": user, "enabled": 1}):
		return "portal"
	return None
