"""Customer / supplier ledger and statement of account, from the accounting ledger (GL Entry)."""
import frappe
from frappe import _
from frappe.utils import add_months, cint, cstr, escape_html, flt, fmt_money, format_datetime, formatdate, get_first_day, getdate, now_datetime, nowdate

from web_user_portal.portal import access, audit
from web_user_portal.portal.access import CUSTOMER


def _require_ledger(as_party):
	account, mode, party = access.require_mode(as_party)
	settings = access.get_settings()
	if not cint(settings.show_ledger_customer if mode == CUSTOMER else settings.show_ledger_supplier):
		access.deny(_("The ledger is not available."))
	access.require_cap(account, "can_view_finance")
	return account, mode, party, settings


def companies(mode, party):
	rows = frappe.db.sql(
		"""select distinct company from `tabGL Entry`
		where party_type=%s and party=%s and is_cancelled=0""",
		(mode, party),
	)
	return [r[0] for r in rows]


def _company(mode, party, company, settings):
	options = companies(mode, party)
	if company and company in options:
		return company, options
	default = settings.company if settings.company in options else (options[0] if options else settings.company)
	return default, options


def _bal_text(value, currency):
	value = flt(value, 2)
	if not value:
		return fmt_money(0, currency=currency)
	return f"{fmt_money(abs(value), currency=currency)} {_('Dr') if value > 0 else _('Cr')}"


def get_ledger(as_party=None, company=None, from_date=None, to_date=None, voucher_type=None, search=None, start=0, page_length=200):
	account, mode, party, settings = _require_ledger(as_party)
	company, options = _company(mode, party, company, settings)
	to_date = getdate(to_date or nowdate())
	from_date = getdate(from_date or get_first_day(add_months(to_date, -2)))
	if from_date > to_date:
		from_date, to_date = to_date, from_date
	currency = frappe.get_cached_value("Company", company, "default_currency") if company else ""

	base = {"party_type": mode, "party": party, "company": company, "from": from_date, "to": to_date}
	opening = flt(
		frappe.db.sql(
			"""select sum(debit) - sum(credit) from `tabGL Entry`
			where party_type=%(party_type)s and party=%(party)s and company=%(company)s
			and is_cancelled=0 and posting_date < %(from)s""",
			base,
		)[0][0]
	)
	cond = ""
	if voucher_type:
		cond += " and voucher_type=%(voucher_type)s"
		base["voucher_type"] = voucher_type
	if cstr(search).strip():
		cond += " and voucher_no like %(search)s"
		base["search"] = f"%{cstr(search).strip()}%"
	show_remarks = cint(settings.ledger_show_remarks)
	rows = frappe.db.sql(
		f"""select posting_date, voucher_type, voucher_no, sum(debit) as debit, sum(credit) as credit,
			min(creation) as created {", max(remarks) as remarks" if show_remarks else ""}
		from `tabGL Entry`
		where party_type=%(party_type)s and party=%(party)s and company=%(company)s
		and is_cancelled=0 and posting_date between %(from)s and %(to)s {cond}
		group by posting_date, voucher_type, voucher_no
		order by posting_date asc, created asc""",
		base,
		as_dict=True,
	)
	types = [r[0] for r in frappe.db.sql(
		"""select distinct voucher_type from `tabGL Entry`
		where party_type=%s and party=%s and company=%s and is_cancelled=0""",
		(mode, party, company),
	)]

	# which vouchers can be opened in the portal
	openable = {}
	for vt in {r.voucher_type for r in rows}:
		try:
			cfg = access.get_config(vt, mode, account, need="allow_detail")
			openable[vt] = cfg["slug"]
		except access.PortalAccessError:
			pass

	balance = opening
	total_dr = total_cr = 0
	out = []
	for r in rows:
		balance += flt(r.debit) - flt(r.credit)
		total_dr += flt(r.debit)
		total_cr += flt(r.credit)
		out.append(
			{
				"date": formatdate(r.posting_date),
				"voucher_type": _(r.voucher_type),
				"voucher_no": r.voucher_no,
				"slug": openable.get(r.voucher_type, ""),
				"debit": fmt_money(r.debit, currency=currency) if flt(r.debit) else "",
				"credit": fmt_money(r.credit, currency=currency) if flt(r.credit) else "",
				"balance": _bal_text(balance, currency),
				"remarks": cstr(r.get("remarks") or "")[:200] if show_remarks else "",
			}
		)
	audit.log("Ledger Viewed")
	total = len(out)
	start = max(0, cint(start))
	page_length = max(1, min(cint(page_length) or 200, 1000))
	return {
		"party": party,
		"party_label": _(mode),
		"company": company,
		"companies": options,
		"currency": currency,
		"from_date": str(from_date),
		"to_date": str(to_date),
		"opening": _bal_text(opening, currency),
		"total_debit": fmt_money(total_dr, currency=currency),
		"total_credit": fmt_money(total_cr, currency=currency),
		"closing": _bal_text(balance, currency),
		"voucher_types": [{"value": t, "label": _(t)} for t in types],
		"rows": out[start : start + page_length],
		"total": total,
		"show_remarks": show_remarks,
		"can_download": cint(settings.allow_statement_download) and cint(account.caps.can_download),
		"_raw": {"opening": opening, "closing": balance, "debit": total_dr, "credit": total_cr},
	}


def statement_file(as_party=None, company=None, from_date=None, to_date=None, file_format="PDF"):
	account, mode, party, settings = _require_ledger(as_party)
	if not cint(settings.allow_statement_download):
		access.deny(_("Statement download is not available."))
	access.require_cap(account, "can_download")
	data = get_ledger(as_party, company, from_date, to_date, page_length=100000)
	party_name = frappe.db.get_value(mode, party, "customer_name" if mode == CUSTOMER else "supplier_name") or party
	title = _("Statement of Account")
	fname = f"{title} - {party_name} - {data['to_date']}"
	from web_user_portal.portal.documents import _file_response

	if cstr(file_format).lower() in ("excel", "xlsx"):
		from frappe.utils.xlsxutils import make_xlsx

		rows = [[title], [party_name], [f"{formatdate(data['from_date'])} - {formatdate(data['to_date'])}"], [],
			[_("Date"), _("Voucher Type"), _("Voucher No"), _("Debit"), _("Credit"), _("Balance")]
			+ ([_("Remarks")] if data["show_remarks"] else []),
			["", _("Opening Balance"), "", "", "", data["opening"]]]
		for r in data["rows"]:
			rows.append([r["date"], r["voucher_type"], r["voucher_no"], r["debit"], r["credit"], r["balance"]] + ([r["remarks"]] if data["show_remarks"] else []))
		rows.append(["", _("Total"), "", data["total_debit"], data["total_credit"], ""])
		rows.append(["", _("Closing Balance"), "", "", "", data["closing"]])
		audit.log("Statement Downloaded", details="Excel")
		return _file_response(make_xlsx(rows, "Statement").getvalue(), fname + ".xlsx", attachment=True)

	from web_user_portal.portal.pdf import html_table_pdf

	brand = escape_html(settings.portal_name or "")
	color = escape_html(settings.primary_color or "#2563eb")
	body = "".join(
		f"<tr><td>{escape_html(r['date'])}</td><td>{escape_html(r['voucher_type'])}</td><td>{escape_html(r['voucher_no'])}</td>"
		f"<td class='n'>{escape_html(r['debit'])}</td><td class='n'>{escape_html(r['credit'])}</td><td class='n'>{escape_html(r['balance'])}</td>"
		+ (f"<td>{escape_html(r['remarks'])}</td>" if data["show_remarks"] else "")
		+ "</tr>"
		for r in data["rows"]
	)
	remarks_th = f"<th>{_('Remarks')}</th>" if data["show_remarks"] else ""
	html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body{{font-family:Helvetica,Arial,sans-serif;color:#1f2937;font-size:10.5px}}
.top{{width:100%;border-bottom:3px solid {color};margin-bottom:12px;border-collapse:collapse}} .top td{{vertical-align:top;padding-bottom:8px}}
h1{{font-size:18px;margin:0}} .muted{{color:#6b7280}}
.sum{{width:100%;margin:10px 0 14px;border-collapse:collapse}} .sum td{{padding:6px 8px;background:#f3f4f6;border:2px solid #fff}}
.sum b{{display:block;font-size:13px}}
table.t{{width:100%;border-collapse:collapse}} thead{{display:table-header-group}} tr{{page-break-inside:avoid}}
.t th{{text-align:left;background:#eef2ff;padding:6px;border-bottom:1px solid #c7d2fe}} .t td{{padding:5px 6px;border-bottom:1px solid #e5e7eb}}
.n{{text-align:right;white-space:nowrap}} .tot td{{font-weight:700;background:#f9fafb}}
</style></head><body>
<table class="top"><tr><td><h1>{escape_html(title)}</h1><div>{escape_html(party_name)}</div></td>
<td style="text-align:right"><b>{brand}</b><div class="muted">{escape_html(data['company'] or '')}</div>
<div class="muted">{escape_html(formatdate(data['from_date']))} - {escape_html(formatdate(data['to_date']))}</div></td></tr></table>
<table class="sum"><tr>
<td>{_('Opening Balance')}<b>{escape_html(data['opening'])}</b></td>
<td>{_('Total Debit')}<b>{escape_html(data['total_debit'])}</b></td>
<td>{_('Total Credit')}<b>{escape_html(data['total_credit'])}</b></td>
<td>{_('Closing Balance')}<b>{escape_html(data['closing'])}</b></td></tr></table>
<table class="t"><thead><tr><th>{_('Date')}</th><th>{_('Voucher Type')}</th><th>{_('Voucher No')}</th>
<th class="n">{_('Debit')}</th><th class="n">{_('Credit')}</th><th class="n">{_('Balance')}</th>{remarks_th}</tr></thead>
<tbody><tr><td></td><td colspan="4"><b>{_('Opening Balance')}</b></td><td class="n"><b>{escape_html(data['opening'])}</b></td>{'<td></td>' if data['show_remarks'] else ''}</tr>
{body}
<tr class="tot"><td></td><td colspan="2">{_('Total')}</td><td class="n">{escape_html(data['total_debit'])}</td><td class="n">{escape_html(data['total_credit'])}</td><td class="n">{escape_html(data['closing'])}</td>{'<td></td>' if data['show_remarks'] else ''}</tr>
</tbody></table>
<p class="muted" style="margin-top:14px">{escape_html(_('Generated on {0}').format(format_datetime(now_datetime())))}</p>
</body></html>"""
	audit.log("Statement Downloaded", details="PDF")
	return _file_response(html_table_pdf(html), fname + ".pdf", attachment=True, mimetype="application/pdf")
