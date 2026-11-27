import frappe
from frappe import _
from frappe.model.document import Document


class WebPortalMessage(Document):
	def before_insert(self):
		self.sender = frappe.session.user
		self.sender_name = frappe.utils.get_fullname(frappe.session.user)
		user_type = frappe.db.get_value("User", frappe.session.user, "user_type")
		if user_type == "System User":
			self.sender_type = "Staff"
			self.seen_by_staff = 1
		elif self.sender_type == "Staff":
			# only staff can write as staff
			self.sender_type = self.party_type

	def validate(self):
		if not frappe.db.exists(self.party_type, self.party):
			frappe.throw(_("{0} {1} not found.").format(_(self.party_type), self.party))
		if self.reference_doctype and self.reference_name and not frappe.db.exists(self.reference_doctype, self.reference_name):
			frappe.throw(_("{0} {1} not found.").format(_(self.reference_doctype), self.reference_name))
		if self.to_user:
			field = "customer" if self.party_type == "Customer" else "supplier"
			if not frappe.db.exists("Web Portal User", {"user": self.to_user, field: self.party}):
				frappe.throw(_("{0} is not a portal user of {1}.").format(self.to_user, self.party))

	def after_insert(self):
		from web_user_portal.portal.messages import after_message_insert

		after_message_insert(self)
