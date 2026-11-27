"""My Account: business profile, own contact details, team, addresses, password; notifications."""
import frappe
from frappe import _
from frappe.utils import cint, cstr, format_datetime, formatdate

from web_user_portal.portal import access, audit
from web_user_portal.portal.access import CUSTOMER


def _addresses(mode, party):
	names = frappe.get_all(
		"Dynamic Link",
		filters={"link_doctype": mode, "link_name": party, "parenttype": "Address"},
		pluck="parent",
	)
	if not names:
		return []
	out = []
	for a in frappe.get_all(
		"Address",
		filters={"name": ["in", names], "disabled": 0},
		fields=["address_title", "address_type", "address_line1", "address_line2", "city", "state", "pincode", "country", "phone", "email_id"],
	):
		lines = [a.address_line1, a.address_line2, ", ".join(x for x in (a.city, a.state, a.pincode) if x), a.country]
		out.append({"title": a.address_title or "", "type": _(a.address_type) if a.address_type else "", "text": "\n".join(x for x in lines if x), "phone": a.phone or "", "email": a.email_id or ""})
	return out


def get_profile(as_party=None):
	account, mode, party = access.require_mode(as_party)
	settings = access.get_settings()
	if mode == CUSTOMER:
		fields = ["name", "customer_name", "customer_group", "territory", "tax_id", "email_id", "mobile_no", "disabled"]
		row = frappe.db.get_value("Customer", party, fields, as_dict=True) or {}
		name = row.get("customer_name")
		group = row.get("customer_group")
	else:
		fields = ["name", "supplier_name", "supplier_group", "tax_id", "email_id", "mobile_no", "disabled"]
		row = frappe.db.get_value("Supplier", party, fields, as_dict=True) or {}
		name = row.get("supplier_name")
		group = row.get("supplier_group")
	contact = {}
	if account.contact and frappe.db.exists("Contact", account.contact):
		c = frappe.db.get_value("Contact", account.contact, ["first_name", "last_name", "mobile_no", "phone", "email_id", "designation"], as_dict=True)
		contact = {k: cstr(v) for k, v in (c or {}).items()}
	team = []
	field = "customer" if mode == CUSTOMER else "supplier"
	for u in frappe.get_all("Web Portal User", filters={field: party, "enabled": 1}, fields=["user", "full_name", "portal_role"]):
		team.append({"name": u.full_name or u.user, "email": u.user, "role": u.portal_role or _("Account Owner"), "you": 1 if u.user == account.user else 0})
	return {
		"mode": mode,
		"account": {
			"name": name or party,
			"code": party,
			"group": group or "",
			"tax_id": row.get("tax_id") or "",
			"email": row.get("email_id") or "",
			"mobile": row.get("mobile_no") or "",
			"status": _("Active"),
		},
		"me": {
			"full_name": account.full_name,
			"email": account.email,
			"role": account.portal_role or _("Account Owner"),
			"contact": contact,
			"can_edit_contact": 1 if contact else 0,
		},
		"team": team,
		"addresses": _addresses(mode, party),
		"support": {"email": settings.support_email or "", "phone": settings.support_phone or ""},
	}


def update_contact(first_name=None, last_name=None, mobile_no=None, phone=None):
	"""Only the user's own Contact, only these fields. Account (party) data is changed by staff."""
	account = access.require_account()
	if not account.contact or not frappe.db.exists("Contact", account.contact):
		access.deny(_("Your contact details are managed by our team."))
	contact = frappe.get_doc("Contact", account.contact)
	if cstr(contact.user) and contact.user != account.user:
		access.deny()
	if first_name is not None and cstr(first_name).strip():
		contact.first_name = cstr(first_name).strip()[:140]
	if last_name is not None:
		contact.last_name = cstr(last_name).strip()[:140]
	if mobile_no is not None:
		contact.mobile_no = cstr(mobile_no).strip()[:30]
	if phone is not None:
		contact.phone = cstr(phone).strip()[:30]
	contact.flags.ignore_permissions = True
	contact.save(ignore_permissions=True)
	audit.log("Profile Updated", "Contact", contact.name)
	return {"ok": 1}


def change_password(old_password, new_password):
	account = access.require_account()
	from frappe.core.doctype.user.user import test_password_strength
	from frappe.utils.password import check_password, update_password

	try:
		check_password(account.user, old_password)
	except frappe.AuthenticationError:
		frappe.clear_last_message()
		frappe.throw(_("Your current password is not correct."), title=_("Password"))
	new_password = cstr(new_password)
	if len(new_password) < 8:
		frappe.throw(_("Use at least 8 characters."), title=_("Password"))
	try:
		result = test_password_strength(new_password, user_data=(account.user, account.full_name))
		feedback = (result or {}).get("feedback") or {}
		if feedback and not feedback.get("password_policy_validation_passed", True):
			frappe.throw(_("Please choose a stronger password."), title=_("Password"))
	except TypeError:
		pass
	update_password(account.user, new_password)
	audit.log("Password Changed")
	return {"ok": 1}


# ------------------------------------------------------------------ notifications
def notifications(limit=50):
	account = access.require_account()
	rows = frappe.get_all(
		"Web Portal Notification",
		filters={"for_user": account.user},
		fields=["name", "subject", "message", "notification_type", "link", "read", "creation"],
		order_by="creation desc",
		limit_page_length=min(cint(limit) or 50, 200),
	)
	return {
		"unread": frappe.db.count("Web Portal Notification", {"for_user": account.user, "read": 0}),
		"rows": [
			{
				"id": r.name,
				"subject": r.subject,
				"message": cstr(r.message),
				"type": r.notification_type,
				"link": r.link if cstr(r.link).startswith("/portal") else "/portal",
				"read": cint(r.read),
				"when": format_datetime(r.creation, "dd MMM, HH:mm"),
			}
			for r in rows
		],
	}


def mark_notifications(names=None, all=0):
	account = access.require_account()
	if cint(all):
		names = frappe.get_all("Web Portal Notification", filters={"for_user": account.user, "read": 0}, pluck="name")
	else:
		names = frappe.parse_json(names) if isinstance(names, str) else (names or [])
	for n in names[:500]:
		if frappe.db.get_value("Web Portal Notification", n, "for_user") == account.user:
			frappe.db.set_value("Web Portal Notification", n, "read", 1, update_modified=False)
	return {"ok": 1}


def unread_notifications(account):
	return frappe.db.count("Web Portal Notification", {"for_user": account.user, "read": 0})
