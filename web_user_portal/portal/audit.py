"""Activity log of portal users (read-only for staff)."""
import frappe
from frappe.utils import cstr


def log(action, reference_doctype=None, reference_name=None, details=None, user=None):
	"""Never raises: a logging problem must not break the portal."""
	try:
		from web_user_portal.portal.access import get_account

		user = user or frappe.session.user
		account = get_account(user)
		party_type = party = ""
		if account:
			party_type = "/".join(account.modes)
			party = " / ".join(p for p in (account.customer, account.supplier) if p)
		ip = ""
		try:
			ip = cstr(getattr(frappe.local, "request_ip", "") or "")
		except Exception:
			pass
		frappe.get_doc(
			{
				"doctype": "Web Portal Activity",
				"user": user,
				"party_type": party_type,
				"party": party,
				"action": cstr(action)[:140],
				"reference_doctype": reference_doctype if reference_doctype and frappe.db.exists("DocType", reference_doctype) else None,
				"reference_name": cstr(reference_name)[:140] if reference_name else None,
				"details": cstr(details)[:1000] if details else None,
				"ip_address": ip[:60],
			}
		).insert(ignore_permissions=True)
	except Exception:
		frappe.log_error(title="Web User Portal: activity log")


def on_session_creation(login_manager=None):
	"""Login hook: record portal logins."""
	try:
		user = frappe.session.user
		if user and user != "Guest" and frappe.db.exists("Web Portal User", {"user": user}):
			log("Login", user=user)
	except Exception:
		pass
