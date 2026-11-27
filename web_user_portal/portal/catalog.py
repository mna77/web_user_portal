"""Product catalogue, prices, addresses and online orders (draft Sales Orders)."""
import frappe
from frappe import _
from frappe.query_builder import Criterion
from frappe.utils import add_days, cint, cstr, flt, fmt_money, formatdate, getdate, nowdate, strip_html

from web_user_portal.portal import access, audit, notify
from web_user_portal.portal.access import CUSTOMER

MAX_ITEMS_PER_ORDER = 200


def _require_customer(as_party=None):
	account, mode, party = access.require_mode(CUSTOMER)
	if mode != CUSTOMER:
		access.deny()
	return account, party


# ------------------------------------------------------------------ allowed items
def _group_with_children(groups):
	out = set()
	for g in groups:
		lr = frappe.db.get_value("Item Group", g, ["lft", "rgt"], as_dict=True)
		if not lr:
			continue
		out.update(frappe.get_all("Item Group", filters={"lft": [">=", lr.lft], "rgt": ["<=", lr.rgt]}, pluck="name"))
	return list(out)


def _party_specific(customer):
	if not frappe.db.exists("DocType", "Party Specific Item"):
		return None
	rows = frappe.get_all(
		"Party Specific Item",
		filters={"party_type": "Customer", "party": customer},
		fields=["restrict_based_on", "based_on_value"],
	)
	if not rows:
		return None
	items, groups, brands = [], [], []
	for r in rows:
		if r.restrict_based_on == "Item":
			items.append(r.based_on_value)
		elif r.restrict_based_on == "Item Group":
			groups.append(r.based_on_value)
		elif r.restrict_based_on == "Brand":
			brands.append(r.based_on_value)
	return {"items": items, "groups": _group_with_children(groups), "brands": brands}


def catalog_criterion(customer):
	"""Items this customer may see and order (server side)."""
	settings = access.get_settings()
	I = frappe.qb.DocType("Item")
	crit = (I.disabled == 0) & (I.is_sales_item == 1) & (I.has_variants == 0)
	source = settings.catalog_source or "All Sales Items"
	if source == "Party Specific Items":
		ps = _party_specific(customer)
		if ps:
			ors = []
			if ps["items"]:
				ors.append(I.name.isin(ps["items"]))
			if ps["groups"]:
				ors.append(I.item_group.isin(ps["groups"]))
			if ps["brands"]:
				ors.append(I.brand.isin(ps["brands"]))
			return crit & (Criterion.any(ors) if ors else (I.name == ""))
		source = "Selected Item Groups"
	if source == "Selected Item Groups":
		groups = _group_with_children([r.item_group for r in settings.catalog_item_groups])
		crit = crit & (I.item_group.isin(groups) if groups else (I.name == ""))
	return crit


# ------------------------------------------------------------------ prices / stock
def price_list_for(customer):
	cust = frappe.db.get_value("Customer", customer, ["default_price_list", "customer_group"], as_dict=True) or {}
	pl = cust.get("default_price_list")
	if not pl and cust.get("customer_group"):
		pl = frappe.db.get_value("Customer Group", cust.get("customer_group"), "default_price_list")
	if not pl:
		pl = access.get_settings().price_list
	if not pl:
		pl = frappe.db.get_single_value("Selling Settings", "selling_price_list")
	return pl


def prices(customer, item_codes):
	pl = price_list_for(customer)
	if not pl or not item_codes:
		return {}, pl
	today = getdate(nowdate())
	rows = frappe.get_all(
		"Item Price",
		filters={"price_list": pl, "item_code": ["in", item_codes], "selling": 1},
		fields=["item_code", "price_list_rate", "currency", "customer", "uom", "valid_from", "valid_upto"],
	)
	best = {}
	for r in rows:
		if r.valid_from and getdate(r.valid_from) > today:
			continue
		if r.valid_upto and getdate(r.valid_upto) < today:
			continue
		if r.customer and r.customer != customer:
			continue  # another customer's special price is never shown
		rank = 2 if r.customer == customer else 1
		cur = best.get(r.item_code)
		if not cur or rank > cur[0]:
			best[r.item_code] = (rank, r)
	return {k: v[1] for k, v in best.items()}, pl


def stock(item_codes):
	if not item_codes:
		return {}
	rows = frappe.db.sql(
		"""select item_code, sum(actual_qty - reserved_qty) as qty
		from `tabBin` where item_code in %(codes)s group by item_code""",
		{"codes": tuple(item_codes)},
		as_dict=True,
	)
	return {r.item_code: flt(r.qty) for r in rows}


# ------------------------------------------------------------------ catalogue
def get_catalog(search=None, item_group=None, start=0, page_length=24, codes=None):
	account, customer = _require_customer()
	settings = access.get_settings()
	I = frappe.qb.DocType("Item")
	q = frappe.qb.from_(I).where(catalog_criterion(customer))
	search = cstr(search).strip()
	if search:
		like = f"%{search}%"
		q = q.where(Criterion.any([I.name.like(like), I.item_name.like(like), I.description.like(like)]))
	if item_group:
		q = q.where(I.item_group.isin(_group_with_children([item_group]) or [""]))
	if codes is not None:
		q = q.where(I.name.isin(list(codes) or [""]))
	from frappe.query_builder.functions import Count

	total = q.select(Count(I.name)).run()[0][0]
	page_length = max(1, min(cint(page_length) or 24, 96))
	rows = (
		q.select(I.name, I.item_name, I.item_group, I.brand, I.stock_uom, I.image, I.description, I.is_stock_item, I.min_order_qty)
		.orderby(I.item_name)
		.limit(page_length)
		.offset(max(0, cint(start)))
		.run(as_dict=True)
	)
	codes_page = [r.name for r in rows]
	price_map, pl = prices(customer, codes_page) if cint(settings.show_prices) else ({}, None)
	stock_map = stock(codes_page) if cint(settings.show_stock) else {}
	items = []
	for r in rows:
		p = price_map.get(r.name)
		item = {
			"item_code": r.name,
			"item_name": r.item_name or r.name,
			"item_group": r.item_group or "",
			"brand": r.brand or "",
			"uom": r.stock_uom or "",
			"image": r.image if cint(settings.show_images) and r.image and not cstr(r.image).startswith("/private/") else "",
			"description": strip_html(cstr(r.description))[:400],
			"min_qty": flt(r.min_order_qty) or 1,
		}
		if cint(settings.show_prices):
			item["price"] = flt(p.price_list_rate) if p else None
			item["price_text"] = fmt_money(p.price_list_rate, currency=p.currency) if p else _("Price on request")
			item["currency"] = p.currency if p else ""
		if cint(settings.show_stock) and cint(r.is_stock_item):
			qty = stock_map.get(r.name, 0)
			item["in_stock"] = 1 if qty > 0 else 0
			if cint(settings.show_stock_qty):
				item["stock_qty"] = qty
		items.append(item)
	return {"items": items, "total": total, "start": cint(start), "page_length": page_length}


def item_groups():
	account, customer = _require_customer()
	I = frappe.qb.DocType("Item")
	rows = frappe.qb.from_(I).where(catalog_criterion(customer)).select(I.item_group).distinct().run()
	return sorted({r[0] for r in rows if r[0]})


def recent_items(limit=12):
	account, customer = _require_customer()
	rows = frappe.db.sql(
		"""select soi.item_code, max(so.creation) as last_ordered
		from `tabSales Order Item` soi
		join `tabSales Order` so on so.name = soi.parent
		where so.customer = %(customer)s and so.docstatus < 2
		group by soi.item_code
		order by last_ordered desc
		limit 50""",
		{"customer": customer},
	)
	codes = [r[0] for r in rows][: cint(limit) or 12]
	return get_catalog(codes=codes, page_length=len(codes) or 1)["items"] if codes else []


# ------------------------------------------------------------------ addresses
def customer_addresses(customer):
	names = frappe.get_all(
		"Dynamic Link",
		filters={"link_doctype": "Customer", "link_name": customer, "parenttype": "Address"},
		pluck="parent",
	)
	if not names:
		return []
	rows = frappe.get_all(
		"Address",
		filters={"name": ["in", names], "disabled": 0},
		fields=["name", "address_title", "address_type", "address_line1", "address_line2", "city", "state", "country", "pincode", "phone", "is_shipping_address", "is_primary_address"],
		order_by="is_shipping_address desc, is_primary_address desc",
	)
	out = []
	for a in rows:
		lines = [a.address_line1, a.address_line2, ", ".join(x for x in (a.city, a.state, a.pincode) if x), a.country]
		out.append(
			{
				"name": a.name,
				"title": a.address_title or a.address_type or _("Address"),
				"type": a.address_type or "",
				"text": "\n".join(x for x in lines if x),
				"default": 1 if a.is_shipping_address or a.is_primary_address else 0,
			}
		)
	return out


def checkout_info():
	account, customer = _require_customer()
	settings = access.get_settings()
	if not cint(settings.allow_orders):
		access.deny(_("Online ordering is not available."))
	access.require_cap(account, "can_place_orders")
	return {
		"addresses": customer_addresses(customer),
		"require_delivery_date": cint(settings.require_delivery_date),
		"min_delivery_date": str(add_days(nowdate(), max(0, cint(settings.min_delivery_days)))),
		"allow_remarks": cint(settings.allow_order_remarks),
		"show_prices": cint(settings.show_prices),
	}


# ------------------------------------------------------------------ order
def place_order(items, delivery_date=None, address=None, remarks=None, po_no=None):
	account, customer = _require_customer()
	settings = access.get_settings()
	if not cint(settings.allow_orders):
		access.deny(_("Online ordering is not available."))
	access.require_cap(account, "can_place_orders")
	if not frappe.db.exists("DocType", "Sales Order"):
		access.deny()

	items = frappe.parse_json(items) if isinstance(items, str) else (items or [])
	if not isinstance(items, list) or not items:
		frappe.throw(_("Your cart is empty."))
	if len(items) > MAX_ITEMS_PER_ORDER:
		frappe.throw(_("Too many lines in one order (max {0}).").format(MAX_ITEMS_PER_ORDER))

	clean = {}
	for row in items:
		code = cstr((row or {}).get("item_code")).strip()
		qty = flt((row or {}).get("qty"))
		if not code or qty <= 0 or qty > 1e7:
			frappe.throw(_("Please check the quantity of {0}.").format(code or _("an item")))
		clean[code] = clean.get(code, 0) + qty

	# every item must be in this customer's catalogue
	I = frappe.qb.DocType("Item")
	allowed = {
		r[0]
		for r in frappe.qb.from_(I).where(catalog_criterion(customer) & I.name.isin(list(clean))).select(I.name).run()
	}
	missing = [c for c in clean if c not in allowed]
	if missing:
		frappe.throw(_("These items are not available to order: {0}").format(", ".join(missing)))

	min_date = getdate(add_days(nowdate(), max(0, cint(settings.min_delivery_days))))
	if delivery_date:
		delivery_date = getdate(delivery_date)
		if delivery_date < min_date:
			frappe.throw(_("The earliest delivery date is {0}.").format(formatdate(min_date)))
	elif cint(settings.require_delivery_date):
		frappe.throw(_("Please choose the required delivery date."))
	else:
		delivery_date = min_date

	if address:
		if address not in [a["name"] for a in customer_addresses(customer)]:
			frappe.throw(_("Please choose one of your delivery addresses."))

	company = settings.company or frappe.defaults.get_global_default("company")
	if not company:
		frappe.throw(_("Ordering is not set up yet. Please contact us."))

	so = frappe.new_doc("Sales Order")
	so.customer = customer  # always the logged-in account's customer
	so.company = company
	so.order_type = "Sales"
	so.transaction_date = nowdate()
	so.delivery_date = delivery_date
	if po_no:
		so.po_no = cstr(po_no).strip()[:140]
	if address:
		so.shipping_address_name = address
	for code, qty in clean.items():
		so.append("items", {"item_code": code, "qty": qty, "delivery_date": delivery_date})
	note = cstr(remarks).strip()[:2000] if cint(settings.allow_order_remarks) else ""
	if note and so.meta.get_field("customer_remarks"):
		so.customer_remarks = note

	so.flags.ignore_permissions = True
	try:
		with access.system_context():
			so.run_method("set_missing_values")
			so.run_method("calculate_taxes_and_totals")
			so.insert(ignore_permissions=True)  # draft: staff review prices / stock and submit
			access.set_portal_owner(so, account.user)
			if note:
				try:
					so.add_comment("Comment", _("Customer remarks: {0}").format(note), comment_email=account.user)
				except Exception:
					pass
	except (frappe.ValidationError, frappe.PermissionError) as e:
		frappe.clear_last_message()
		frappe.log_error(title="Web User Portal: order failed")
		frappe.throw(_("We could not create your order: {0}").format(strip_html(cstr(e)) or _("please contact us")))
	staff = notify.staff_users(settings.order_notification_role, [])
	notify.to_staff(staff, _("New portal order {0} from {1}").format(so.name, customer), "Sales Order", so.name, note)
	notify.to_portal(
		[account.user],
		_("We received your order {0}").format(so.name),
		_("Our team will review it shortly."),
		"Order",
		"Sales Order",
		so.name,
		email=True,
	)
	audit.log("Order Placed", "Sales Order", so.name, f"{len(clean)} items")
	return {
		"ok": 1,
		"name": so.name,
		"grand_total": fmt_money(so.grand_total, currency=so.currency) if cint(settings.show_prices) else "",
		"slug": access.slug("Sales Order"),
	}
