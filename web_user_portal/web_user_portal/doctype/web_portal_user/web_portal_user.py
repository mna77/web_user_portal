import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


class WebPortalUser(Document):
	def validate(self):
		user = frappe.db.get_value("User", self.user, ["user_type", "enabled"], as_dict=True)
		if not user:
			frappe.throw(_("User {0} not found.").format(self.user))
		if user.user_type != "Website User":
			frappe.throw(
				_("{0} is a System User. The portal is only for Website Users (customers and suppliers). Change the User Type to Website User first.").format(self.user)
			)
		if not self.customer and not self.supplier:
			frappe.throw(_("Link a Customer, a Supplier, or both."))
		if self.contact:
			links = frappe.get_all(
				"Dynamic Link",
				filters={"parent": self.contact, "parenttype": "Contact"},
				fields=["link_doctype", "link_name"],
			)
			linked = {(l.link_doctype, l.link_name) for l in links}
			ok = (self.customer and ("Customer", self.customer) in linked) or (self.supplier and ("Supplier", self.supplier) in linked)
			if not ok:
				frappe.throw(_("Contact {0} is not linked to {1}.").format(self.contact, self.customer or self.supplier))
		if not self.portal_role and frappe.db.exists("Web Portal Role", "Account Owner"):
			self.portal_role = "Account Owner"
		if self.customer and cint(frappe.db.get_value("Customer", self.customer, "disabled")):
			frappe.msgprint(_("Customer {0} is disabled: this user cannot use the customer portal.").format(self.customer), alert=True, indicator="orange")
		if self.supplier and cint(frappe.db.get_value("Supplier", self.supplier, "disabled")):
			frappe.msgprint(_("Supplier {0} is disabled: this user cannot use the supplier portal.").format(self.supplier), alert=True, indicator="orange")
