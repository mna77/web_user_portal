"""Portal API. Every method goes through web_user_portal.portal.access first.

Methods are called from /portal as /api/method/web_user_portal.portal.api.<name>.
Nothing here trusts a Customer, Supplier, owner or permission sent by the browser.
"""
import frappe
from frappe import _
from frappe.utils import cint, cstr

from web_user_portal.portal import access, boot, catalog, dashboard, documents, ledger, messages, profile, supplier


def _doctype(value):
	dt = access.doctype_from_slug(cstr(value))
	if not dt:
		access.not_found()
	return dt


# ------------------------------------------------------------------ session
@frappe.whitelist(allow_guest=True)
def session_info():
	return boot.build_boot()


@frappe.whitelist(allow_guest=True, methods=["POST"])
def forgot_password(email):
	"""Always answers the same way, so it cannot be used to find out who has an account."""
	settings = access.get_settings()
	if not cint(settings.allow_password_reset):
		access.deny()
	email = cstr(email).strip()
	try:
		user = frappe.db.get_value("User", {"name": email, "enabled": 1, "user_type": "Website User"})
		if user and frappe.db.exists("Web Portal User", {"user": user, "enabled": 1}):
			from frappe.core.doctype.user.user import reset_password

			reset_password(user)
	except Exception:
		frappe.clear_last_message()
		frappe.log_error(title="Web User Portal: password reset")
	frappe.clear_messages()
	return {"ok": 1, "message": _("If this email has portal access, a reset link has been sent to it.")}


@frappe.whitelist()
def counters(as_party=None):
	account, mode, party = access.require_mode(as_party)
	return {
		"notifications": profile.unread_notifications(account),
		"messages": messages.unread_count(account, mode, party),
	}


# ------------------------------------------------------------------ dashboard / documents
@frappe.whitelist()
def get_dashboard(as_party=None):
	return dashboard.get_dashboard(as_party)


@frappe.whitelist()
def doc_list(doctype, as_party=None, search=None, status=None, from_date=None, to_date=None, start=0, page_length=20, sort="desc"):
	return documents.list_documents(_doctype(doctype), as_party, search, status, from_date, to_date, start, page_length, sort)


@frappe.whitelist()
def export_list(doctype, as_party=None, search=None, status=None, from_date=None, to_date=None):
	return documents.export_list(_doctype(doctype), as_party, search, status, from_date, to_date)


@frappe.whitelist()
def get_doc(doctype, name, as_party=None):
	return documents.get_document(_doctype(doctype), name, as_party)


@frappe.whitelist()
def doc_pdf(doctype, name, as_party=None, download=0):
	return documents.document_pdf(_doctype(doctype), name, as_party, download)


@frappe.whitelist()
def download_file(file_id):
	return documents.download_file(file_id)


@frappe.whitelist()
def search(q, as_party=None):
	return documents.search(q, as_party)


# ------------------------------------------------------------------ ledger
@frappe.whitelist()
def get_ledger(as_party=None, company=None, from_date=None, to_date=None, voucher_type=None, search=None):
	data = ledger.get_ledger(as_party, company, from_date, to_date, voucher_type, search)
	data.pop("_raw", None)
	return data


@frappe.whitelist()
def statement(as_party=None, company=None, from_date=None, to_date=None, file_format="PDF"):
	return ledger.statement_file(as_party, company, from_date, to_date, file_format)


# ------------------------------------------------------------------ catalogue / orders
@frappe.whitelist()
def get_catalog(search=None, item_group=None, start=0, page_length=24):
	return catalog.get_catalog(search, item_group, start, page_length)


@frappe.whitelist()
def catalog_groups():
	return catalog.item_groups()


@frappe.whitelist()
def recent_items():
	return catalog.recent_items()


@frappe.whitelist()
def cart_items(codes):
	codes = frappe.parse_json(codes) if isinstance(codes, str) else (codes or [])
	codes = [cstr(c) for c in codes][:200]
	return catalog.get_catalog(codes=codes, page_length=max(1, len(codes)))["items"] if codes else []


@frappe.whitelist()
def checkout_info():
	return catalog.checkout_info()


@frappe.whitelist(methods=["POST"])
def place_order(items, delivery_date=None, address=None, remarks=None, po_no=None):
	return catalog.place_order(items, delivery_date, address, remarks, po_no)


# ------------------------------------------------------------------ supplier
@frappe.whitelist(methods=["POST"])
def respond_po(name, action, reason=None, expected_delivery_date=None, remarks=None):
	return supplier.respond_po(name, action, reason, expected_delivery_date, remarks)


@frappe.whitelist(methods=["POST"])
def submit_quotation(rfq, rates, valid_till=None, remarks=None):
	return supplier.submit_quotation(rfq, rates, valid_till, remarks)


# ------------------------------------------------------------------ messages
@frappe.whitelist()
def get_threads(as_party=None):
	return messages.threads(as_party)


@frappe.whitelist()
def get_thread(thread, as_party=None):
	return messages.get_thread(thread, as_party)


@frappe.whitelist(methods=["POST"])
def post_message(thread, message=None, as_party=None):
	return messages.post_message(thread, message, as_party)


# ------------------------------------------------------------------ profile / notifications
@frappe.whitelist()
def get_profile(as_party=None):
	return profile.get_profile(as_party)


@frappe.whitelist(methods=["POST"])
def update_contact(first_name=None, last_name=None, mobile_no=None, phone=None):
	return profile.update_contact(first_name, last_name, mobile_no, phone)


@frappe.whitelist(methods=["POST"])
def change_password(old_password, new_password):
	return profile.change_password(old_password, new_password)


@frappe.whitelist()
def get_notifications():
	return profile.notifications()


@frappe.whitelist(methods=["POST"])
def mark_notifications(names=None, all=0):
	return profile.mark_notifications(names, all)
