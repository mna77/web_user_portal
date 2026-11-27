"""What the portal page needs at start: branding, the account, its menu and features."""
import re

import frappe
from frappe import _
from frappe.utils import cint, cstr

from web_user_portal.portal import access
from web_user_portal.portal.access import CUSTOMER

HEX = re.compile(r"^#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?$")


def _color(value, default):
	value = cstr(value).strip()
	return value if HEX.match(value) else default


def _public_file(url):
	url = cstr(url).strip()
	return url if url and not url.startswith("/private/") else ""


def branding():
	s = access.get_settings()
	company = s.company or frappe.defaults.get_global_default("company") or ""
	return {
		"portal_name": s.portal_name or company or _("Customer Portal"),
		"company": company,
		"logo": _public_file(s.logo),
		"favicon": _public_file(s.favicon) or _public_file(s.logo),
		"primary": _color(s.primary_color, "#2563eb"),
		"accent": _color(s.secondary_color, "#0ea5e9"),
		"welcome_title": s.welcome_title or _("Welcome back"),
		"welcome_message": s.welcome_message or "",
		"support_email": s.support_email or "",
		"support_phone": s.support_phone or "",
		"support_address": s.support_address or "",
		"allow_password_reset": cint(s.allow_password_reset),
	}


ICONS = {"cart", "file", "truck", "receipt", "wallet", "box", "clipboard", "book"}


def nav_for(account, mode):
	settings = access.get_settings()
	items = [{"key": "dashboard", "label": _("Dashboard"), "icon": "home", "path": ""}]
	if mode == CUSTOMER and cint(settings.allow_orders) and cint(account.caps.can_place_orders) and frappe.db.exists("DocType", "Sales Order"):
		items.append({"key": "catalog", "label": _("Products"), "icon": "grid", "path": "catalog"})
	from web_user_portal.portal.documents import menu_label

	for cfg in access.visible_configs(account, mode):
		if not cint(cfg.get("allow_list")):
			continue
		items.append(
			{
				"key": "list:" + cfg["slug"],
				"label": menu_label(cfg, mode),
				"icon": cfg.get("icon") if cfg.get("icon") in ICONS else "file",
				"path": "list/" + cfg["slug"],
				"doctype": cfg["document_type"],
				"slug": cfg["slug"],
			}
		)
	ledger_on = cint(settings.show_ledger_customer if mode == CUSTOMER else settings.show_ledger_supplier)
	if ledger_on and cint(account.caps.can_view_finance):
		items.append({"key": "ledger", "label": _("Account Statement"), "icon": "book", "path": "ledger"})
	if cint(settings.allow_messages):
		items.append({"key": "messages", "label": _("Messages"), "icon": "chat", "path": "messages"})
	items.append({"key": "notifications", "label": _("Notifications"), "icon": "bell", "path": "notifications"})
	items.append({"key": "profile", "label": _("My Account"), "icon": "user", "path": "profile"})
	return items


def build_boot():
	data = {"branding": branding(), "csrf_token": "", "version": _version()}
	user = frappe.session.user
	if not user or user == "Guest":
		data["guest"] = 1
		return data
	try:
		data["csrf_token"] = frappe.sessions.get_csrf_token()
	except Exception:
		data["csrf_token"] = ""
	user_row = frappe.db.get_value("User", user, ["full_name", "user_type", "user_image", "email"], as_dict=True) or {}
	data["user"] = {"name": user, "full_name": user_row.get("full_name") or user, "email": user_row.get("email") or user}
	if user_row.get("user_type") == "System User":
		data["system_user"] = 1
		return data
	account = access.get_account()
	if not account:
		data["unlinked"] = 1
		return data
	settings = access.get_settings()
	modes = []
	for mode in account.modes:
		party = account.customer if mode == CUSTOMER else account.supplier
		name_field = "customer_name" if mode == CUSTOMER else "supplier_name"
		modes.append(
			{
				"mode": mode,
				"label": _("Customer") if mode == CUSTOMER else _("Supplier"),
				"party_name": frappe.db.get_value(mode, party, name_field) or party,
				"nav": nav_for(account, mode),
			}
		)
	data["account"] = {
		"modes": modes,
		"role": account.portal_role or _("Account Owner"),
		"caps": dict(account.caps),
		"features": {
			"orders": cint(settings.allow_orders) and cint(account.caps.can_place_orders),
			"messages": cint(settings.allow_messages),
			"uploads": cint(settings.allow_file_upload) and cint(account.caps.can_message),
			"max_file_mb": cint(settings.max_file_size_mb) or 5,
			"file_types": cstr(settings.allowed_file_types),
			"show_prices": cint(settings.show_prices),
			"show_stock": cint(settings.show_stock),
		},
	}
	return data


def _version():
	try:
		from web_user_portal import __version__

		return __version__
	except Exception:
		return "0"
