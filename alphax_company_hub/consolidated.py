"""Consolidated group snapshot - per-company KPIs straight from the General Ledger.

All figures are in each company's own currency; group totals are only summed per currency.
Only companies the caller can read are included, and GL Entry read permission is required.

On a Hub site the member sites' companies are merged in (cached snapshot or live), and the
hierarchy follows Company > Parent Company inside each site plus the "Parent Company" set on
each Group Member Site for the link between sites.
"""

from collections import Counter

import frappe
from frappe import _
from frappe.utils import cint, flt, get_first_day, getdate, nowdate

ROLES = ("Company Hub Group Manager", "System Manager", "Accounts Manager", "Accounts User")
KEYS = ("income", "expense", "net_profit", "receivable", "payable", "cash",
		"open_sales_orders", "open_purchase_orders", "draft_journal_entries")


def _check_access():
	if frappe.session.user == "Administrator":
		return
	if not set(ROLES) & set(frappe.get_roles()):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if not frappe.has_permission("GL Entry", "read"):
		frappe.throw(_("You need read access to GL Entry for the group view."), frappe.PermissionError)


def _period(from_date, to_date):
	to_date = getdate(to_date or nowdate())
	from_date = getdate(from_date or get_first_day(to_date))
	if from_date > to_date:
		frappe.throw(_("From Date cannot be after To Date"))
	return from_date, to_date


@frappe.whitelist()
def get_snapshot(from_date=None, to_date=None, companies=None, live=0):
	_check_access()
	from_date, to_date = _period(from_date, to_date)
	rows = local_rows(from_date, to_date, companies, check_access=True)
	errors = []

	from alphax_company_hub.federation.common import is_hub

	if is_hub() and not companies:
		from alphax_company_hub.federation.hub import remote_rows

		local_keys = {r["company"] for r in rows}
		remote = remote_rows(from_date, to_date, live=bool(cint(live)))
		errors = [r for r in remote if r.get("error")]
		remote = [r for r in remote if not r.get("error")]
		rows += _key_remote(remote, local_keys)

	data = assemble(rows)
	data.update({"from_date": from_date, "to_date": to_date, "site_errors": errors})
	return data


def compute_snapshot(from_date=None, to_date=None, companies=None, check_access=True):
	"""Local-only snapshot (used by the member endpoint for the hub)."""
	if check_access:
		_check_access()
	from_date, to_date = _period(from_date, to_date)
	data = assemble(local_rows(from_date, to_date, companies, check_access))
	data.update({"from_date": from_date, "to_date": to_date})
	return data


def local_rows(from_date, to_date, companies=None, check_access=True) -> list[dict]:
	getter = frappe.get_list if check_access else frappe.get_all
	readable = getter(
		"Company", fields=["name", "abbr", "default_currency", "parent_company"], order_by="lft asc"
	)
	if companies:
		wanted = set(frappe.parse_json(companies) if isinstance(companies, str) else companies)
		readable = [c for c in readable if c.name in wanted]
	if not readable:
		return []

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
	agg = {n: {"income": 0.0, "expense": 0.0, "receivable": 0.0, "payable": 0.0, "cash": 0.0} for n in names}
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

	open_status = ["not in", ["Completed", "Closed", "Cancelled"]]
	open_so = _count("Sales Order", names, {"docstatus": 1, "status": open_status}, check_access)
	open_po = _count("Purchase Order", names, {"docstatus": 1, "status": open_status}, check_access)
	drafts = _count("Journal Entry", names, {"docstatus": 0}, check_access)

	present = set(names)
	rows = []
	for c in readable:
		a = agg[c.name]
		rows.append(
			{
				"company": c.name,
				"abbr": c.abbr,
				"currency": c.default_currency,
				"parent_company": c.parent_company if c.parent_company in present else None,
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
		)
	return rows


def _key_remote(remote: list[dict], taken: set) -> list[dict]:
	"""Give remote companies unique names and hook each site's top companies under its parent."""
	out = []
	by_site: dict[str, list[dict]] = {}
	for r in remote:
		by_site.setdefault(r["site"], []).append(r)
	for site, rows in by_site.items():
		rename = {}
		for r in rows:
			key = r["company"]
			if key in taken:
				key = f"{r['company']} ({site})"
			rename[r["company"]] = key
			taken.add(key)
		for r in rows:
			parent = rename.get(r.get("parent_company")) if r.get("parent_company") else None
			if not parent and r.get("site_parent_company") in taken:
				parent = r["site_parent_company"]
			out.append({**r, "company": rename[r["company"]], "remote_company": r["company"], "parent_company": parent})
	return out


def assemble(rows: list[dict]) -> dict:
	"""Add hierarchy (level, is_parent), one consolidated block per parent, and overall totals."""
	present = {r["company"] for r in rows}
	for r in rows:
		if r.get("parent_company") not in present:
			r["parent_company"] = None
	children: dict[str, list[str]] = {}
	for r in rows:
		if r["parent_company"]:
			children.setdefault(r["parent_company"], []).append(r["company"])
	by_name = {r["company"]: r for r in rows}

	def level_of(r):
		lvl, p, seen = 0, r["parent_company"], set()
		while p in by_name and p not in seen:
			seen.add(p)
			lvl += 1
			p = by_name[p]["parent_company"]
		return lvl

	for r in rows:
		r["is_parent"] = int(r["company"] in children)
		r["subsidiaries"] = len(children.get(r["company"], []))
		r["level"] = level_of(r)

	def subtree(name, seen=None):
		seen = seen or set()
		if name in seen:
			return []
		seen.add(name)
		out = [name]
		for ch in children.get(name, []):
			out += subtree(ch, seen)
		return out

	def add_up(names, extra):
		per_cur = {}
		for n in names:
			r = by_name[n]
			t = per_cur.setdefault(r["currency"], {"currency": r["currency"], "companies": 0, **extra})
			t["companies"] += 1
			for k in KEYS:
				t[k] = t.get(k, 0) + flt(r.get(k))
		return list(per_cur.values())

	groups = []
	for r in rows:
		if r["company"] in children:
			members = subtree(r["company"])
			groups += add_up(members, {"group": r["company"], "members": members, "subsidiaries": len(members) - 1})

	roots = [r["company"] for r in rows if not r["parent_company"]]
	all_in_one_group = len(roots) == 1 and roots[0] in children
	totals = [] if all_in_one_group or not rows else add_up([r["company"] for r in rows], {})
	return {"rows": rows, "groups": groups, "totals": totals}


def _count(doctype, companies, filters, check_access=True):
	if check_access and not frappe.has_permission(doctype, "read"):
		return {}
	f = dict(filters)
	f["company"] = ["in", companies]
	getter = frappe.get_list if check_access else frappe.get_all
	# plain field list + Counter: aggregate strings in `fields` are rejected on v16
	return dict(Counter(getter(doctype, filters=f, pluck="company", limit_page_length=0)))
