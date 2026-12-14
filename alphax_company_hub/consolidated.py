"""Consolidated group snapshot - per-company KPIs straight from the General Ledger.

All figures are in each company's own currency; group totals are only summed per currency.
Only companies the caller can read are included, and GL Entry read permission is required.
"""

import frappe
from frappe import _
from frappe.utils import flt, get_first_day, getdate, nowdate

ROLES = ("Company Hub Group Manager", "System Manager", "Accounts Manager", "Accounts User")


def _check_access():
	if frappe.session.user == "Administrator":
		return
	if not set(ROLES) & set(frappe.get_roles()):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if not frappe.has_permission("GL Entry", "read"):
		frappe.throw(_("You need read access to GL Entry for the group view."), frappe.PermissionError)


@frappe.whitelist()
def get_snapshot(from_date=None, to_date=None, companies=None):
	_check_access()
	to_date = getdate(to_date or nowdate())
	from_date = getdate(from_date or get_first_day(to_date))
	if from_date > to_date:
		frappe.throw(_("From Date cannot be after To Date"))

	readable = frappe.get_list("Company", fields=["name", "abbr", "default_currency"], order_by="lft asc")
	if companies:
		wanted = set(frappe.parse_json(companies) if isinstance(companies, str) else companies)
		readable = [c for c in readable if c.name in wanted]
	if not readable:
		return {"from_date": from_date, "to_date": to_date, "rows": [], "totals": []}

	names = [c.name for c in readable]
	gl = frappe.db.sql(
		"""
		select gle.company, acc.root_type, ifnull(acc.account_type, '') as account_type,
			sum(gle.debit - gle.credit) as closing,
			sum(case when gle.posting_date >= %(from_date)s then gle.debit - gle.credit else 0 end) as period
		from `tabGL Entry` gle
		inner join `tabAccount` acc on acc.name = gle.account
		where gle.is_cancelled = 0 and gle.company in %(companies)s and gle.posting_date <= %(to_date)s
		group by gle.company, acc.root_type, acc.account_type
		""",
		{"companies": names, "from_date": from_date, "to_date": to_date},
		as_dict=True,
	)

	def blank():
		return {"income": 0.0, "expense": 0.0, "receivable": 0.0, "payable": 0.0, "cash": 0.0}

	agg = {n: blank() for n in names}
	for r in gl:
		a = agg[r.company]
		if r.root_type == "Income":
			a["income"] += -flt(r.period)
		elif r.root_type == "Expense":
			a["expense"] += flt(r.period)
		if r.account_type == "Receivable":
			a["receivable"] += flt(r.closing)
		elif r.account_type == "Payable":
			a["payable"] += -flt(r.closing)
		elif r.account_type in ("Bank", "Cash"):
			a["cash"] += flt(r.closing)

	open_so = _count("Sales Order", names, {"docstatus": 1, "status": ["not in", ["Completed", "Closed", "Cancelled"]]})
	open_po = _count("Purchase Order", names, {"docstatus": 1, "status": ["not in", ["Completed", "Closed", "Cancelled"]]})
	drafts = _count("Journal Entry", names, {"docstatus": 0})

	rows, totals = [], {}
	for c in readable:
		a = agg[c.name]
		row = {
			"company": c.name,
			"abbr": c.abbr,
			"currency": c.default_currency,
			"income": a["income"],
			"expense": a["expense"],
			"net_profit": a["income"] - a["expense"],
			"receivable": a["receivable"],
			"payable": a["payable"],
			"cash": a["cash"],
			"open_sales_orders": open_so.get(c.name, 0),
			"open_purchase_orders": open_po.get(c.name, 0),
			"draft_journal_entries": drafts.get(c.name, 0),
		}
		rows.append(row)
		t = totals.setdefault(c.default_currency, {"currency": c.default_currency, "companies": 0})
		t["companies"] += 1
		for k in ("income", "expense", "net_profit", "receivable", "payable", "cash",
				  "open_sales_orders", "open_purchase_orders", "draft_journal_entries"):
			t[k] = t.get(k, 0) + row[k]

	return {"from_date": from_date, "to_date": to_date, "rows": rows, "totals": list(totals.values())}


def _count(doctype, companies, filters):
	if not frappe.has_permission(doctype, "read"):
		return {}
	from collections import Counter

	f = dict(filters)
	f["company"] = ["in", companies]
	# plain field list + Counter: aggregate strings in `fields` are rejected on v16
	return dict(Counter(frappe.get_list(doctype, filters=f, pluck="company", limit_page_length=0)))
