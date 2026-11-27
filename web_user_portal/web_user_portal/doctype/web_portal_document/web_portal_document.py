import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr

BLOCKED = {"User", "Has Role", "File", "Contact", "Address", "Communication", "Comment", "Version", "Error Log", "Activity Log", "Access Log", "DocType", "Role"}


class WebPortalDocument(Document):
	def validate(self):
		meta = frappe.get_meta(self.document_type)
		if self.document_type in BLOCKED or self.document_type.startswith("Web Portal "):
			frappe.throw(_("{0} cannot be shown in the portal.").format(self.document_type))
		if meta.istable or meta.issingle:
			frappe.throw(_("Only normal documents can be shown in the portal (not tables or settings)."))
		if not cint(self.customer_access) and not cint(self.supplier_access) and cint(self.enabled):
			frappe.msgprint(_("This document is not visible to customers or suppliers yet."), indicator="orange", alert=True)
		for side, party in (("customer", "Customer"), ("supplier", "Supplier")):
			if cint(self.get(side + "_access")):
				self._check_party_field(meta, side, party)
		for f in ("date_field", "amount_field", "title_field", "status_field"):
			value = cstr(self.get(f)).strip()
			if value and not meta.get_field(value):
				frappe.throw(_("{0}: field '{1}' does not exist in {2}.").format(_(self.meta.get_label(f)), value, self.document_type))
		if self.print_format and self.print_format != "Standard":
			pf_dt = frappe.db.get_value("Print Format", self.print_format, "doc_type")
			if pf_dt and pf_dt != self.document_type:
				frappe.throw(_("Print Format {0} is for {1}, not {2}.").format(self.print_format, pf_dt, self.document_type))
		self._check_fields(meta)
		if not self.sort_order:
			self.sort_order = 50

	def _check_party_field(self, meta, side, party):
		field = cstr(self.get(side + "_field")).strip()
		child = cstr(self.get(side + "_child_table")).strip()
		if not field:
			frappe.throw(_("Enter the {0} Field (the field that holds the {0}).").format(_(party)))
		target_meta = meta
		if child:
			tdf = meta.get_field(child)
			if not tdf or tdf.fieldtype not in ("Table", "Table MultiSelect"):
				frappe.throw(_("{0} is not a table in {1}.").format(child, self.document_type))
			target_meta = frappe.get_meta(tdf.options)
		df = target_meta.get_field(field)
		if not df:
			frappe.throw(_("Field '{0}' does not exist in {1}.").format(field, target_meta.name))
		if df.fieldtype == "Link" and df.options != party:
			frappe.throw(_("Field '{0}' links to {1}, not {2}.").format(field, df.options, party))
		if df.fieldtype not in ("Link", "Dynamic Link", "Data"):
			frappe.throw(_("Field '{0}' cannot hold a {1}.").format(field, party))
		type_field = cstr(self.get(side + "_type_field")).strip()
		if df.fieldtype == "Dynamic Link" and not type_field:
			frappe.throw(_("'{0}' is a Dynamic Link: also enter its Party Type Field (e.g. {1}).").format(field, df.options))
		if type_field and not target_meta.get_field(type_field):
			frappe.throw(_("Field '{0}' does not exist in {1}.").format(type_field, target_meta.name))

	def _check_fields(self, meta):
		seen = set()
		for row in self.fields:
			key = (row.table_field or "", row.fieldname)
			if key in seen:
				frappe.throw(_("Field {0} is listed twice.").format(row.fieldname))
			seen.add(key)
			target = meta
			if row.table_field:
				tdf = meta.get_field(row.table_field)
				if not tdf or not tdf.options:
					frappe.throw(_("Row {0}: table {1} does not exist.").format(row.idx, row.table_field))
				target = frappe.get_meta(tdf.options)
			df = target.get_field(row.fieldname)
			if not df:
				frappe.throw(_("Row {0}: field {1} does not exist in {2}.").format(row.idx, row.fieldname, target.name))
			row.fieldtype = df.fieldtype
			if not row.label:
				row.label = df.label
			if df.fieldtype in ("Password",):
				row.show_customer = row.show_supplier = 0

	def on_update(self):
		from web_user_portal.portal.access import clear_config_cache

		clear_config_cache()

	def on_trash(self):
		from web_user_portal.portal.access import clear_config_cache

		clear_config_cache()
