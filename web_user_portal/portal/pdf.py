"""Document and statement PDFs for the portal (no network access needed)."""
import frappe

from web_user_portal.portal.offline_pdf import html_to_pdf


def _print_html(doc, print_format=None, letter_head=None):
	"""Print HTML of a document the portal already verified as owned by the user.

	Portal users have no desk print permission, so the print view's own permission check
	is skipped here, only after web_user_portal.portal.access.get_owned_doc() has passed.
	"""
	kwargs = {
		"print_format": print_format or "Standard",
		"letterhead": letter_head or None,
		"no_letterhead": 0,
		"doc": doc,
	}
	frappe.flags.ignore_print_permissions = True
	try:
		return frappe.get_print(doc.doctype, doc.name, as_pdf=False, **kwargs)
	except frappe.PermissionError:
		# older versions without the ignore flag: render as Administrator, then switch back
		user = frappe.session.user
		frappe.set_user("Administrator")
		try:
			return frappe.get_print(doc.doctype, doc.name, as_pdf=False, **kwargs)
		finally:
			frappe.set_user(user)
	finally:
		frappe.flags.ignore_print_permissions = False


def render_document_pdf(doc, print_format=None, letter_head=None):
	try:
		html = _print_html(doc, print_format, letter_head)
	except TypeError:
		# very old get_print without doc= / letterhead= arguments
		frappe.flags.ignore_print_permissions = True
		try:
			html = frappe.get_print(doc.doctype, doc.name, print_format or "Standard", as_pdf=False)
		finally:
			frappe.flags.ignore_print_permissions = False
	return html_to_pdf(html)


def html_table_pdf(html, orientation="Portrait"):
	return html_to_pdf(
		html,
		{
			"orientation": orientation,
			"page-size": "A4",
			"margin-top": "10mm",
			"margin-bottom": "10mm",
			"margin-left": "8mm",
			"margin-right": "8mm",
		},
	)
