"""Messages between staff and customers / suppliers.

These are separate from internal comments: internal notes on documents are never
shown in the portal. Only Web Portal Message records are.
"""
import os
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import cint, cstr, format_datetime, formatdate, now_datetime, strip_html

from web_user_portal.portal import access, audit, notify
from web_user_portal.portal.access import CUSTOMER

MSG = "Web Portal Message"


def thread_key(doctype=None, name=None):
	if doctype and name:
		return f"{access.slug(doctype)}~{name}"
	return "general"


def parse_thread(thread):
	thread = cstr(thread).strip()
	if not thread or thread == "general":
		return None, None
	slug, sep, name = thread.partition("~")
	if not sep:
		access.not_found()
	doctype = access.doctype_from_slug(slug)
	if not doctype:
		access.not_found()
	return doctype, name


def _visible_filter(account, mode, party):
	"""Messages of this account that this user may read."""
	return {"party_type": mode, "party": party}


def _can_read(msg, account):
	return not msg.to_user or msg.to_user == account.user or msg.sender == account.user


def _require_messages(account):
	if not cint(access.get_settings().allow_messages):
		access.deny(_("Messages are switched off."))


# ------------------------------------------------------------------ threads
def threads(as_party=None):
	account, mode, party = access.require_mode(as_party)
	_require_messages(account)
	rows = frappe.get_all(
		MSG,
		filters=_visible_filter(account, mode, party),
		fields=["name", "reference_doctype", "reference_name", "message", "sender_type", "sender_name", "sender", "to_user", "seen_by_party", "creation"],
		order_by="creation desc",
		limit_page_length=1000,
	)
	groups = {}
	for r in rows:
		if not _can_read(r, account):
			continue
		key = thread_key(r.reference_doctype, r.reference_name)
		g = groups.get(key)
		if not g:
			g = groups[key] = {"thread": key, "doctype": r.reference_doctype or "", "name": r.reference_name or "", "last": r, "unread": 0, "count": 0}
		g["count"] += 1
		if r.sender_type == "Staff" and not cint(r.seen_by_party):
			g["unread"] += 1

	out = []
	for key, g in groups.items():
		label = _("General")
		if g["doctype"]:
			try:
				cfg = access.get_config(g["doctype"], mode, account)
				menu = (cfg.get("menu_label_customer") if mode == CUSTOMER else cfg.get("menu_label_supplier")) or g["doctype"]
				label = f"{_(menu)} {g['name']}"
			except access.PortalAccessError:
				continue
		last = g["last"]
		out.append(
			{
				"thread": key,
				"title": label if g["doctype"] else _("General conversation"),
				"doctype": g["doctype"],
				"name": g["name"],
				"slug": access.slug(g["doctype"]) if g["doctype"] else "",
				"last_message": strip_html(cstr(last.message))[:140],
				"last_from": _("You") if last.sender == account.user else (last.sender_name or ""),
				"when": format_datetime(last.creation, "dd MMM, HH:mm"),
				"unread": g["unread"],
				"count": g["count"],
			}
		)
	if "general" not in groups:
		out.append({"thread": "general", "title": _("General conversation"), "doctype": "", "name": "", "slug": "", "last_message": "", "last_from": "", "when": "", "unread": 0, "count": 0})
	return out


def unread_count(account, mode, party):
	if not cint(access.get_settings().allow_messages):
		return 0
	rows = frappe.get_all(
		MSG,
		filters={"party_type": mode, "party": party, "sender_type": "Staff", "seen_by_party": 0},
		fields=["to_user", "sender"],
		limit_page_length=500,
	)
	return sum(1 for r in rows if not r.to_user or r.to_user == account.user)


def get_thread(thread, as_party=None):
	account, mode, party = access.require_mode(as_party)
	_require_messages(account)
	doctype, name = parse_thread(thread)
	header = {"thread": thread_key(doctype, name), "title": _("General conversation"), "doctype": "", "name": "", "slug": ""}
	filters = {"party_type": mode, "party": party}
	if doctype:
		doc, cfg, *_r = access.get_owned_doc(doctype, name, mode, need="allow_messages")
		header.update({"title": f"{_(doctype)} {name}", "doctype": doctype, "name": name, "slug": cfg["slug"]})
		filters.update({"reference_doctype": doctype, "reference_name": name})
	else:
		filters["reference_name"] = ["is", "not set"]
	rows = frappe.get_all(
		MSG,
		filters=filters,
		fields=["name", "message", "sender_type", "sender_name", "sender", "to_user", "creation", "seen_by_party", "seen_by_staff"],
		order_by="creation asc",
		limit_page_length=500,
	)
	rows = [r for r in rows if _can_read(r, account)]
	files = {}
	if rows:
		for f in frappe.get_all(
			"File",
			filters={"attached_to_doctype": MSG, "attached_to_name": ["in", [r.name for r in rows]], "is_folder": 0},
			fields=["name", "file_name", "file_size", "attached_to_name"],
		):
			files.setdefault(f.attached_to_name, []).append({"id": f.name, "file_name": f.file_name, "size": cint(f.file_size)})
	# mark staff messages as read
	unread = [r.name for r in rows if r.sender_type == "Staff" and not cint(r.seen_by_party)]
	for n in unread:
		frappe.db.set_value(MSG, n, "seen_by_party", 1, update_modified=False)
	return {
		**header,
		"can_post": cint(account.caps.can_message),
		"can_upload": cint(account.caps.can_message) and cint(access.get_settings().allow_file_upload),
		"messages": [
			{
				"id": r.name,
				"mine": 1 if r.sender == account.user else 0,
				"from_staff": 1 if r.sender_type == "Staff" else 0,
				"sender": _("You") if r.sender == account.user else (r.sender_name or _("Team")),
				"text": cstr(r.message),
				"when": format_datetime(r.creation, "dd MMM yyyy, HH:mm"),
				"private": 1 if r.to_user else 0,
				"seen": cint(r.seen_by_staff) if r.sender == account.user else 1,
				"files": files.get(r.name, []),
			}
			for r in rows
		],
	}


# ------------------------------------------------------------------ post (portal side)
def _check_upload(filename, content):
	settings = access.get_settings()
	if not cint(settings.allow_file_upload):
		access.deny(_("File upload is switched off."))
	max_mb = cint(settings.max_file_size_mb) or 5
	if len(content) > max_mb * 1024 * 1024:
		frappe.throw(_("The file is larger than {0} MB.").format(max_mb), title=_("File Too Large"))
	allowed = [e.strip().lower().lstrip(".") for e in cstr(settings.allowed_file_types).split(",") if e.strip()]
	ext = os.path.splitext(cstr(filename))[1].lower().lstrip(".")
	if allowed and ext not in allowed:
		frappe.throw(_("Files of type .{0} are not allowed. Allowed: {1}").format(ext or "?", ", ".join(allowed)), title=_("File Type"))


def post_message(thread, message, as_party=None):
	account, mode, party = access.require_mode(as_party)
	_require_messages(account)
	access.require_cap(account, "can_message")
	doctype, name = parse_thread(thread)
	if doctype:
		access.get_owned_doc(doctype, name, mode, need="allow_messages")

	message = cstr(message).strip()
	upload = None
	files = getattr(frappe.request, "files", None) if getattr(frappe, "request", None) else None
	if files and files.get("file"):
		f = files.get("file")
		content = f.stream.read()
		if content:
			_check_upload(f.filename, content)
			upload = (os.path.basename(cstr(f.filename)) or "file", content)
	if not message and not upload:
		frappe.throw(_("Type a message or choose a file."))
	if len(message) > 5000:
		frappe.throw(_("The message is too long (max 5000 characters)."))

	msg = frappe.get_doc(
		{
			"doctype": MSG,
			"party_type": mode,
			"party": party,
			"reference_doctype": doctype,
			"reference_name": name,
			"sender_type": mode,
			"message": message or _("(file)"),
			"seen_by_party": 1,
		}
	)
	msg.flags.ignore_permissions = True
	msg.insert(ignore_permissions=True)
	if upload:
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": upload[0],
				"content": upload[1],
				"is_private": 1,
				"attached_to_doctype": MSG,
				"attached_to_name": msg.name,
			}
		)
		file_doc.insert(ignore_permissions=True)
		frappe.db.set_value(MSG, msg.name, "attachment", file_doc.file_url, update_modified=False)
		audit.log("File Uploaded", doctype, name, upload[0])
	audit.log("Message Sent", doctype, name)
	return {"ok": 1, "thread": thread_key(doctype, name)}


# ------------------------------------------------------------------ notifications on new messages
def after_message_insert(msg):
	"""Called by Web Portal Message.after_insert, for messages from staff and from the portal."""
	try:
		cfg = access.get_configs().get(msg.reference_doctype) if msg.reference_doctype else None
		link = "/portal/messages/" + quote(thread_key(msg.reference_doctype, msg.reference_name), safe="~")
		settings = access.get_settings()
		if msg.sender_type == "Staff":
			users = notify.portal_users(
				msg.party_type,
				msg.party,
				area=cfg.get("area") if cfg else None,
				only_user=msg.to_user or None,
			)
			if users:
				company = settings.portal_name or _("our team")
				subject = (
					_("New message about {0} {1}").format(_(msg.reference_doctype), msg.reference_name)
					if msg.reference_doctype
					else _("New message from {0}").format(company)
				)
				notify.to_portal(users, subject, strip_html(cstr(msg.message))[:500], "Message", msg.reference_doctype, msg.reference_name, link)
		else:
			extra = []
			if msg.reference_doctype and msg.reference_name and frappe.db.exists(msg.reference_doctype, msg.reference_name):
				extra = notify.doc_staff(frappe.get_doc(msg.reference_doctype, msg.reference_name))
			role = settings.message_notification_role
			if msg.reference_doctype in ("Purchase Order", "Request for Quotation", "Supplier Quotation", "Purchase Receipt", "Purchase Invoice"):
				role = settings.purchase_notification_role or role
			staff = notify.staff_users(role, extra)
			party_name = msg.party
			subject = (
				_("{0} wrote about {1} {2}").format(party_name, _(msg.reference_doctype), msg.reference_name)
				if msg.reference_doctype
				else _("{0} sent a message").format(party_name)
			)
			notify.to_staff(staff, subject, msg.reference_doctype or "Web Portal Message", msg.reference_name or msg.name, cstr(msg.message)[:500])
	except Exception:
		frappe.log_error(title="Web User Portal: message notification")
