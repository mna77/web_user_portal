"""Notifications to portal users (in-portal bell + email) and to staff (desk bell)."""
import frappe
from frappe import _
from frappe.utils import cint, cstr, get_url, strip_html

from web_user_portal.portal import access
from web_user_portal.portal.access import CUSTOMER, SUPPLIER

MAX_RECIPIENTS = 50


# ------------------------------------------------------------------ who
def portal_users(mode, party, area=None, cap=None, only_user=None):
	"""Active portal users of a business account who may see this area."""
	field = "customer" if mode == CUSTOMER else "supplier"
	rows = frappe.get_all("Web Portal User", filters={field: party, "enabled": 1}, fields=["user", "portal_role"])
	out = []
	for r in rows:
		if only_user and r.user != only_user:
			continue
		if not cint(frappe.db.get_value("User", r.user, "enabled")):
			continue
		caps = access._role_caps(r.portal_role)
		if area and not cint(caps.get(access.AREA_CAP.get(area, "can_view_other"))):
			continue
		if cap and not cint(caps.get(cap)):
			continue
		out.append(r.user)
	return out[:MAX_RECIPIENTS]


def staff_users(role=None, extra=None):
	users = set(u for u in (extra or []) if u)
	if role:
		users.update(
			frappe.get_all(
				"Has Role",
				filters={"role": role, "parenttype": "User"},
				pluck="parent",
			)
		)
	out = []
	for u in users:
		if u in ("Guest", "Administrator"):
			continue
		row = frappe.db.get_value("User", u, ["enabled", "user_type"], as_dict=True)
		if row and cint(row.enabled) and row.user_type == "System User":
			out.append(u)
	return out[:MAX_RECIPIENTS]


def doc_staff(doc):
	"""Owner and assigned users of a document."""
	users = [doc.get("owner")]
	try:
		users += frappe.parse_json(doc.get("_assign") or "[]") or []
	except Exception:
		pass
	return users


# ------------------------------------------------------------------ portal side
def portal_link(doctype=None, name=None, path=None):
	if path:
		return "/portal/" + path.lstrip("/")
	if doctype and name:
		from urllib.parse import quote

		return f"/portal/doc/{access.slug(doctype)}/{quote(cstr(name), safe='')}"
	return "/portal"


def to_portal(users, subject, message="", ntype="Document", reference_doctype=None, reference_name=None, link=None, email=True):
	settings = access.get_settings()
	sent = 0
	for user in users:
		frappe.get_doc(
			{
				"doctype": "Web Portal Notification",
				"for_user": user,
				"notification_type": ntype,
				"subject": cstr(subject)[:140],
				"message": cstr(message)[:2000],
				"reference_doctype": reference_doctype,
				"reference_name": reference_name,
				"link": link or portal_link(reference_doctype, reference_name),
			}
		).insert(ignore_permissions=True)
		sent += 1
	if email and cint(settings.email_notifications) and users:
		_email(users, subject, message, link or portal_link(reference_doctype, reference_name))
	return sent


def _email(users, subject, message, link):
	settings = access.get_settings()
	name = settings.portal_name or _("Customer Portal")
	color = settings.primary_color or "#2563eb"
	url = get_url(link)
	body = f"""
<div style="font-family:Arial,Helvetica,sans-serif;max-width:560px;margin:0 auto;color:#1f2937">
  <div style="padding:18px 22px;border-bottom:3px solid {color};font-size:18px;font-weight:700">{frappe.utils.escape_html(name)}</div>
  <div style="padding:22px">
    <p style="font-size:16px;font-weight:600;margin:0 0 10px">{frappe.utils.escape_html(subject)}</p>
    <p style="white-space:pre-line;line-height:1.5">{frappe.utils.escape_html(strip_html(cstr(message)))}</p>
    <p style="margin-top:22px"><a href="{url}" style="background:{color};color:#fff;padding:10px 18px;border-radius:6px;text-decoration:none">{_("Open in portal")}</a></p>
  </div>
  <div style="padding:12px 22px;color:#6b7280;font-size:12px">{frappe.utils.escape_html(settings.support_email or "")} {frappe.utils.escape_html(settings.support_phone or "")}</div>
</div>"""
	recipients = [frappe.db.get_value("User", u, "email") or u for u in users]
	try:
		frappe.sendmail(recipients=recipients, subject=f"{subject} - {name}", message=body, delayed=True)
	except Exception:
		frappe.log_error(title="Web User Portal: email notification")


# ------------------------------------------------------------------ staff side
def to_staff(users, subject, reference_doctype=None, reference_name=None, message=""):
	for user in users:
		try:
			frappe.get_doc(
				{
					"doctype": "Notification Log",
					"for_user": user,
					"type": "Alert",
					"subject": cstr(subject)[:140],
					"email_content": cstr(message)[:2000],
					"document_type": reference_doctype,
					"document_name": reference_name,
					"from_user": frappe.session.user if frappe.session.user != "Guest" else None,
				}
			).insert(ignore_permissions=True)
		except Exception:
			frappe.log_error(title="Web User Portal: staff notification")


# ------------------------------------------------------------------ document events
def _party_of(doc, cfg, mode):
	field = access.side_field(cfg, mode, "field")
	if not field or not cint(cfg.get("customer_access" if mode == CUSTOMER else "supplier_access")):
		return []
	child = access.side_field(cfg, mode, "child_table")
	if child:
		return list({cstr(r.get(field)) for r in (doc.get(child) or []) if r.get(field)})
	type_field = access.side_field(cfg, mode, "type_field")
	if type_field and cstr(doc.get(type_field)) != mode:
		return []
	return [doc.get(field)] if doc.get(field) else []


def _document_event(doc, event):
	cfg = access.get_configs().get(doc.doctype)
	if not cfg:
		return
	if event == "submit" and not cint(cfg.get("notify_on_submit")):
		return
	if event == "cancel" and not cint(cfg.get("notify_on_cancel")):
		return
	for mode in (CUSTOMER, SUPPLIER):
		for party in _party_of(doc, cfg, mode):
			users = portal_users(mode, party, area=cfg.get("area"))
			if not users:
				continue
			label = (cfg.get("menu_label_customer") if mode == CUSTOMER else cfg.get("menu_label_supplier")) or doc.doctype
			status = access.map_status(cfg, doc, mode)
			if status.get("hidden"):
				continue
			if event == "submit":
				subject = _("{0} {1} has been issued").format(_(doc.doctype), doc.name)
				if doc.doctype == "Sales Order":
					subject = _("Your order {0} has been approved").format(doc.name)
				elif doc.doctype == "Purchase Order":
					subject = _("New purchase order {0} needs your confirmation").format(doc.name)
				elif doc.doctype == "Payment Entry":
					subject = _("Payment {0} has been recorded").format(doc.name)
			else:
				subject = _("{0} {1} has been cancelled").format(_(doc.doctype), doc.name)
			message = _("Status: {0}").format(status["label"]) if status.get("label") else ""
			to_portal(users, subject, message, "Purchase Order" if doc.doctype == "Purchase Order" else "Document", doc.doctype, doc.name)


def on_submit(doc, method=None):
	_safe(doc, "submit")


def on_cancel(doc, method=None):
	_safe(doc, "cancel")


def _safe(doc, event):
	"""Notifications must never stop staff from submitting or cancelling."""
	if doc.doctype.startswith("Web Portal "):
		return
	try:
		if doc.doctype not in (access.get_configs() or {}):
			return
		_document_event(doc, event)
	except Exception:
		frappe.log_error(title=f"Web User Portal: notification for {doc.doctype} {doc.name}")
