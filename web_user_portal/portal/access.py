"""Central security engine of the Web User Portal.

Every portal request goes through this module:

* get_account()        -> who is logged in and which Customer / Supplier they belong to
* require_mode()       -> the side (Customer or Supplier) the request is for, verified
* owned_query()        -> a query that can only ever return the account's own records
* get_owned_doc()      -> one document, only if it belongs to the account
* allowed_fields()     -> the fields an administrator allowed for that side
* shape_doc()          -> a document reduced to the allowed fields (child tables included)

Rules
-----
* The Customer / Supplier is never taken from the browser. It always comes from
  the logged-in user's Web Portal User record.
* "Not found" and "not allowed" give the same answer, so record names cannot be probed.
* Fields that are not ticked for a side are never sent to the browser (not hidden: absent).
"""
from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils import cint, cstr, getdate, nowdate, strip_html

CUSTOMER = "Customer"
SUPPLIER = "Supplier"
MODES = (CUSTOMER, SUPPLIER)

AREA_CAP = {
	"Orders": "can_view_orders",
	"Deliveries": "can_view_deliveries",
	"Finance": "can_view_finance",
	"Purchasing": "can_view_purchasing",
	"Other": "can_view_other",
}

ROLE_CAPS = (
	"can_view_orders",
	"can_view_deliveries",
	"can_view_finance",
	"can_view_purchasing",
	"can_view_other",
	"can_place_orders",
	"can_respond_po",
	"can_submit_quotations",
	"can_message",
	"can_download",
)

CONFIG_CACHE_KEY = "web_user_portal:doc_configs"


class PortalAccessError(frappe.PermissionError):
	"""Raised for anything a portal user may not see or do."""


def deny(message=None):
	raise PortalAccessError(message or _("This page is not available."))


def not_found():
	# same message whether the record does not exist or belongs to someone else
	raise PortalAccessError(_("This document is not available."))


# ------------------------------------------------------------------ settings
def get_settings():
	return frappe.get_cached_doc("Web Portal Settings")


# ------------------------------------------------------------------ account
def _role_caps(role_name):
	caps = {c: 1 for c in ROLE_CAPS}  # no role set = account owner, full access
	if role_name:
		row = frappe.db.get_value("Web Portal Role", role_name, list(ROLE_CAPS), as_dict=True)
		if row:
			caps = {c: cint(row.get(c)) for c in ROLE_CAPS}
		else:
			caps = {c: 0 for c in ROLE_CAPS}  # unknown role: least privilege
	return frappe._dict(caps)


def get_account(user=None):
	"""Portal account of a user, or None. Cached for the current request only."""
	user = user or frappe.session.user
	if not user or user == "Guest":
		return None
	cache = getattr(frappe.local, "wup_accounts", None)
	if cache is None:
		cache = frappe.local.wup_accounts = {}
	if user in cache:
		return cache[user]

	account = None
	row = frappe.db.get_value(
		"Web Portal User",
		{"user": user},
		["name", "enabled", "customer", "supplier", "contact", "portal_role"],
		as_dict=True,
	)
	user_row = frappe.db.get_value("User", user, ["enabled", "user_type", "full_name", "email"], as_dict=True)
	if row and cint(row.enabled) and user_row and cint(user_row.enabled) and user_row.user_type == "Website User":
		settings = get_settings()
		customer = row.customer if cint(settings.enable_customer_portal) else None
		supplier = row.supplier if cint(settings.enable_supplier_portal) else None
		if customer and cint(frappe.db.get_value("Customer", customer, "disabled")):
			customer = None
		if supplier and cint(frappe.db.get_value("Supplier", supplier, "disabled")):
			supplier = None
		if customer or supplier:
			account = frappe._dict(
				user=user,
				full_name=user_row.full_name or user,
				email=user_row.email or user,
				customer=customer,
				supplier=supplier,
				contact=row.contact,
				portal_role=row.portal_role,
				caps=_role_caps(row.portal_role),
				modes=[m for m, p in ((CUSTOMER, customer), (SUPPLIER, supplier)) if p],
			)
	cache[user] = account
	return account


def require_account():
	account = get_account()
	if not account:
		if frappe.session.user == "Guest":
			raise frappe.AuthenticationError(_("Please sign in."))
		deny(_("Your portal access is not active. Please contact us."))
	return account


def require_mode(mode=None):
	"""(account, mode, party) for the side the request is about. Party comes from the server only."""
	account = require_account()
	mode = cstr(mode).strip().title() or account.modes[0]
	if mode not in account.modes:
		mode = account.modes[0]
	party = account.customer if mode == CUSTOMER else account.supplier
	return account, mode, party


def require_cap(account, cap):
	if not cint(account.caps.get(cap)):
		deny(_("Your portal role does not allow this. Please ask the main user of your account."))


def account_users(mode, party):
	"""All active portal users of the same business account (used for 'drafts we created')."""
	field = "customer" if mode == CUSTOMER else "supplier"
	return frappe.get_all("Web Portal User", filters={field: party, "enabled": 1}, pluck="user")


# ------------------------------------------------------------------ document configuration
def _load_configs():
	out = {}
	docs = frappe.get_all("Web Portal Document", filters={"enabled": 1}, pluck="name")
	for name in docs:
		doc = frappe.get_doc("Web Portal Document", name)
		if not frappe.db.exists("DocType", doc.document_type):
			continue
		cfg = {
			k: doc.get(k)
			for k in (
				"document_type", "area", "icon", "sort_order",
				"customer_access", "menu_label_customer", "customer_field", "customer_type_field", "customer_child_table",
				"supplier_access", "menu_label_supplier", "supplier_field", "supplier_type_field", "supplier_child_table",
				"allow_list", "allow_detail", "allow_print", "allow_search", "allow_messages", "allow_timeline",
				"allow_attachments", "allow_export", "print_format", "letter_head", "notify_on_submit", "notify_on_cancel",
				"date_field", "amount_field", "title_field", "status_field",
			)
		}
		cfg["fields"] = [
			{
				"fieldname": f.fieldname,
				"label": f.label or f.fieldname,
				"fieldtype": f.fieldtype,
				"table_field": f.table_field or "",
				"show_customer": cint(f.show_customer),
				"show_supplier": cint(f.show_supplier),
				"in_list": cint(f.in_list),
			}
			for f in doc.fields
		]
		cfg["statuses"] = [
			{
				"internal_status": s.internal_status,
				"customer_label": s.customer_label,
				"supplier_label": s.supplier_label,
				"color": (s.color or "Blue").lower(),
				"step": cint(s.step),
				"description": s.description or "",
				"hide": cint(s.hide),
			}
			for s in doc.statuses
		]
		cfg["slug"] = slug(doc.document_type)
		out[doc.document_type] = cfg
	return out


def get_configs():
	configs = frappe.cache().get_value(CONFIG_CACHE_KEY)
	if configs is None:
		configs = _load_configs()
		frappe.cache().set_value(CONFIG_CACHE_KEY, configs)
	return configs


def clear_config_cache(*args, **kwargs):
	frappe.cache().delete_value(CONFIG_CACHE_KEY)


def slug(doctype):
	return cstr(doctype).lower().replace(" ", "-")


def doctype_from_slug(value):
	for dt, cfg in get_configs().items():
		if cfg["slug"] == value or dt == value:
			return dt
	return None


def side_field(cfg, mode, key):
	prefix = "customer_" if mode == CUSTOMER else "supplier_"
	return cstr(cfg.get(prefix + key)).strip()


def get_config(doctype, mode, account=None, need=None):
	"""Config of a document type that this account may use on this side, else PortalAccessError."""
	cfg = get_configs().get(doctype)
	if not cfg:
		not_found()
	if not cint(cfg.get("customer_access" if mode == CUSTOMER else "supplier_access")):
		not_found()
	if not side_field(cfg, mode, "field"):
		not_found()
	if account is not None:
		cap = AREA_CAP.get(cfg.get("area") or "Other", "can_view_other")
		if not cint(account.caps.get(cap)):
			not_found()
	if need and not cint(cfg.get(need)):
		deny()
	return cfg


def visible_configs(account, mode):
	"""Configs this account may see on this side, in menu order."""
	out = []
	for dt, cfg in get_configs().items():
		try:
			get_config(dt, mode, account)
		except PortalAccessError:
			continue
		out.append(cfg)
	out.sort(key=lambda c: (cint(c.get("sort_order")), c["document_type"]))
	return out


# ------------------------------------------------------------------ fields
def allowed_fields(cfg, mode, table_field=""):
	key = "show_customer" if mode == CUSTOMER else "show_supplier"
	return [f for f in cfg["fields"] if f["table_field"] == (table_field or "") and f[key]]


def allowed_fieldnames(cfg, mode, table_field=""):
	return {f["fieldname"] for f in allowed_fields(cfg, mode, table_field)}


# ------------------------------------------------------------------ ownership
def _docstatus_criterion(T, mode, party):
	settings = get_settings()
	crit = T.docstatus == 1
	if cint(settings.show_draft_documents):
		crit = crit | (T.docstatus == 0)
	else:
		users = account_users(mode, party)
		if users:
			crit = crit | ((T.docstatus == 0) & T.owner.isin(users))
	if cint(settings.show_cancelled_documents):
		crit = crit | (T.docstatus == 2)
	return crit


def ownership_criterion(doctype, cfg, mode, party):
	"""Criterion that matches only documents of this party (server side, never from the browser)."""
	T = frappe.qb.DocType(doctype)
	field = side_field(cfg, mode, "field")
	type_field = side_field(cfg, mode, "type_field")
	child_table = side_field(cfg, mode, "child_table")
	meta = frappe.get_meta(doctype)

	if child_table:
		table_df = meta.get_field(child_table)
		if not table_df or table_df.fieldtype not in ("Table", "Table MultiSelect"):
			not_found()
		C = frappe.qb.DocType(table_df.options)
		sub = (
			frappe.qb.from_(C)
			.select(C.parent)
			.where((C[field] == party) & (C.parenttype == doctype) & (C.parentfield == child_table))
		)
		crit = T.name.isin(sub)
	else:
		if not meta.get_field(field):
			not_found()
		crit = T[field] == party
		if type_field:
			crit = crit & (T[type_field] == mode)
	return crit & _docstatus_criterion(T, mode, party)


def owned_query(doctype, cfg, mode, party):
	T = frappe.qb.DocType(doctype)
	return T, frappe.qb.from_(T).where(ownership_criterion(doctype, cfg, mode, party))


def doc_belongs(doc, cfg, mode, party, account):
	field = side_field(cfg, mode, "field")
	type_field = side_field(cfg, mode, "type_field")
	child_table = side_field(cfg, mode, "child_table")
	if child_table:
		owned = any(cstr(row.get(field)) == party for row in (doc.get(child_table) or []))
	else:
		owned = cstr(doc.get(field)) == party and (not type_field or cstr(doc.get(type_field)) == mode)
	if not owned:
		return False
	settings = get_settings()
	if doc.docstatus == 1:
		return True
	if doc.docstatus == 0:
		return cint(settings.show_draft_documents) or doc.owner in account_users(mode, party)
	return cint(settings.show_cancelled_documents)


def get_owned_doc(doctype, name, mode_hint=None, need="allow_detail"):
	"""(doc, cfg, account, mode, party) or PortalAccessError. Never reveals whether the record exists."""
	account, mode, party = require_mode(mode_hint)
	cfg = get_config(doctype, mode, account, need=need)
	if not name or not frappe.db.exists(doctype, name):
		not_found()
	doc = frappe.get_doc(doctype, name)
	if not doc_belongs(doc, cfg, mode, party, account):
		not_found()
	status = map_status(cfg, doc, mode)
	if status.get("hidden"):
		not_found()
	return doc, cfg, account, mode, party


# ------------------------------------------------------------------ status labels
GENERIC_STATUS = {
	0: ("In Review", "orange", 1),
	1: ("Confirmed", "blue", 2),
	2: ("Cancelled", "red", 0),
}


def raw_status(cfg, doc):
	field = cstr(cfg.get("status_field")).strip() or "status"
	value = doc.get(field) if hasattr(doc, "get") else None
	return cstr(value)


def map_status(cfg, doc, mode):
	"""Customer / supplier friendly status. Internal names are never shown unless mapped to themselves."""
	value = raw_status(cfg, doc)
	docstatus = cint(doc.get("docstatus"))
	for s in cfg.get("statuses") or []:
		if s["internal_status"] and s["internal_status"] == value:
			label = (s["customer_label"] if mode == CUSTOMER else s["supplier_label"]) or s["customer_label"] or s["supplier_label"]
			if label:
				return {
					"label": label,
					"color": s["color"],
					"step": s["step"],
					"description": s["description"],
					"hidden": s["hide"],
				}
			if s["hide"]:
				return {"label": "", "color": "gray", "step": 0, "description": "", "hidden": 1}
	label, color, step = GENERIC_STATUS.get(docstatus, GENERIC_STATUS[1])
	return {"label": _(label), "color": color, "step": step, "description": "", "hidden": 0}


# ------------------------------------------------------------------ values
DISPLAY_SKIP = {"Section Break", "Column Break", "Tab Break", "HTML", "Button", "Fold", "Heading", "Image"}
TEXTISH = {"Text Editor", "HTML Editor", "Markdown Editor", "Text", "Small Text", "Long Text", "Code"}


def format_cell(value, df, doc):
	"""Plain text value for the browser (no HTML from documents ever reaches the page)."""
	if value is None or value == "":
		return ""
	try:
		if df is not None and df.fieldtype in TEXTISH:
			return strip_html(cstr(value)).strip()
		if df is not None and df.fieldtype == "Check":
			return _("Yes") if cint(value) else _("No")
		text = frappe.format_value(value, df, doc) if df is not None else value
		return strip_html(cstr(text)).strip()
	except Exception:
		return strip_html(cstr(value)).strip()


def shape_doc(doc, cfg, mode):
	"""Only the allowed fields of a document, ready for display."""
	meta = frappe.get_meta(doc.doctype)
	fields = []
	tables = []
	for f in allowed_fields(cfg, mode):
		df = meta.get_field(f["fieldname"])
		if not df or df.fieldtype in DISPLAY_SKIP:
			continue
		if df.fieldtype in ("Table", "Table MultiSelect"):
			child_meta = frappe.get_meta(df.options)
			cols = []
			for cf in allowed_fields(cfg, mode, table_field=df.fieldname):
				cdf = child_meta.get_field(cf["fieldname"])
				if cdf and cdf.fieldtype not in DISPLAY_SKIP and cdf.fieldtype not in ("Table", "Table MultiSelect"):
					cols.append((cf, cdf))
			if not cols:
				continue
			rows = []
			for row in doc.get(df.fieldname) or []:
				rows.append([format_cell(row.get(cf["fieldname"]), cdf, row) for cf, cdf in cols])
			tables.append(
				{
					"fieldname": df.fieldname,
					"label": _(f["label"] or df.label),
					"columns": [
						{"label": _(cf["label"] or cdf.label), "fieldtype": cdf.fieldtype, "numeric": is_numeric(cdf.fieldtype)}
						for cf, cdf in cols
					],
					"rows": rows,
				}
			)
			continue
		fields.append(
			{
				"fieldname": df.fieldname,
				"label": _(f["label"] or df.label),
				"fieldtype": df.fieldtype,
				"value": format_cell(doc.get(df.fieldname), df, doc),
				"numeric": is_numeric(df.fieldtype),
				"long": df.fieldtype in TEXTISH,
			}
		)
	return fields, tables


def is_numeric(fieldtype):
	return fieldtype in ("Currency", "Float", "Int", "Percent")


def doc_date(cfg, doc):
	field = cstr(cfg.get("date_field")).strip()
	for f in (field, "posting_date", "transaction_date", "schedule_date"):
		if f and doc.get(f):
			return doc.get(f)
	return getdate(doc.get("creation") or nowdate())


def doc_amount(cfg, doc, mode):
	field = cstr(cfg.get("amount_field")).strip()
	if not field or field not in allowed_fieldnames(cfg, mode):
		return None
	meta = frappe.get_meta(doc.doctype)
	df = meta.get_field(field)
	return format_cell(doc.get(field), df, doc) if df else None


def doc_title(cfg, doc):
	field = cstr(cfg.get("title_field")).strip()
	if field and doc.get(field):
		return cstr(doc.get(field))
	return doc.name


# ------------------------------------------------------------------ creating business documents
@contextmanager
def system_context():
	"""Run a block as Administrator and switch back to the portal user afterwards.

	Business documents (orders, quotations) look up items, prices and taxes with
	permission checks that portal users do not pass. Everything the portal user sent
	is validated before this block is entered; the new document is still owned by them.
	"""
	user = frappe.session.user
	frappe.set_user("Administrator")
	try:
		yield user
	finally:
		frappe.set_user(user)


def set_portal_owner(doc, user):
	"""Record the portal user as owner of a document created inside system_context()."""
	frappe.db.set_value(doc.doctype, doc.name, {"owner": user, "modified_by": user}, update_modified=False)
	doc.owner = doc.modified_by = user
