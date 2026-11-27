"""Staff (desk) side: configuration helpers, account health, messaging from documents."""
import frappe
from frappe import _
from frappe.utils import cint, cstr, format_datetime, strip_html

from web_user_portal.portal import access, defaults
from web_user_portal.portal.access import CUSTOMER, SUPPLIER

MANAGER_ROLES = {"System Manager", "Web Portal Manager"}


def _require_manager():
	if not MANAGER_ROLES.intersection(frappe.get_roles()):
		raise frappe.PermissionError(_("Only a Web Portal Manager can do this."))


def _require_staff():
	if frappe.session.user == "Guest" or frappe.db.get_value("User", frappe.session.user, "user_type") != "System User":
		raise frappe.PermissionError


# ------------------------------------------------------------------ configuration
@frappe.whitelist()
def load_fields(document_type, customer=0, supplier=0):
	_require_manager()
	if not frappe.db.exists("DocType", document_type):
		frappe.throw(_("DocType {0} not found").format(document_type))
	return defaults.field_rows(document_type, customer=cint(customer), supplier=cint(supplier))


@frappe.whitelist()
def load_statuses(document_type):
	_require_manager()
	return defaults.status_rows(document_type)


@frappe.whitelist()
def suggest(document_type):
	"""Default settings for a document type (party fields, labels...)."""
	_require_manager()
	spec = dict(defaults.DOCS.get(document_type, {}))
	if not spec:
		meta = frappe.get_meta(document_type)
		for df in meta.fields:
			if df.fieldtype == "Link" and df.options == "Customer" and not spec.get("customer_field"):
				spec.update(customer_access=1, customer_field=df.fieldname)
			if df.fieldtype == "Link" and df.options == "Supplier" and not spec.get("supplier_field"):
				spec.update(supplier_access=1, supplier_field=df.fieldname)
		for f in ("posting_date", "transaction_date"):
			if meta.get_field(f):
				spec["date_field"] = f
				break
		if meta.get_field("grand_total"):
			spec["amount_field"] = "grand_total"
		if meta.get_field("workflow_state"):
			spec["status_field"] = "workflow_state"
	spec["print_format"] = defaults.default_print_format(document_type)
	return spec


@frappe.whitelist()
def document_matrix():
	_require_manager()
	rows = frappe.get_all(
		"Web Portal Document",
		fields=["name", "document_type", "enabled", "area", "customer_access", "supplier_access", "allow_print", "allow_messages", "menu_label_customer", "menu_label_supplier", "sort_order"],
		order_by="sort_order asc, document_type asc",
	)
	for r in rows:
		r.fields_customer = frappe.db.count("Web Portal Field", {"parent": r.name, "show_customer": 1})
		r.fields_supplier = frappe.db.count("Web Portal Field", {"parent": r.name, "show_supplier": 1})
	missing = [dt for dt in defaults.DOCS if frappe.db.exists("DocType", dt) and not frappe.db.exists("Web Portal Document", dt)]
	return {"rows": rows, "missing_defaults": missing}


@frappe.whitelist(methods=["POST"])
def set_access(document_type, field, value):
	_require_manager()
	if field not in ("enabled", "customer_access", "supplier_access", "allow_print", "allow_messages"):
		frappe.throw(_("Not allowed"))
	doc = frappe.get_doc("Web Portal Document", document_type)
	doc.set(field, 1 if cint(value) else 0)
	doc.save()
	return {"ok": 1}


@frappe.whitelist(methods=["POST"])
def add_default_documents():
	_require_manager()
	added = []
	for dt in defaults.DOCS:
		if frappe.db.exists("DocType", dt) and not frappe.db.exists("Web Portal Document", dt):
			defaults.create_document_config(dt)
			added.append(dt)
	defaults.create_roles()
	return added


# ------------------------------------------------------------------ account health / user sync
@frappe.whitelist()
def account_health():
	_require_manager()
	issues = []
	mapped = {r.user: r for r in frappe.get_all("Web Portal User", fields=["name", "user", "enabled", "customer", "supplier", "contact"])}
	website_users = frappe.get_all("User", filters={"user_type": "Website User", "enabled": 1, "name": ["not in", ["Guest"]]}, pluck="name")
	for u in website_users:
		if u not in mapped:
			issues.append({"level": "info", "user": u, "issue": _("Website user without portal access")})
	for r in mapped.values():
		ut = frappe.db.get_value("User", r.user, ["enabled", "user_type"], as_dict=True)
		if not ut:
			issues.append({"level": "error", "user": r.user, "issue": _("User no longer exists")})
			continue
		if ut.user_type != "Website User":
			issues.append({"level": "error", "user": r.user, "issue": _("User is a System User: portal access is blocked")})
		if not cint(ut.enabled):
			issues.append({"level": "warn", "user": r.user, "issue": _("User is disabled")})
		if not r.customer and not r.supplier:
			issues.append({"level": "error", "user": r.user, "issue": _("No Customer or Supplier linked")})
		if r.customer and cint(frappe.db.get_value("Customer", r.customer, "disabled")):
			issues.append({"level": "warn", "user": r.user, "issue": _("Customer {0} is disabled").format(r.customer)})
		if r.supplier and cint(frappe.db.get_value("Supplier", r.supplier, "disabled")):
			issues.append({"level": "warn", "user": r.user, "issue": _("Supplier {0} is disabled").format(r.supplier)})
		if not r.contact:
			issues.append({"level": "info", "user": r.user, "issue": _("No Contact linked (user cannot edit own phone number)")})
	# contacts with a user but linked to several customers / suppliers (ambiguous)
	for c in frappe.get_all("Contact", filters={"user": ["is", "set"]}, fields=["name", "user"]):
		links = frappe.get_all("Dynamic Link", filters={"parent": c.name, "parenttype": "Contact", "link_doctype": ["in", [CUSTOMER, SUPPLIER]]}, fields=["link_doctype", "link_name"])
		by_type = {}
		for l in links:
			by_type.setdefault(l.link_doctype, set()).add(l.link_name)
		for t, names in by_type.items():
			if len(names) > 1:
				issues.append({"level": "warn", "user": c.user, "issue": _("Contact {0} is linked to {1} {2}s: choose one in Web Portal User").format(c.name, len(names), _(t))})
		if not links and c.user in website_users:
			issues.append({"level": "info", "user": c.user, "issue": _("Contact {0} has no Customer or Supplier link").format(c.name)})
	return {"issues": issues, "users": len(mapped), "website_users": len(website_users)}


@frappe.whitelist(methods=["POST"])
def sync_from_contacts():
	"""Create Web Portal User records for website users whose Contact links exactly one Customer and/or Supplier."""
	_require_manager()
	created, skipped = [], []
	for c in frappe.get_all("Contact", filters={"user": ["is", "set"]}, fields=["name", "user"]):
		if frappe.db.exists("Web Portal User", {"user": c.user}):
			continue
		if frappe.db.get_value("User", c.user, "user_type") != "Website User":
			continue
		links = frappe.get_all("Dynamic Link", filters={"parent": c.name, "parenttype": "Contact", "link_doctype": ["in", [CUSTOMER, SUPPLIER]]}, fields=["link_doctype", "link_name"])
		customers = {l.link_name for l in links if l.link_doctype == CUSTOMER}
		suppliers = {l.link_name for l in links if l.link_doctype == SUPPLIER}
		if len(customers) > 1 or len(suppliers) > 1 or not (customers or suppliers):
			skipped.append(c.user)
			continue
		doc = frappe.new_doc("Web Portal User")
		doc.user = c.user
		doc.customer = next(iter(customers), None)
		doc.supplier = next(iter(suppliers), None)
		doc.contact = c.name
		doc.portal_role = "Account Owner" if frappe.db.exists("Web Portal Role", "Account Owner") else None
		doc.insert()
		created.append(c.user)
	return {"created": created, "skipped": skipped}


@frappe.whitelist(methods=["POST"])
def send_access_email(portal_user):
	"""Email the portal user a link to set a (new) password."""
	_require_manager()
	row = frappe.get_doc("Web Portal User", portal_user)
	if frappe.db.get_value("User", row.user, "user_type") != "Website User":
		frappe.throw(_("{0} is not a Website User.").format(row.user))
	user = frappe.get_doc("User", row.user)
	if not cint(user.enabled):
		frappe.throw(_("User {0} is disabled.").format(row.user))
	# the method name differs between versions
	send = getattr(user, "_reset_password", None) or getattr(user, "reset_password", None)
	if send:
		send(send_email=True)
	else:
		from frappe.core.doctype.user.user import reset_password

		reset_password(row.user)
		frappe.clear_messages()
	return {"ok": 1}


# ------------------------------------------------------------------ messaging from documents
def _parties_of(doc):
	cfg = access.get_configs().get(doc.doctype)
	if not cfg:
		return []
	from web_user_portal.portal.notify import _party_of

	out = []
	for mode in (CUSTOMER, SUPPLIER):
		for p in _party_of(doc, cfg, mode):
			out.append((mode, p))
	return out


@frappe.whitelist()
def doc_portal_info(doctype, name):
	"""Desk sidebar panel: is this document in the portal, who can see it, messages, supplier responses."""
	_require_staff()
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	cfg = access.get_configs().get(doctype)
	if not cfg:
		return {"enabled": 0}
	parties = []
	for mode, party in _parties_of(doc):
		field = "customer" if mode == CUSTOMER else "supplier"
		users = frappe.get_all("Web Portal User", filters={field: party, "enabled": 1}, fields=["user", "full_name"])
		status = access.map_status(cfg, doc, mode)
		parties.append({"mode": mode, "party": party, "users": users, "status": status["label"], "hidden": status["hidden"]})
	msgs = frappe.get_all(
		"Web Portal Message",
		filters={"reference_doctype": doctype, "reference_name": name},
		fields=["name", "sender_type", "sender_name", "message", "creation", "seen_by_party", "seen_by_staff", "to_user", "party"],
		order_by="creation asc",
		limit_page_length=200,
	)
	unread = [m.name for m in msgs if m.sender_type != "Staff" and not cint(m.seen_by_staff)]
	for n in unread:
		frappe.db.set_value("Web Portal Message", n, "seen_by_staff", 1, update_modified=False)
	po = None
	if doctype == "Purchase Order":
		from web_user_portal.portal.supplier import latest_response

		r = latest_response(name)
		if r:
			po = {"action": r.action, "expected": r.expected_delivery_date, "reason": r.reason, "remarks": r.remarks, "when": format_datetime(r.response_time), "by": frappe.utils.get_fullname(r.user)}
	return {
		"enabled": 1,
		"visible_customer": cint(cfg.get("customer_access")),
		"visible_supplier": cint(cfg.get("supplier_access")),
		"parties": parties,
		"messages": [
			{
				"from": m.sender_name or m.sender_type,
				"staff": 1 if m.sender_type == "Staff" else 0,
				"text": strip_html(cstr(m.message)),
				"when": format_datetime(m.creation, "dd MMM, HH:mm"),
				"seen": cint(m.seen_by_party) if m.sender_type == "Staff" else 1,
				"to": m.to_user or "",
			}
			for m in msgs
		],
		"po_response": po,
		"can_message": cint(cfg.get("allow_messages")) and cint(access.get_settings().allow_messages),
	}


@frappe.whitelist(methods=["POST"])
def staff_post(doctype, name, message, to_user=None, party=None):
	_require_staff()
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	parties = _parties_of(doc)
	if not parties:
		frappe.throw(_("This document is not linked to a customer or supplier in the portal."))
	if party:
		parties = [p for p in parties if p[1] == party] or parties[:1]
	mode, party = parties[0]
	message = cstr(message).strip()
	if not message:
		frappe.throw(_("Type a message."))
	if to_user:
		field = "customer" if mode == CUSTOMER else "supplier"
		if not frappe.db.exists("Web Portal User", {"user": to_user, field: party, "enabled": 1}):
			frappe.throw(_("{0} is not a portal user of {1}.").format(to_user, party))
	msg = frappe.get_doc(
		{
			"doctype": "Web Portal Message",
			"party_type": mode,
			"party": party,
			"reference_doctype": doctype,
			"reference_name": name,
			"sender_type": "Staff",
			"to_user": to_user or None,
			"message": message[:5000],
			"seen_by_staff": 1,
		}
	)
	msg.insert(ignore_permissions=True)
	return {"ok": 1, "name": msg.name}


def extend_bootinfo(bootinfo):
	"""Desk: which document types are in the portal (for the sidebar panel)."""
	try:
		if frappe.session.user == "Guest" or frappe.db.get_value("User", frappe.session.user, "user_type") != "System User":
			return
		configs = access.get_configs()
		bootinfo.web_user_portal = {
			"doctypes": sorted(configs.keys()),
			"is_manager": 1 if MANAGER_ROLES.intersection(frappe.get_roles()) else 0,
		}
	except Exception:
		pass


@frappe.whitelist()
def run_checks(user=None):
	"""Portal self-check for Web Portal Settings > Check Portal."""
	_require_manager()
	from web_user_portal.portal.diagnose import checks

	return checks(user)
