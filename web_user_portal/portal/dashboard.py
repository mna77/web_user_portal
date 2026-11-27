"""Customer and supplier dashboards. Every figure is calculated from owned records only."""
from collections import OrderedDict

import frappe
from frappe import _
from frappe.query_builder import Order
from frappe.utils import add_days, add_months, cint, cstr, flt, fmt_money, formatdate, get_first_day, getdate, nowdate

from web_user_portal.portal import access, messages
from web_user_portal.portal.access import CUSTOMER, SUPPLIER


def _cfg(account, mode, doctype):
	try:
		return access.get_config(doctype, mode, account)
	except access.PortalAccessError:
		return None


def _amount_ok(cfg, mode, *fields):
	allowed = access.allowed_fieldnames(cfg, mode)
	return all(f in allowed for f in fields)


def _rows(doctype, cfg, mode, party, fields, since=None, date_field=None, extra=None, order_desc=True, limit=None):
	T, q = access.owned_query(doctype, cfg, mode, party)
	meta = frappe.get_meta(doctype)
	fields = [f for f in fields if f in ("name", "docstatus", "creation") or meta.get_field(f)]
	if since and date_field:
		q = q.where(T[date_field] >= since)
	if extra is not None:
		q = q.where(extra(T))
	q = q.select(*[T[f] for f in fields]).orderby(T.creation, order=Order.desc if order_desc else Order.asc)
	if limit:
		q = q.limit(limit)
	return q.run(as_dict=True)


def _months(n=12):
	start = get_first_day(add_months(nowdate(), -(n - 1)))
	keys = OrderedDict()
	d = start
	for _i in range(n):
		keys[d.strftime("%Y-%m")] = 0
		d = get_first_day(add_months(d, 1))
	return start, keys


def _month_label(key):
	y, m = key.split("-")
	return getdate(f"{y}-{m}-01").strftime("%b %y")


def _recent(doctype, cfg, mode, party, date_field, amount_field, limit=5):
	fields = ["name", "docstatus", date_field, cstr(cfg.get("status_field")).strip() or "status"]
	if amount_field and _amount_ok(cfg, mode, amount_field):
		fields += [amount_field, "currency"]
	out = []
	for r in _rows(doctype, cfg, mode, party, fields, limit=limit):
		st = access.map_status(cfg, r, mode)
		if st.get("hidden"):
			continue
		meta = frappe.get_meta(doctype)
		out.append(
			{
				"doctype": doctype,
				"slug": cfg["slug"],
				"name": r.name,
				"date": formatdate(r.get(date_field)) if r.get(date_field) else "",
				"amount": access.format_cell(r.get(amount_field), meta.get_field(amount_field), r) if amount_field in r else "",
				"status": {k: st[k] for k in ("label", "color")},
			}
		)
	return out


def _money(value, currency):
	return fmt_money(flt(value), currency=currency or None)


def _currency(mode, party):
	field = "default_currency"
	cur = frappe.db.get_value(mode, party, field)
	if not cur:
		company = access.get_settings().company or frappe.defaults.get_global_default("company")
		cur = frappe.get_cached_value("Company", company, "default_currency") if company else ""
	return cur


# ------------------------------------------------------------------ customer
def customer_dashboard(account, party):
	mode = CUSTOMER
	settings = access.get_settings()
	cur = _currency(mode, party)
	today = getdate(nowdate())
	kpis, charts, sections = [], [], []

	so = _cfg(account, mode, "Sales Order")
	if so:
		rows = _rows("Sales Order", so, mode, party, ["name", "docstatus", "status", "per_delivered", "grand_total", "transaction_date"])
		active = [r for r in rows if access.map_status(so, r, mode).get("hidden") == 0]
		review = [r for r in active if r.docstatus == 0]
		progress = [r for r in active if r.docstatus == 1 and flt(r.per_delivered) < 100 and r.status not in ("Closed", "Completed")]
		delivered = [r for r in active if r.docstatus == 1 and flt(r.per_delivered) >= 100]
		kpis += [
			{"key": "orders", "label": _("Total Orders"), "value": len(active), "link": f"list/{so['slug']}", "tone": "blue", "icon": "cart"},
			{"key": "review", "label": _("Under Review"), "value": len(review), "link": f"list/{so['slug']}", "tone": "orange", "icon": "clock"},
			{"key": "progress", "label": _("In Progress"), "value": len(progress), "link": f"list/{so['slug']}", "tone": "teal", "icon": "truck"},
			{"key": "delivered", "label": _("Delivered"), "value": len(delivered), "link": f"list/{so['slug']}", "tone": "green", "icon": "check"},
		]
		dist = OrderedDict()
		for r in active:
			label = access.map_status(so, r, mode)["label"] or _("Other")
			dist[label] = dist.get(label, 0) + 1
		if dist:
			charts.append({"type": "donut", "title": _("Orders by Status"), "labels": list(dist), "values": list(dist.values())})
		sections.append({"title": _("Recent Orders"), "link": f"list/{so['slug']}", "rows": _recent("Sales Order", so, mode, party, "transaction_date", "grand_total")})

	si = _cfg(account, mode, "Sales Invoice")
	if si and cint(settings.show_outstanding) and _amount_ok(si, mode, "grand_total"):
		start, months = _months()
		rows = _rows("Sales Invoice", si, mode, party, ["name", "docstatus", "posting_date", "due_date", "grand_total", "outstanding_amount", "is_return"], extra=lambda T: T.docstatus == 1)
		outstanding = sum(flt(r.outstanding_amount) for r in rows)
		overdue = sum(flt(r.outstanding_amount) for r in rows if r.due_date and getdate(r.due_date) < today and flt(r.outstanding_amount) > 0)
		total_12 = 0
		for r in rows:
			if r.posting_date and getdate(r.posting_date) >= start:
				key = getdate(r.posting_date).strftime("%Y-%m")
				if key in months:
					months[key] += flt(r.grand_total)
					total_12 += flt(r.grand_total)
		kpis += [
			{"key": "sales", "label": _("Purchases (12 months)"), "value": _money(total_12, cur), "link": f"list/{si['slug']}", "tone": "purple", "icon": "receipt"},
			{"key": "outstanding", "label": _("Outstanding"), "value": _money(outstanding, cur), "link": "ledger", "tone": "orange", "icon": "wallet"},
			{"key": "overdue", "label": _("Overdue"), "value": _money(overdue, cur), "link": f"list/{si['slug']}", "tone": "red" if overdue else "green", "icon": "alert"},
			{"key": "invoices", "label": _("Invoices"), "value": len(rows), "link": f"list/{si['slug']}", "tone": "slate", "icon": "file"},
		]
		charts.insert(0, {"type": "bar", "title": _("Monthly Purchases"), "labels": [_month_label(k) for k in months], "values": list(months.values()), "currency": cur})
		paid = sum(flt(r.grand_total) for r in rows) - outstanding
		if outstanding or paid:
			charts.append({"type": "donut", "title": _("Paid vs Outstanding"), "labels": [_("Paid"), _("Outstanding")], "values": [max(paid, 0), outstanding], "currency": cur})
		sections.append({"title": _("Recent Invoices"), "link": f"list/{si['slug']}", "rows": _recent("Sales Invoice", si, mode, party, "posting_date", "grand_total")})

	pe = _cfg(account, mode, "Payment Entry")
	if pe and _amount_ok(pe, mode, "paid_amount"):
		start, months = _months()
		rows = _rows("Payment Entry", pe, mode, party, ["name", "docstatus", "posting_date", "paid_amount"], extra=lambda T: T.docstatus == 1)
		for r in rows:
			if r.posting_date and getdate(r.posting_date) >= start:
				key = getdate(r.posting_date).strftime("%Y-%m")
				if key in months:
					months[key] += flt(r.paid_amount)
		last = max(rows, key=lambda r: (getdate(r.posting_date), r.name)) if rows else None
		kpis.append(
			{
				"key": "last_payment",
				"label": _("Last Payment"),
				"value": _money(last.paid_amount, cur) if last else "-",
				"sub": formatdate(last.posting_date) if last else "",
				"link": f"list/{pe['slug']}",
				"tone": "green",
				"icon": "wallet",
			}
		)
		charts.append({"type": "line", "title": _("Monthly Payments"), "labels": [_month_label(k) for k in months], "values": list(months.values()), "currency": cur})

	dn = _cfg(account, mode, "Delivery Note")
	if dn:
		sections.append({"title": _("Recent Deliveries"), "link": f"list/{dn['slug']}", "rows": _recent("Delivery Note", dn, mode, party, "posting_date", None)})
	qt = _cfg(account, mode, "Quotation")
	if qt:
		sections.append({"title": _("Quotations"), "link": f"list/{qt['slug']}", "rows": _recent("Quotation", qt, mode, party, "transaction_date", "grand_total")})

	if cint(settings.show_credit_limit):
		company = settings.company or frappe.defaults.get_global_default("company")
		limit = frappe.db.get_value("Customer Credit Limit", {"parent": party, "parenttype": "Customer", "company": company}, "credit_limit")
		if limit:
			kpis.append({"key": "credit", "label": _("Credit Limit"), "value": _money(limit, cur), "tone": "slate", "icon": "shield"})
	return kpis, charts, sections


# ------------------------------------------------------------------ supplier
def supplier_dashboard(account, party):
	from web_user_portal.portal import supplier as sup

	mode = SUPPLIER
	settings = access.get_settings()
	cur = _currency(mode, party)
	today = getdate(nowdate())
	kpis, charts, sections = [], [], []

	po = _cfg(account, mode, "Purchase Order")
	if po:
		rows = _rows("Purchase Order", po, mode, party, ["name", "docstatus", "status", "per_received", "grand_total", "transaction_date", "schedule_date"], extra=lambda T: T.docstatus == 1)
		open_rows = [r for r in rows if r.status not in ("Completed", "Closed", "Delivered")]
		responses = {}
		if open_rows:
			for r in frappe.get_all(
				"Web Portal PO Response",
				filters={"purchase_order": ["in", [x.name for x in open_rows]]},
				fields=["purchase_order", "action", "expected_delivery_date", "creation"],
				order_by="creation asc",
			):
				responses[r.purchase_order] = r
		awaiting = [r for r in open_rows if r.name not in responses]
		confirmed = [r for r in open_rows if responses.get(r.name) and responses[r.name].action in ("Accepted", "Delivery Date Updated")]
		to_deliver = [r for r in open_rows if flt(r.per_received) < 100]
		kpis += [
			{"key": "pos", "label": _("Purchase Orders"), "value": len(rows), "link": f"list/{po['slug']}", "tone": "blue", "icon": "cart"},
			{"key": "awaiting", "label": _("Awaiting Your Confirmation"), "value": len(awaiting), "link": f"list/{po['slug']}", "tone": "orange" if awaiting else "green", "icon": "clock"},
			{"key": "confirmed", "label": _("Confirmed"), "value": len(confirmed), "link": f"list/{po['slug']}", "tone": "teal", "icon": "check"},
			{"key": "to_deliver", "label": _("Awaiting Delivery"), "value": len(to_deliver), "link": f"list/{po['slug']}", "tone": "purple", "icon": "truck"},
		]
		counts = OrderedDict([(_("Awaiting confirmation"), len(awaiting)), (_("Confirmed"), len(confirmed))])
		other = len(open_rows) - len(awaiting) - len(confirmed)
		if other > 0:
			counts[_("Changes requested / rejected")] = other
		if any(counts.values()):
			charts.append({"type": "donut", "title": _("Open Orders by Confirmation"), "labels": list(counts), "values": list(counts.values())})
		if _amount_ok(po, mode, "grand_total"):
			start, months = _months()
			for r in rows:
				if r.transaction_date and getdate(r.transaction_date) >= start:
					key = getdate(r.transaction_date).strftime("%Y-%m")
					if key in months:
						months[key] += flt(r.grand_total)
			charts.insert(0, {"type": "bar", "title": _("Monthly Purchase Orders"), "labels": [_month_label(k) for k in months], "values": list(months.values()), "currency": cur})
		upcoming = []
		horizon = add_days(today, 30)
		for r in to_deliver:
			resp = responses.get(r.name)
			due = getdate(resp.expected_delivery_date) if resp and resp.expected_delivery_date else (getdate(r.schedule_date) if r.schedule_date else None)
			if due and due <= getdate(horizon):
				upcoming.append((due, {"doctype": "Purchase Order", "slug": po["slug"], "name": r.name, "date": formatdate(due), "amount": "", "status": {"label": _("Overdue") if due < today else _("Due"), "color": "red" if due < today else "blue"}}))
		upcoming = [row for _due, row in sorted(upcoming, key=lambda x: x[0])]
		sections.append({"title": _("Pending Confirmations"), "link": f"list/{po['slug']}", "rows": [
			{"doctype": "Purchase Order", "slug": po["slug"], "name": r.name, "date": formatdate(r.transaction_date), "amount": "", "status": {"label": _("Please confirm"), "color": "orange"}}
			for r in awaiting[:6]
		]})
		sections.append({"title": _("Upcoming Deliveries (30 days)"), "link": f"list/{po['slug']}", "rows": upcoming[:8]})

	pr = _cfg(account, mode, "Purchase Receipt")
	if pr:
		rows = _rows("Purchase Receipt", pr, mode, party, ["name", "docstatus", "posting_date"], extra=lambda T: T.docstatus == 1)
		start, months = _months(6)
		for r in rows:
			if r.posting_date and getdate(r.posting_date) >= start:
				key = getdate(r.posting_date).strftime("%Y-%m")
				if key in months:
					months[key] += 1
		kpis.append({"key": "receipts", "label": _("Deliveries Received"), "value": len(rows), "link": f"list/{pr['slug']}", "tone": "slate", "icon": "box"})
		charts.append({"type": "bar", "title": _("Deliveries per Month"), "labels": [_month_label(k) for k in months], "values": list(months.values())})
		sections.append({"title": _("Recent Receipts"), "link": f"list/{pr['slug']}", "rows": _recent("Purchase Receipt", pr, mode, party, "posting_date", None)})

	pi = _cfg(account, mode, "Purchase Invoice")
	if pi and cint(settings.show_outstanding) and _amount_ok(pi, mode, "grand_total"):
		rows = _rows("Purchase Invoice", pi, mode, party, ["name", "docstatus", "posting_date", "due_date", "grand_total", "outstanding_amount"], extra=lambda T: T.docstatus == 1)
		outstanding = sum(flt(r.outstanding_amount) for r in rows)
		overdue = sum(flt(r.outstanding_amount) for r in rows if r.due_date and getdate(r.due_date) < today and flt(r.outstanding_amount) > 0)
		kpis += [
			{"key": "bills", "label": _("Your Invoices"), "value": len(rows), "link": f"list/{pi['slug']}", "tone": "slate", "icon": "receipt"},
			{"key": "payable", "label": _("Due to You"), "value": _money(outstanding, cur), "link": "ledger", "tone": "orange", "icon": "wallet"},
			{"key": "overdue", "label": _("Overdue Payments"), "value": _money(overdue, cur), "link": f"list/{pi['slug']}", "tone": "red" if overdue else "green", "icon": "alert"},
		]
		sections.append({"title": _("Recent Invoices"), "link": f"list/{pi['slug']}", "rows": _recent("Purchase Invoice", pi, mode, party, "posting_date", "grand_total")})

	pe = _cfg(account, mode, "Payment Entry")
	if pe and _amount_ok(pe, mode, "paid_amount"):
		start, months = _months()
		rows = _rows("Payment Entry", pe, mode, party, ["name", "docstatus", "posting_date", "paid_amount"], extra=lambda T: T.docstatus == 1)
		total = 0
		for r in rows:
			if r.posting_date and getdate(r.posting_date) >= start:
				key = getdate(r.posting_date).strftime("%Y-%m")
				if key in months:
					months[key] += flt(r.paid_amount)
					total += flt(r.paid_amount)
		kpis.append({"key": "paid", "label": _("Payments Received (12 months)"), "value": _money(total, cur), "link": f"list/{pe['slug']}", "tone": "green", "icon": "wallet"})
		charts.append({"type": "line", "title": _("Payments Received"), "labels": [_month_label(k) for k in months], "values": list(months.values()), "currency": cur})
	return kpis, charts, sections


def get_dashboard(as_party=None):
	account, mode, party = access.require_mode(as_party)
	if mode == CUSTOMER:
		kpis, charts, sections = customer_dashboard(account, party)
	else:
		kpis, charts, sections = supplier_dashboard(account, party)
	name_field = "customer_name" if mode == CUSTOMER else "supplier_name"
	return {
		"mode": mode,
		"party_name": frappe.db.get_value(mode, party, name_field) or party,
		"kpis": kpis,
		"charts": charts,
		"sections": [s for s in sections if s is not None],
		"unread_messages": messages.unread_count(account, mode, party),
	}
