"""Isolation tests: a portal user of one customer must never reach another customer's records.

Run with:  bench --site <site> run-tests --app web_user_portal
"""
import frappe
from frappe.tests.utils import FrappeTestCase

from web_user_portal.portal import access, documents
from web_user_portal.portal.access import PortalAccessError


def _customer(name):
	if not frappe.db.exists("Customer", name):
		frappe.get_doc({"doctype": "Customer", "customer_name": name, "customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}) or "All Customer Groups", "territory": frappe.db.get_value("Territory", {"is_group": 0}) or "All Territories"}).insert(ignore_permissions=True)
	return name


def _portal_user(email, customer):
	if not frappe.db.exists("User", email):
		frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "user_type": "Website User", "send_welcome_email": 0}).insert(ignore_permissions=True)
	if not frappe.db.exists("Web Portal User", email):
		frappe.get_doc({"doctype": "Web Portal User", "user": email, "customer": customer, "enabled": 1}).insert(ignore_permissions=True)
	return email


def _sales_order(customer):
	"""A submitted Sales Order built from this site's own company and a test item."""
	from frappe.utils import add_days, nowdate

	company = frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name")
	code = "_WUP Test Item"
	if not frappe.db.exists("Item", code):
		frappe.get_doc({"doctype": "Item", "item_code": code, "item_name": code, "item_group": frappe.db.get_value("Item Group", {"is_group": 0}) or "All Item Groups", "stock_uom": frappe.db.get_value("UOM", "Nos") or frappe.db.get_value("UOM", {}), "is_stock_item": 0, "is_sales_item": 1}).insert(ignore_permissions=True)
	so = frappe.get_doc({
		"doctype": "Sales Order",
		"customer": customer,
		"company": company,
		"transaction_date": nowdate(),
		"delivery_date": add_days(nowdate(), 7),
		"items": [{"item_code": code, "qty": 1, "rate": 100, "delivery_date": add_days(nowdate(), 7)}],
	})
	so.insert(ignore_permissions=True)
	so.submit()
	return so.name


def _reset_request_cache():
	frappe.local.wup_accounts = {}


class TestPortalIsolation(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		from web_user_portal.portal import defaults

		defaults.create_all()
		settings = frappe.get_single("Web Portal Settings")
		settings.enable_customer_portal = 1
		settings.save()
		access.clear_config_cache()
		cls.cust_a = _customer("_WUP Test Customer A")
		cls.cust_b = _customer("_WUP Test Customer B")
		cls.user_a = _portal_user("wup_a@example.com", cls.cust_a)
		cls.user_b = _portal_user("wup_b@example.com", cls.cust_b)
		cls.so_a = _sales_order(cls.cust_a)
		cls.so_b = _sales_order(cls.cust_b)

	def tearDown(self):
		frappe.set_user("Administrator")
		_reset_request_cache()

	def as_user(self, user):
		frappe.set_user(user)
		_reset_request_cache()

	def test_account_resolves_to_own_customer(self):
		self.as_user(self.user_a)
		account = access.get_account()
		self.assertEqual(account.customer, self.cust_a)

	def test_own_document_is_readable(self):
		self.as_user(self.user_a)
		doc, *_ = access.get_owned_doc("Sales Order", self.so_a, "Customer")
		self.assertEqual(doc.name, self.so_a)

	def test_other_customers_document_is_blocked(self):
		self.as_user(self.user_a)
		with self.assertRaises(PortalAccessError):
			access.get_owned_doc("Sales Order", self.so_b, "Customer")

	def test_missing_and_forbidden_look_the_same(self):
		self.as_user(self.user_a)
		messages = []
		for name in (self.so_b, "SO-DOES-NOT-EXIST-0000"):
			try:
				access.get_owned_doc("Sales Order", name, "Customer")
			except PortalAccessError as e:
				messages.append(str(e))
		self.assertEqual(len(messages), 2)
		self.assertEqual(messages[0], messages[1])

	def test_list_only_contains_own_documents(self):
		self.as_user(self.user_a)
		result = documents.list_documents("Sales Order", as_party="Customer", page_length=500)
		names = {r["name"] for r in result["rows"]}
		self.assertIn(self.so_a, names)
		self.assertNotIn(self.so_b, names)

	def test_system_user_has_no_portal_account(self):
		frappe.set_user("Administrator")
		_reset_request_cache()
		self.assertFalse(access.get_account())

	def test_disabled_mapping_blocks_access(self):
		frappe.db.set_value("Web Portal User", self.user_b, "enabled", 0)
		try:
			self.as_user(self.user_b)
			self.assertFalse(access.get_account())
		finally:
			frappe.set_user("Administrator")
			frappe.db.set_value("Web Portal User", self.user_b, "enabled", 1)
