"""Supplier collaboration: purchase order responses and quotations against RFQs."""
import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, format_datetime, formatdate, getdate, now_datetime, nowdate, strip_html

from web_user_portal.portal import access, audit, notify
from web_user_portal.portal.access import SUPPLIER

RESP = "Web Portal PO Response"
ACTIONS = {
	"Accepted": "allow_po_accept",
	"Rejected": "allow_po_reject",
	"Modification Requested": "allow_po_modification",
	"Delivery Date Updated": "allow_delivery_date",
}


def latest_response(po_name):
	rows = frappe.get_all(
		RESP,
		filters={"purchase_order": po_name},
		fields=["name", "action", "expected_delivery_date", "reason", "remarks", "response_time", "user"],
		order_by="creation desc",
		limit_page_length=1,
	)
	return rows[0] if rows else None


def po_state(doc, account):
	settings = access.get_settings()
	resp = latest_response(doc.name)
	open_po = doc.docstatus == 1 and cstr(doc.status) not in ("Completed", "Closed", "Cancelled", "Delivered")
	can = cint(account.caps.can_respond_po) and open_po
	history = frappe.get_all(
		RESP,
		filters={"purchase_order": doc.name},
		fields=["action", "expected_delivery_date", "reason", "remarks", "response_time", "user"],
		order_by="creation desc",
		limit_page_length=20,
	)
	return {
		"open": 1 if open_po else 0,
		"latest": {
			"action": _(resp.action),
			"raw_action": resp.action,
			"when": format_datetime(resp.response_time, "dd MMM yyyy, HH:mm"),
			"expected": formatdate(resp.expected_delivery_date) if resp.expected_delivery_date else "",
		}
		if resp
		else None,
		"actions": [a for a, key in ACTIONS.items() if can and cint(settings.get(key))],
		"required_by": formatdate(doc.schedule_date) if doc.get("schedule_date") else "",
		"history": [
			{
				"action": _(h.action),
				"expected": formatdate(h.expected_delivery_date) if h.expected_delivery_date else "",
				"reason": cstr(h.reason),
				"remarks": cstr(h.remarks),
				"when": format_datetime(h.response_time, "dd MMM yyyy, HH:mm"),
				"by": frappe.utils.get_fullname(h.user) if h.user else "",
			}
			for h in history
		],
	}


def respond_po(name, action, reason=None, expected_delivery_date=None, remarks=None):
	doc, cfg, account, mode, party = access.get_owned_doc("Purchase Order", name, SUPPLIER)
	access.require_cap(account, "can_respond_po")
	settings = access.get_settings()
	if action not in ACTIONS or not cint(settings.get(ACTIONS[action])):
		access.deny(_("This response is not available."))
	if doc.docstatus != 1 or cstr(doc.status) in ("Completed", "Closed", "Cancelled", "Delivered"):
		frappe.throw(_("This purchase order is no longer open."))
	reason = cstr(reason).strip()[:2000]
	remarks = cstr(remarks).strip()[:2000]
	if action in ("Rejected", "Modification Requested") and not reason:
		frappe.throw(_("Please give a reason."))
	expected = None
	if expected_delivery_date:
		expected = getdate(expected_delivery_date)
		if expected < getdate(nowdate()):
			frappe.throw(_("The expected delivery date cannot be in the past."))
	if action == "Delivery Date Updated" and not expected:
		frappe.throw(_("Please choose the expected delivery date."))

	resp = frappe.get_doc(
		{
			"doctype": RESP,
			"purchase_order": doc.name,
			"supplier": party,
			"action": action,
			"reason": reason,
			"remarks": remarks,
			"expected_delivery_date": expected,
			"user": account.user,
			"response_time": now_datetime(),
		}
	)
	resp.insert(ignore_permissions=True)

	# internal record on the PO timeline (staff only; never shown in the portal)
	text = _("Supplier response via portal: {0}").format(_(action))
	if expected:
		text += " - " + _("expected delivery {0}").format(formatdate(expected))
	if reason:
		text += " - " + reason
	try:
		doc.add_comment("Info", text)
	except Exception:
		pass
	staff = notify.staff_users(settings.purchase_notification_role, notify.doc_staff(doc))
	notify.to_staff(staff, _("{0}: {1} {2}").format(party, _(action), doc.name), "Purchase Order", doc.name, text)
	audit.log("PO " + action, "Purchase Order", doc.name, reason or remarks)
	return {"ok": 1}


# ------------------------------------------------------------------ RFQ -> Supplier Quotation
def rfq_state(doc, account, party):
	settings = access.get_settings()
	existing = frappe.get_all(
		"Supplier Quotation Item",
		filters={"request_for_quotation": doc.name, "parenttype": "Supplier Quotation"},
		pluck="parent",
		distinct=True,
	)
	mine = []
	if existing:
		mine = frappe.get_all(
			"Supplier Quotation",
			filters={"name": ["in", existing], "supplier": party, "docstatus": ["<", 2]},
			fields=["name", "docstatus", "transaction_date"],
		)
	can = (
		doc.docstatus == 1
		and cint(settings.allow_supplier_quotation)
		and cint(account.caps.can_submit_quotations)
		and frappe.db.exists("DocType", "Supplier Quotation")
	)
	items = []
	if can:
		for row in doc.items:
			items.append(
				{
					"row": row.name,
					"item_code": row.item_code,
					"item_name": row.item_name or row.item_code,
					"description": frappe.utils.strip_html(cstr(row.description))[:300],
					"qty": flt(row.qty),
					"uom": row.uom or row.stock_uom,
					"schedule_date": formatdate(row.schedule_date) if row.get("schedule_date") else "",
				}
			)
	return {
		"can_quote": 1 if can else 0,
		"items": items,
		"quotations": [{"name": q.name, "date": formatdate(q.transaction_date), "draft": 1 if q.docstatus == 0 else 0} for q in mine],
	}


def submit_quotation(rfq, rates, valid_till=None, remarks=None):
	doc, cfg, account, mode, party = access.get_owned_doc("Request for Quotation", rfq, SUPPLIER)
	access.require_cap(account, "can_submit_quotations")
	settings = access.get_settings()
	if not cint(settings.allow_supplier_quotation) or doc.docstatus != 1:
		access.deny(_("Quotations cannot be sent for this request."))
	rates = frappe.parse_json(rates) if isinstance(rates, str) else (rates or {})
	if not isinstance(rates, dict):
		frappe.throw(_("Invalid rates."))
	rows = {r.name: r for r in doc.items}
	sq = frappe.new_doc("Supplier Quotation")
	sq.supplier = party
	sq.company = doc.company
	sq.transaction_date = nowdate()
	if valid_till:
		vt = getdate(valid_till)
		if vt < getdate(nowdate()):
			frappe.throw(_("'Valid till' cannot be in the past."))
		sq.valid_till = vt
	added = 0
	for row_name, value in rates.items():
		row = rows.get(row_name)  # only rows of this RFQ can be quoted
		rate = flt(value)
		if not row or rate <= 0:
			continue
		sq.append(
			"items",
			{
				"item_code": row.item_code,
				"item_name": row.item_name,
				"description": row.description,
				"qty": row.qty,
				"uom": row.uom,
				"stock_uom": row.stock_uom,
				"conversion_factor": row.conversion_factor or 1,
				"rate": rate,
				"warehouse": row.warehouse,
				"request_for_quotation": doc.name,
				"request_for_quotation_item": row.name,
				"schedule_date": row.get("schedule_date"),
			},
		)
		added += 1
	if not added:
		frappe.throw(_("Enter a rate for at least one item."))
	if remarks and sq.meta.get_field("terms"):
		sq.terms = cstr(remarks)[:2000]
	sq.flags.ignore_permissions = True
	try:
		with access.system_context():
			sq.run_method("set_missing_values")
			sq.insert(ignore_permissions=True)
			access.set_portal_owner(sq, account.user)
	except (frappe.ValidationError, frappe.PermissionError) as e:
		frappe.clear_last_message()
		frappe.log_error(title="Web User Portal: quotation failed")
		frappe.throw(_("We could not save your quotation: {0}").format(strip_html(cstr(e)) or _("please contact us")))
	staff = notify.staff_users(settings.purchase_notification_role, notify.doc_staff(doc))
	notify.to_staff(staff, _("{0} sent quotation {1} for {2}").format(party, sq.name, doc.name), "Supplier Quotation", sq.name)
	audit.log("Quotation Submitted", "Supplier Quotation", sq.name, doc.name)
	return {"ok": 1, "name": sq.name}
