import frappe
from frappe.model.document import Document


class WebPortalRole(Document):
	def on_trash(self):
		if frappe.db.exists("Web Portal User", {"portal_role": self.name}):
			frappe.throw(frappe._("This role is still given to portal users."))
