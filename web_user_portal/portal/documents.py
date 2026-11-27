"""Lists, document view, tracker, related documents, print / PDF, files and search."""
import mimetypes

import frappe
from frappe import _
from frappe.query_builder import Criterion, Order
from frappe.query_builder.functions import Count
from frappe.utils import cint, cstr, flt, formatdate, getdate

from web_user_portal.portal import access, audit
from web_user_portal.portal.access import CUSTOMER, SUPPLIER

MAX_PAGE = 100


# ------------------------------------------------------------------ list
def _date_field(cfg, doctype):
	meta = frappe.get_meta(doctype)
	for f in (cstr(cfg.get("date_field")).strip(), "posting_date", "transaction_date", "schedule_date"):
		if f and meta.get_field(f):
			return f
	return "creation"


def _title_field(cfg, doctype, mode):
	field = cstr(cfg.get("title_field")).strip()
	if field and field in access.allowed_fieldnames(cfg, mode) and frappe.get_meta(doctype).get_field(field):
		return field
	return None


def list_documents(doctype, as_party=None, search=None, status=None, from_date=None, to_date=None, start=0, page_length=20, sort="desc"):
	account, mode, party = access.require_mode(as_party)
	cfg = access.get_config(doctype, mode, account, need="allow_list")
	meta = frappe.get_meta(doctype)
	T, q = access.owned_query(doctype, cfg, mode, party)

	date_field = _date_field(cfg, doctype)
	title_field = _title_field(cfg, doctype, mode)
	status_field = cstr(cfg.get("status_field")).strip() or "status"
	has_status = bool(meta.get_field(status_field))

	# list columns: only allowed fields that are marked "List Column"
	list_cols = []
	for f in access.allowed_fields(cfg, mode):
		df = meta.get_field(f["fieldname"])
		if f["in_list"] and df and df.fieldtype not in access.DISPLAY_SKIP and df.fieldtype not in ("Table", "Table MultiSelect"):
			list_cols.append((f, df))
	list_cols = list_cols[:6]

	select = {"name", "docstatus", date_field}
	if has_status:
		select.add(status_field)
	if title_field:
		select.add(title_field)
	for f, df in list_cols:
		select.add(df.fieldname)
		if df.fieldtype == "Currency" and df.options and meta.get_field(df.options):
			select.add(df.options)
	if meta.get_field("currency"):
		select.add("currency")

	# filters
	search = cstr(search).strip()
	if search:
		like = f"%{search}%"
		ors = [T.name.like(like)]
		if title_field:
			ors.append(T[title_field].like(like))
		for f, df in list_cols:
			if df.fieldtype in ("Data", "Link", "Small Text", "Select"):
				ors.append(T[df.fieldname].like(like))
		q = q.where(Criterion.any(ors))
	if from_date:
		q = q.where(T[date_field] >= getdate(from_date))
	if to_date:
		q = q.where(T[date_field] <= getdate(to_date))
	hidden = [s["internal_status"] for s in cfg["statuses"] if s["hide"]]
	if has_status and hidden:
		q = q.where(T[status_field].notin(hidden))
	if status and has_status:
		# status filter is by the label the user sees; translate back to internal statuses
		internal = _internal_statuses_for_label(cfg, mode, status)
		if internal:
			q = q.where(T[status_field].isin(internal))
		else:
			q = q.where(T.name == "")  # unknown label -> nothing

	total = (q.select(Count(T.name))).run()[0][0]
	page_length = max(1, min(cint(page_length) or 20, MAX_PAGE))
	order = Order.asc if cstr(sort).lower() == "asc" else Order.desc
	rows = (
		q.select(*[T[f] for f in select])
		.orderby(T[date_field], order=order)
		.orderby(T.creation, order=order)
		.limit(page_length)
		.offset(max(0, cint(start)))
		.run(as_dict=True)
	)

	out = []
	for r in rows:
		r = frappe._dict(r)
		r.doctype = doctype
		st = access.map_status(cfg, r, mode)
		out.append(
			{
				"name": r.name,
				"title": cstr(r.get(title_field)) if title_field else "",
				"date": formatdate(r.get(date_field)) if r.get(date_field) else "",
				"status": {k: st[k] for k in ("label", "color", "step")},
				"cols": [access.format_cell(r.get(df.fieldname), df, r) for f, df in list_cols],
			}
		)
	audit.log("List Viewed", doctype)
	return {
		"doctype": doctype,
		"label": menu_label(cfg, mode),
		"columns": [{"label": _(f["label"] or df.label), "numeric": access.is_numeric(df.fieldtype)} for f, df in list_cols],
		"rows": out,
		"total": total,
		"start": cint(start),
		"page_length": page_length,
		"status_options": _status_labels(cfg, mode),
		"can_export": cint(cfg.get("allow_export")) and cint(account.caps.can_download),
	}


def _status_labels(cfg, mode):
	seen = []
	for s in cfg["statuses"]:
		if s["hide"]:
			continue
		label = (s["customer_label"] if mode == CUSTOMER else s["supplier_label"]) or s["customer_label"] or s["supplier_label"]
		if label and label not in seen:
			seen.append(label)
	return seen


def _internal_statuses_for_label(cfg, mode, label):
	out = []
	for s in cfg["statuses"]:
		shown = (s["customer_label"] if mode == CUSTOMER else s["supplier_label"]) or s["customer_label"] or s["supplier_label"]
		if shown == label and not s["hide"]:
			out.append(s["internal_status"])
	return out


def menu_label(cfg, mode):
	label = cfg.get("menu_label_customer") if mode == CUSTOMER else cfg.get("menu_label_supplier")
	return _(label or cfg["document_type"])


def export_list(doctype, as_party=None, search=None, status=None, from_date=None, to_date=None):
	"""Excel of the list (same filters, same allowed columns)."""
	from frappe.utils.xlsxutils import make_xlsx
	from werkzeug.wrappers import Response

	account, mode, party = access.require_mode(as_party)
	cfg = access.get_config(doctype, mode, account, need="allow_export")
	access.require_cap(account, "can_download")
	data = list_documents(doctype, as_party, search, status, from_date, to_date, 0, MAX_PAGE * 50)
	header = [_("Number"), _("Date"), _("Status")] + [c["label"] for c in data["columns"]]
	rows = [header] + [[r["name"], r["date"], r["status"]["label"]] + r["cols"] for r in data["rows"]]
	content = make_xlsx(rows, (data["label"] or doctype)[:31]).getvalue()
	audit.log("List Exported", doctype)
	return _file_response(content, f"{data['label']}.xlsx", attachment=True)


# ------------------------------------------------------------------ detail
def get_document(doctype, name, as_party=None):
	doc, cfg, account, mode, party = access.get_owned_doc(doctype, name, as_party)
	fields, tables = access.shape_doc(doc, cfg, mode)
	status = access.map_status(cfg, doc, mode)
	can_download = cint(account.caps.can_download)
	result = {
		"doctype": doctype,
		"slug": cfg["slug"],
		"label": menu_label(cfg, mode),
		"name": doc.name,
		"title": access.doc_title(cfg, doc) if _title_field(cfg, doctype, mode) else doc.name,
		"date": formatdate(access.doc_date(cfg, doc)),
		"amount": access.doc_amount(cfg, doc, mode),
		"status": {k: status[k] for k in ("label", "color", "step", "description")},
		"fields": fields,
		"tables": tables,
		"actions": {
			"print": cint(cfg.get("allow_print")) and can_download,
			"messages": cint(cfg.get("allow_messages")) and cint(access.get_settings().allow_messages),
			"post_message": cint(account.caps.can_message),
			"attachments": cint(cfg.get("allow_attachments")),
		},
		"tracker": tracker(doc, cfg, mode) if cint(cfg.get("allow_timeline")) else None,
		"related": related_documents(doc, account, mode, party),
		"attachments": list_attachments(doc, cfg, mode, party) if cint(cfg.get("allow_attachments")) else [],
	}
	# supplier tools
	if mode == SUPPLIER and doctype == "Purchase Order":
		from web_user_portal.portal import supplier

		result["po"] = supplier.po_state(doc, account)
	if mode == SUPPLIER and doctype == "Request for Quotation":
		from web_user_portal.portal import supplier

		result["rfq"] = supplier.rfq_state(doc, account, party)
	audit.log("Document Viewed", doctype, doc.name)
	return result


# ------------------------------------------------------------------ tracker
def _step(label, done, when=None, note=None, current=False):
	return {"label": label, "done": 1 if done else 0, "current": 1 if current else 0, "when": when or "", "note": note or ""}


def tracker(doc, cfg, mode):
	dt = doc.doctype
	created = formatdate(doc.creation)
	submitted = doc.docstatus == 1
	if doc.docstatus == 2:
		return {"cancelled": 1, "steps": [_step(_("Created"), 1, created), _step(_("Cancelled"), 1, current=True)]}

	if dt == "Sales Order":
		delivered = flt(doc.get("per_delivered"))
		billed = flt(doc.get("per_billed"))
		done = cstr(doc.get("status")) in ("Completed", "Closed")
		steps = [
			_step(_("Order Received"), 1, created),
			_step(_("Approved"), submitted, note=None if submitted else _("Being reviewed by our team")),
			_step(_("Delivery"), delivered >= 100, note=_("{0}% delivered").format(round(delivered)) if 0 < delivered < 100 else None),
			_step(_("Invoiced"), billed >= 100, note=_("{0}% invoiced").format(round(billed)) if 0 < billed < 100 else None),
			_step(_("Completed"), done),
		]
	elif dt == "Purchase Order":
		from web_user_portal.portal import supplier

		resp = supplier.latest_response(doc.name)
		received = flt(doc.get("per_received"))
		billed = flt(doc.get("per_billed"))
		accepted = resp and resp.action in ("Accepted", "Delivery Date Updated")
		steps = [
			_step(_("Order Issued"), submitted, formatdate(doc.transaction_date)),
			_step(
				_("Confirmed by Supplier"),
				accepted,
				formatdate(resp.response_time) if resp else None,
				note=_(resp.action) if resp and not accepted else None,
			),
			_step(_("Received"), received >= 100, note=_("{0}% received").format(round(received)) if 0 < received < 100 else None),
			_step(_("Billed"), billed >= 100),
			_step(_("Completed"), cstr(doc.get("status")) in ("Completed", "Closed")),
		]
	elif dt in ("Sales Invoice", "Purchase Invoice"):
		outstanding = flt(doc.get("outstanding_amount"))
		total = flt(doc.get("rounded_total") or doc.get("grand_total"))
		paid = submitted and outstanding <= 0
		steps = [
			_step(_("Issued"), submitted, formatdate(doc.posting_date)),
			_step(_("Due"), submitted, formatdate(doc.due_date) if doc.get("due_date") else None),
			_step(
				_("Paid"),
				paid,
				note=_("Partly paid") if submitted and 0 < outstanding < total else None,
			),
		]
	else:
		status = access.map_status(cfg, doc, mode)
		steps = [_step(_("Created"), 1, created), _step(_("Confirmed"), submitted)]
		if submitted and status["label"]:
			steps.append(_step(status["label"], 1, current=True))
	# mark the first not-done step as current
	if not any(s["current"] for s in steps):
		for s in steps:
			if not s["done"]:
				s["current"] = 1
				break
	return {"cancelled": 0, "steps": steps}


# ------------------------------------------------------------------ related documents
# (target doctype, child doctype, child field that points back to the source)
FORWARD = {
	"Quotation": [("Sales Order", "Sales Order Item", "prevdoc_docname")],
	"Sales Order": [("Delivery Note", "Delivery Note Item", "against_sales_order"), ("Sales Invoice", "Sales Invoice Item", "sales_order")],
	"Delivery Note": [("Sales Invoice", "Sales Invoice Item", "delivery_note")],
	"Sales Invoice": [("Payment Entry", "Payment Entry Reference", "reference_name"), ("Delivery Note", "Delivery Note Item", "against_sales_invoice")],
	"Request for Quotation": [("Supplier Quotation", "Supplier Quotation Item", "request_for_quotation")],
	"Supplier Quotation": [("Purchase Order", "Purchase Order Item", "supplier_quotation")],
	"Purchase Order": [("Purchase Receipt", "Purchase Receipt Item", "purchase_order"), ("Purchase Invoice", "Purchase Invoice Item", "purchase_order")],
	"Purchase Receipt": [("Purchase Invoice", "Purchase Invoice Item", "purchase_receipt")],
	"Purchase Invoice": [("Payment Entry", "Payment Entry Reference", "reference_name")],
}
# (child table of the source, field in it, target doctype)
BACKWARD = {
	"Sales Order": [("items", "prevdoc_docname", "Quotation")],
	"Delivery Note": [("items", "against_sales_order", "Sales Order")],
	"Sales Invoice": [("items", "sales_order", "Sales Order"), ("items", "delivery_note", "Delivery Note")],
	"Payment Entry": [("references", "reference_name", None)],
	"Supplier Quotation": [("items", "request_for_quotation", "Request for Quotation")],
	"Purchase Order": [("items", "supplier_quotation", "Supplier Quotation")],
	"Purchase Receipt": [("items", "purchase_order", "Purchase Order")],
	"Purchase Invoice": [("items", "purchase_order", "Purchase Order"), ("items", "purchase_receipt", "Purchase Receipt")],
}


def related_documents(doc, account, mode, party, limit=20):
	candidates = []
	for target, child, field in FORWARD.get(doc.doctype, []):
		if not frappe.db.exists("DocType", child):
			continue
		filters = {field: doc.name, "parenttype": target}
		if child == "Payment Entry Reference":
			filters["reference_doctype"] = doc.doctype
		names = frappe.get_all(child, filters=filters, pluck="parent", distinct=True, limit_page_length=limit)
		candidates += [(target, n) for n in names]
	for table, field, target in BACKWARD.get(doc.doctype, []):
		for row in doc.get(table) or []:
			value = row.get(field)
			t = target or row.get("reference_doctype")
			if value and t:
				candidates.append((t, value))

	out, seen = [], set()
	for dt, name in candidates:
		if (dt, name) in seen or dt == doc.doctype and name == doc.name:
			continue
		seen.add((dt, name))
		try:
			cfg = access.get_config(dt, mode, account, need="allow_detail")
			if not frappe.db.exists(dt, name):
				continue
			rdoc = frappe.get_doc(dt, name)
			if not access.doc_belongs(rdoc, cfg, mode, party, account):
				continue
			st = access.map_status(cfg, rdoc, mode)
			if st.get("hidden"):
				continue
		except access.PortalAccessError:
			continue
		out.append(
			{
				"doctype": dt,
				"slug": cfg["slug"],
				"label": menu_label(cfg, mode),
				"name": name,
				"date": formatdate(access.doc_date(cfg, rdoc)),
				"amount": access.doc_amount(cfg, rdoc, mode),
				"status": {k: st[k] for k in ("label", "color")},
			}
		)
		if len(out) >= limit:
			break
	return out


# ------------------------------------------------------------------ attachments
def _message_files(doc, mode, party):
	msgs = frappe.get_all(
		"Web Portal Message",
		filters={"party_type": mode, "party": party, "reference_doctype": doc.doctype, "reference_name": doc.name},
		pluck="name",
	)
	if not msgs:
		return []
	return frappe.get_all(
		"File",
		filters={"attached_to_doctype": "Web Portal Message", "attached_to_name": ["in", msgs], "is_folder": 0},
		fields=["name", "file_name", "file_size", "creation"],
		order_by="creation desc",
	)


def list_attachments(doc, cfg, mode, party):
	files = _message_files(doc, mode, party)
	if cint(access.get_settings().share_document_attachments):
		files += frappe.get_all(
			"File",
			filters={"attached_to_doctype": doc.doctype, "attached_to_name": doc.name, "is_folder": 0},
			fields=["name", "file_name", "file_size", "creation"],
			order_by="creation desc",
		)
	return [
		{"id": f.name, "file_name": f.file_name, "size": cint(f.file_size), "date": formatdate(f.creation)}
		for f in files
	]


def can_access_file(file_doc, account):
	"""A file is downloadable only through a document or message this account owns."""
	dt, dn = file_doc.attached_to_doctype, file_doc.attached_to_name
	if not dt or not dn:
		return False
	if dt == "Web Portal Message":
		msg = frappe.db.get_value("Web Portal Message", dn, ["party_type", "party", "to_user"], as_dict=True)
		if not msg:
			return False
		own_party = account.customer if msg.party_type == CUSTOMER else account.supplier
		if not own_party or msg.party != own_party:
			return False
		# a message to one person is only for that person (and staff)
		return not msg.to_user or msg.to_user == account.user
	if not cint(access.get_settings().share_document_attachments):
		return False
	for mode in account.modes:
		try:
			doc, cfg, *_rest = access.get_owned_doc(dt, dn, mode, need="allow_attachments")
			return True
		except access.PortalAccessError:
			continue
	return False


def download_file(file_id):
	account = access.require_account()
	access.require_cap(account, "can_download")
	if not file_id or not frappe.db.exists("File", file_id):
		access.not_found()
	f = frappe.get_doc("File", file_id)
	if f.is_folder or not can_access_file(f, account):
		access.not_found()
	content = f.get_content()
	if isinstance(content, str):
		content = content.encode("utf-8")
	audit.log("File Downloaded", f.attached_to_doctype, f.attached_to_name, f.file_name)
	return _file_response(content, f.file_name, attachment=True)


def _file_response(content, file_name, attachment=False, mimetype=None):
	from werkzeug.wrappers import Response

	safe = cstr(file_name).replace('"', "").replace("\n", " ").strip() or "file"
	mimetype = mimetype or mimetypes.guess_type(safe)[0] or "application/octet-stream"
	resp = Response(content, mimetype=mimetype)
	disp = "attachment" if attachment else "inline"
	resp.headers["Content-Disposition"] = f'{disp}; filename="{safe}"'
	resp.headers["Cache-Control"] = "private, no-store"
	resp.headers["X-Content-Type-Options"] = "nosniff"
	return resp


# ------------------------------------------------------------------ print / pdf
def document_pdf(doctype, name, as_party=None, download=0):
	doc, cfg, account, mode, party = access.get_owned_doc(doctype, name, as_party, need="allow_print")
	access.require_cap(account, "can_download")
	from web_user_portal.portal.pdf import render_document_pdf

	pdf = render_document_pdf(doc, cfg.get("print_format"), cfg.get("letter_head"))
	audit.log("PDF Downloaded" if cint(download) else "Document Printed", doctype, name)
	return _file_response(pdf, f"{name}.pdf", attachment=bool(cint(download)), mimetype="application/pdf")


# ------------------------------------------------------------------ search
def search(q, as_party=None, limit=30):
	account, mode, party = access.require_mode(as_party)
	q = cstr(q).strip()
	if len(q) < 2:
		return []
	out = []
	for cfg in access.visible_configs(account, mode):
		if not cint(cfg.get("allow_search")) or not cint(cfg.get("allow_list")):
			continue
		dt = cfg["document_type"]
		T, query = access.owned_query(dt, cfg, mode, party)
		title_field = _title_field(cfg, dt, mode)
		ors = [T.name.like(f"%{q}%")]
		if title_field:
			ors.append(T[title_field].like(f"%{q}%"))
		date_field = _date_field(cfg, dt)
		rows = (
			query.where(Criterion.any(ors))
			.select(T.name, T[date_field].as_("d"), T.docstatus, *( [T[title_field].as_("t")] if title_field else []))
			.orderby(T.creation, order=Order.desc)
			.limit(8)
			.run(as_dict=True)
		)
		for r in rows:
			out.append(
				{
					"doctype": dt,
					"slug": cfg["slug"],
					"label": menu_label(cfg, mode),
					"name": r.name,
					"title": cstr(r.get("t") or ""),
					"date": formatdate(r.d) if r.d else "",
				}
			)
		if len(out) >= limit:
			break
	# messages
	if cint(access.get_settings().allow_messages):
		for m in frappe.get_all(
			"Web Portal Message",
			filters={"party_type": mode, "party": party, "message": ["like", f"%{q}%"]},
			fields=["name", "message", "creation", "reference_doctype", "reference_name"],
			order_by="creation desc",
			limit_page_length=5,
		):
			out.append(
				{
					"doctype": "Message",
					"slug": "messages",
					"label": _("Message"),
					"name": m.name,
					"title": cstr(m.message)[:80],
					"date": formatdate(m.creation),
					"thread": f"{m.reference_doctype}::{m.reference_name}" if m.reference_doctype else "general",
				}
			)
	return out[:limit]
