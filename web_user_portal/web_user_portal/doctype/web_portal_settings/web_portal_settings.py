import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

HEX = re.compile(r"^#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?$")


class WebPortalSettings(Document):
	def validate(self):
		for field, default in (("primary_color", "#2563eb"), ("secondary_color", "#0ea5e9")):
			if self.get(field) and not HEX.match(self.get(field)):
				frappe.throw(_("{0} must be a colour like #2563eb").format(_(self.meta.get_label(field))))
			if not self.get(field):
				self.set(field, default)
		self.max_file_size_mb = min(max(cint(self.max_file_size_mb) or 5, 1), 50)
		self.min_delivery_days = max(cint(self.min_delivery_days), 0)
		self.order_as_draft = 1  # portal orders are always reviewed by staff
		if not self.company:
			self.company = frappe.defaults.get_global_default("company")
		for field in ("logo", "favicon"):
			if (self.get(field) or "").startswith("/private/"):
				self.set(field, self._make_public(self.get(field)))

	def _make_public(self, url):
		name = frappe.db.get_value("File", {"file_url": url}, "name")
		if not name:
			return url
		f = frappe.get_doc("File", name)
		f.is_private = 0
		f.save(ignore_permissions=True)
		return f.file_url

	def on_update(self):
		from web_user_portal.portal.access import clear_config_cache

		clear_config_cache()
