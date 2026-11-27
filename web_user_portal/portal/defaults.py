"""Default configuration: document types, field visibility, status labels, portal roles."""
import re

import frappe
from frappe.utils import cint, cstr

LAYOUT = {"Section Break", "Column Break", "Tab Break", "HTML", "Button", "Fold", "Heading", "Image"}
SHOWABLE = {
	"Data", "Link", "Dynamic Link", "Select", "Date", "Datetime", "Time", "Currency", "Float", "Int", "Percent",
	"Small Text", "Text", "Long Text", "Text Editor", "Check", "Read Only", "Duration", "Phone", "Table",
}
# never shown by default (internal / technical)
INTERNAL = re.compile(
	r"(cost|margin|valuation|incentive|commission|internal|naming_series|amended_from|letter_head|print|"
	r"ignore_|scan_barcode|set_warehouse|set_from_warehouse|project|account|against|base_|plc_|conversion_rate|"
	r"price_list|pricing_rule|is_internal|inter_company|represents_company|tc_name|terms|sales_team|sales_partner|"
	r"loyalty|auto_repeat|campaign|source|utm_|budget|rejected_warehouse|_html|^__|status_section|^title$|^owner$|"
	r"apply_discount_on|additional_discount_account|disable_rounded_total|in_words|select_print|language|"
	r"group_same_items|cost_center|warehouse|batch|serial|bom|expense|income|asset|tax_category|taxes_and_charges$|"
	r"other_charges_calculation|payment_schedule|payment_terms_template|update_stock|is_pos|pos_profile|"
	r"commission_rate|total_commission|stock_|actual_qty|projected_qty|ordered_qty|reserved|valuation_rate|"
	r"incoming_rate|gross_profit|item_tax_template|item_tax_rate|weight_per_unit|weight_uom|total_weight|"
	r"customer_address|supplier_address|company_address|dispatch_address_name|shipping_address_name|contact_person|"
	r"territory|customer_group|supplier_group|named_place|incoterm|is_return|return_against|debit_to|credit_to|"
	r"party_account|paid_from|paid_to|bank|clearance|reference_no|unallocated|difference_amount|write_off|"
	r"received_amount|source_exchange|target_exchange|mode_of_payment)"
)

# (fieldname, in_list) visible by default for both sides where the doc applies
KNOWN = {
	"Quotation": {
		"parent": [("transaction_date", 1), ("valid_till", 1), ("customer_name", 0), ("currency", 0), ("total_qty", 0), ("net_total", 0), ("total_taxes_and_charges", 0), ("discount_amount", 0), ("grand_total", 1), ("rounded_total", 0), ("items", 0), ("taxes", 0)],
		"items": ["item_code", "item_name", "description", "qty", "uom", "rate", "amount", "delivery_date"],
		"taxes": ["description", "rate", "tax_amount"],
	},
	"Sales Order": {
		"parent": [("transaction_date", 1), ("delivery_date", 1), ("po_no", 1), ("customer_name", 0), ("currency", 0), ("total_qty", 0), ("net_total", 0), ("total_taxes_and_charges", 0), ("discount_amount", 0), ("grand_total", 1), ("rounded_total", 0), ("advance_paid", 0), ("per_delivered", 0), ("per_billed", 0), ("shipping_address", 0), ("items", 0), ("taxes", 0)],
		"items": ["item_code", "item_name", "description", "qty", "uom", "rate", "amount", "delivery_date", "delivered_qty"],
		"taxes": ["description", "rate", "tax_amount"],
	},
	"Delivery Note": {
		"parent": [("posting_date", 1), ("po_no", 1), ("customer_name", 0), ("lr_no", 1), ("lr_date", 0), ("transporter_name", 0), ("vehicle_no", 0), ("total_qty", 1), ("shipping_address", 0), ("items", 0)],
		"items": ["item_code", "item_name", "description", "qty", "uom", "against_sales_order"],
	},
	"Sales Invoice": {
		"parent": [("posting_date", 1), ("due_date", 1), ("po_no", 0), ("customer_name", 0), ("currency", 0), ("total_qty", 0), ("net_total", 0), ("total_taxes_and_charges", 0), ("discount_amount", 0), ("grand_total", 1), ("rounded_total", 0), ("outstanding_amount", 1), ("items", 0), ("taxes", 0)],
		"items": ["item_code", "item_name", "description", "qty", "uom", "rate", "amount", "sales_order", "delivery_note"],
		"taxes": ["description", "rate", "tax_amount"],
	},
	"Payment Entry": {
		"parent": [("posting_date", 1), ("payment_type", 0), ("party_name", 0), ("paid_amount", 1), ("received_amount", 0), ("mode_of_payment", 1), ("reference_no", 1), ("reference_date", 0), ("references", 0)],
		"references": ["reference_doctype", "reference_name", "allocated_amount"],
	},
	"Purchase Order": {
		"parent": [("transaction_date", 1), ("schedule_date", 1), ("supplier_name", 0), ("currency", 0), ("total_qty", 0), ("net_total", 0), ("total_taxes_and_charges", 0), ("discount_amount", 0), ("grand_total", 1), ("rounded_total", 0), ("per_received", 0), ("per_billed", 0), ("shipping_address_display", 0), ("items", 0), ("taxes", 0)],
		"items": ["item_code", "item_name", "description", "qty", "uom", "rate", "amount", "schedule_date", "received_qty"],
		"taxes": ["description", "rate", "tax_amount"],
	},
	"Purchase Receipt": {
		"parent": [("posting_date", 1), ("supplier_delivery_note", 1), ("supplier_name", 0), ("total_qty", 1), ("items", 0)],
		"items": ["item_code", "item_name", "qty", "received_qty", "rejected_qty", "uom", "purchase_order"],
	},
	"Purchase Invoice": {
		"parent": [("posting_date", 1), ("due_date", 1), ("bill_no", 1), ("bill_date", 0), ("supplier_name", 0), ("currency", 0), ("net_total", 0), ("total_taxes_and_charges", 0), ("grand_total", 1), ("rounded_total", 0), ("outstanding_amount", 1), ("items", 0), ("taxes", 0)],
		"items": ["item_code", "item_name", "qty", "uom", "rate", "amount", "purchase_order", "purchase_receipt"],
		"taxes": ["description", "rate", "tax_amount"],
	},
	"Request for Quotation": {
		"parent": [("transaction_date", 1), ("schedule_date", 1), ("message_for_supplier", 0), ("items", 0)],
		"items": ["item_code", "item_name", "description", "qty", "uom", "schedule_date"],
	},
	"Supplier Quotation": {
		"parent": [("transaction_date", 1), ("valid_till", 1), ("currency", 0), ("net_total", 0), ("total_taxes_and_charges", 0), ("grand_total", 1), ("items", 0)],
		"items": ["item_code", "item_name", "qty", "uom", "rate", "amount", "request_for_quotation"],
	},
}

DOCS = {
	"Sales Order": dict(area="Orders", icon="cart", sort_order=10, customer_access=1, customer_field="customer", menu_label_customer="My Orders", date_field="transaction_date", amount_field="grand_total", title_field="po_no", notify_on_submit=1),
	"Quotation": dict(area="Orders", icon="file", sort_order=20, customer_access=1, customer_field="party_name", customer_type_field="quotation_to", menu_label_customer="Quotations", date_field="transaction_date", amount_field="grand_total", notify_on_submit=1),
	"Delivery Note": dict(area="Deliveries", icon="truck", sort_order=30, customer_access=1, customer_field="customer", menu_label_customer="Deliveries", date_field="posting_date", title_field="lr_no", notify_on_submit=1),
	"Sales Invoice": dict(area="Finance", icon="receipt", sort_order=40, customer_access=1, customer_field="customer", menu_label_customer="Invoices", date_field="posting_date", amount_field="grand_total", notify_on_submit=1),
	"Payment Entry": dict(area="Finance", icon="wallet", sort_order=50, customer_access=1, customer_field="party", customer_type_field="party_type", menu_label_customer="Payments", supplier_access=1, supplier_field="party", supplier_type_field="party_type", menu_label_supplier="Payments", date_field="posting_date", amount_field="paid_amount", notify_on_submit=1),
	"Request for Quotation": dict(area="Purchasing", icon="clipboard", sort_order=5, supplier_access=1, supplier_field="supplier", supplier_child_table="suppliers", menu_label_supplier="Quotation Requests", date_field="transaction_date", notify_on_submit=1),
	"Supplier Quotation": dict(area="Purchasing", icon="file", sort_order=8, supplier_access=1, supplier_field="supplier", menu_label_supplier="My Quotations", date_field="transaction_date", amount_field="grand_total", notify_on_submit=0),
	"Purchase Order": dict(area="Purchasing", icon="cart", sort_order=10, supplier_access=1, supplier_field="supplier", menu_label_supplier="Purchase Orders", date_field="transaction_date", amount_field="grand_total", notify_on_submit=1),
	"Purchase Receipt": dict(area="Deliveries", icon="box", sort_order=30, supplier_access=1, supplier_field="supplier", menu_label_supplier="Goods Received", date_field="posting_date", title_field="supplier_delivery_note", notify_on_submit=1),
	"Purchase Invoice": dict(area="Finance", icon="receipt", sort_order=40, supplier_access=1, supplier_field="supplier", menu_label_supplier="Your Invoices", date_field="posting_date", amount_field="grand_total", title_field="bill_no", notify_on_submit=1),
}

# internal status -> (customer label, supplier label, colour, step, hide)
STATUSES = {
	"Sales Order": [
		("Draft", "Under Review", "", "Orange", 1, 0), ("On Hold", "On Hold", "", "Orange", 2, 0),
		("To Deliver and Bill", "Confirmed", "", "Blue", 2, 0), ("To Deliver", "Confirmed", "", "Blue", 3, 0),
		("To Bill", "Delivered", "", "Green", 4, 0), ("Completed", "Completed", "", "Green", 5, 0),
		("Closed", "Closed", "", "Gray", 5, 0), ("Cancelled", "Cancelled", "", "Red", 0, 0),
	],
	"Quotation": [
		("Draft", "Being Prepared", "", "Orange", 1, 1), ("Open", "Open", "", "Blue", 2, 0), ("Replied", "Open", "", "Blue", 2, 0),
		("Partially Ordered", "Partly Ordered", "", "Teal", 3, 0), ("Ordered", "Ordered", "", "Green", 4, 0),
		("Lost", "Closed", "", "Gray", 0, 0), ("Expired", "Expired", "", "Gray", 0, 0), ("Cancelled", "Cancelled", "", "Red", 0, 0),
	],
	"Delivery Note": [
		("Draft", "Being Prepared", "", "Orange", 1, 1), ("To Bill", "Delivered", "", "Green", 3, 0), ("Completed", "Delivered", "", "Green", 4, 0),
		("Return", "Returned", "", "Purple", 0, 0), ("Return Issued", "Return Issued", "", "Purple", 0, 0),
		("Closed", "Delivered", "", "Green", 4, 0), ("Cancelled", "Cancelled", "", "Red", 0, 0),
	],
	"Sales Invoice": [
		("Draft", "Being Prepared", "", "Orange", 1, 1), ("Unpaid", "Unpaid", "", "Orange", 2, 0), ("Overdue", "Overdue", "", "Red", 2, 0),
		("Partly Paid", "Partly Paid", "", "Teal", 2, 0), ("Paid", "Paid", "", "Green", 3, 0), ("Return", "Credit Note", "", "Purple", 0, 0),
		("Credit Note Issued", "Credit Note Issued", "", "Purple", 3, 0), ("Unpaid and Discounted", "Unpaid", "", "Orange", 2, 0),
		("Partly Paid and Discounted", "Partly Paid", "", "Teal", 2, 0), ("Overdue and Discounted", "Overdue", "", "Red", 2, 0),
		("Internal Transfer", "", "", "Gray", 0, 1), ("Cancelled", "Cancelled", "", "Red", 0, 0),
	],
	"Payment Entry": [
		("Draft", "", "", "Orange", 1, 1), ("Submitted", "Completed", "Completed", "Green", 3, 0), ("Cancelled", "Cancelled", "Cancelled", "Red", 0, 0),
	],
	"Request for Quotation": [
		("Draft", "", "", "Orange", 1, 1), ("Submitted", "", "Open for Quotes", "Blue", 2, 0), ("Cancelled", "", "Cancelled", "Red", 0, 0),
	],
	"Supplier Quotation": [
		("Draft", "", "Sent - Under Review", "Orange", 1, 0), ("Submitted", "", "Accepted for Review", "Blue", 2, 0),
		("Ordered", "", "Ordered", "Green", 3, 0), ("Stopped", "", "Closed", "Gray", 0, 0), ("Expired", "", "Expired", "Gray", 0, 0),
		("Cancelled", "", "Cancelled", "Red", 0, 0),
	],
	"Purchase Order": [
		("Draft", "", "", "Orange", 1, 1), ("On Hold", "", "On Hold", "Orange", 1, 0),
		("To Receive and Bill", "", "Awaiting Delivery", "Blue", 2, 0), ("To Receive", "", "Awaiting Delivery", "Blue", 2, 0),
		("To Bill", "", "Received", "Green", 3, 0), ("Completed", "", "Completed", "Green", 5, 0), ("Delivered", "", "Delivered", "Green", 4, 0),
		("Closed", "", "Closed", "Gray", 5, 0), ("Cancelled", "", "Cancelled", "Red", 0, 0),
	],
	"Purchase Receipt": [
		("Draft", "", "", "Orange", 1, 1), ("To Bill", "", "Received", "Green", 3, 0), ("Completed", "", "Received", "Green", 4, 0),
		("Return", "", "Returned", "Purple", 0, 0), ("Return Issued", "", "Return Issued", "Purple", 0, 0), ("Closed", "", "Received", "Green", 4, 0),
		("Cancelled", "", "Cancelled", "Red", 0, 0),
	],
	"Purchase Invoice": [
		("Draft", "", "", "Orange", 1, 1), ("Unpaid", "", "Payment Pending", "Orange", 2, 0), ("Overdue", "", "Payment Due", "Red", 2, 0),
		("Partly Paid", "", "Partly Paid", "Teal", 2, 0), ("Paid", "", "Paid", "Green", 3, 0), ("Return", "", "Debit Note", "Purple", 0, 0),
		("Debit Note Issued", "", "Debit Note Issued", "Purple", 3, 0), ("Internal Transfer", "", "", "Gray", 0, 1), ("Cancelled", "", "Cancelled", "Red", 0, 0),
	],
}

ROLES = [
	dict(role_name="Account Owner", description="Full access to everything enabled for the account."),
	dict(role_name="Purchase Manager", description="Orders, deliveries and purchasing. No invoices or ledger.", can_view_finance=0),
	dict(role_name="Accounts Manager", description="Invoices, payments and ledger.", can_view_orders=0, can_view_deliveries=0, can_view_purchasing=0, can_place_orders=0, can_respond_po=0, can_submit_quotations=0),
	dict(role_name="General User", description="View orders and deliveries only.", can_view_finance=0, can_view_purchasing=0, can_place_orders=0, can_respond_po=0, can_submit_quotations=0, can_message=0),
]


# ------------------------------------------------------------------ builders
def field_rows(doctype, customer=False, supplier=False):
	"""All displayable fields of a doctype (and of its tables) with safe default visibility."""
	meta = frappe.get_meta(doctype)
	known = KNOWN.get(doctype)
	rows = []
	known_parent = {f: lst for f, lst in (known or {}).get("parent", [])}

	def default_visible(df, table_field=""):
		if known:
			if table_field:
				return df.fieldname in known.get(table_field, [])
			return df.fieldname in known_parent
		if cint(df.hidden) or cint(df.print_hide):
			return False
		return not INTERNAL.search(df.fieldname)

	for df in meta.fields:
		if df.fieldtype in LAYOUT or df.fieldtype not in SHOWABLE:
			continue
		vis = default_visible(df)
		rows.append(
			{
				"fieldname": df.fieldname,
				"label": df.label or df.fieldname,
				"fieldtype": df.fieldtype,
				"table_field": "",
				"show_customer": 1 if vis and customer else 0,
				"show_supplier": 1 if vis and supplier else 0,
				"in_list": cint(known_parent.get(df.fieldname)) if known else 0,
			}
		)
		if df.fieldtype == "Table" and df.options:
			child = frappe.get_meta(df.options)
			for cdf in child.fields:
				if cdf.fieldtype in LAYOUT or cdf.fieldtype not in SHOWABLE or cdf.fieldtype == "Table":
					continue
				cvis = vis and default_visible(cdf, df.fieldname)
				rows.append(
					{
						"fieldname": cdf.fieldname,
						"label": cdf.label or cdf.fieldname,
						"fieldtype": cdf.fieldtype,
						"table_field": df.fieldname,
						"show_customer": 1 if cvis and customer else 0,
						"show_supplier": 1 if cvis and supplier else 0,
						"in_list": 0,
					}
				)
	return rows


def status_rows(doctype):
	rows = []
	for internal, cust, supp, color, step, hide in STATUSES.get(doctype, []):
		rows.append({"internal_status": internal, "customer_label": cust, "supplier_label": supp, "color": color, "step": step, "hide": hide})
	if not rows:
		meta = frappe.get_meta(doctype)
		df = meta.get_field("status")
		if df and df.fieldtype == "Select":
			for opt in cstr(df.options).split("\n"):
				opt = opt.strip()
				if opt:
					rows.append({"internal_status": opt, "customer_label": "", "supplier_label": "", "color": "Blue", "step": 0, "hide": 0})
	return rows


def default_print_format(doctype):
	pf = frappe.db.get_value("Property Setter", {"doc_type": doctype, "property": "default_print_format"}, "value")
	if pf and frappe.db.exists("Print Format", pf):
		return pf
	return None


def create_document_config(doctype, overwrite=False):
	if not frappe.db.exists("DocType", doctype):
		return None
	exists = frappe.db.exists("Web Portal Document", doctype)
	if exists and not overwrite:
		return exists
	spec = DOCS.get(doctype, {})
	doc = frappe.get_doc("Web Portal Document", doctype) if exists else frappe.new_doc("Web Portal Document")
	doc.document_type = doctype
	doc.enabled = 1
	for k, v in spec.items():
		doc.set(k, v)
	doc.print_format = default_print_format(doctype)
	doc.set("fields", [])
	for row in field_rows(doctype, customer=cint(spec.get("customer_access")), supplier=cint(spec.get("supplier_access"))):
		doc.append("fields", row)
	doc.set("statuses", [])
	for row in status_rows(doctype):
		doc.append("statuses", row)
	doc.flags.ignore_permissions = True
	doc.save() if exists else doc.insert()
	return doc.name


def create_roles():
	for spec in ROLES:
		if frappe.db.exists("Web Portal Role", spec["role_name"]):
			continue
		doc = frappe.new_doc("Web Portal Role")
		for k, v in spec.items():
			doc.set(k, v)
		doc.insert(ignore_permissions=True)


def create_all():
	create_roles()
	for dt in DOCS:
		try:
			create_document_config(dt)
		except Exception:
			frappe.log_error(title=f"Web User Portal: default config for {dt}")
