# Copyright (c) 2026, Neotec Integrated Solutions

from frappe import _

from alphax_company_hub.consolidated import get_snapshot


def execute(filters=None):
	filters = filters or {}
	data = get_snapshot(filters.get("from_date"), filters.get("to_date"), filters.get("companies"))
	cur = {"fieldtype": "Currency", "options": "currency", "width": 140}
	columns = [
		{"fieldname": "company", "label": _("Company"), "fieldtype": "Link", "options": "Company", "width": 220},
		{"fieldname": "parent_company", "label": _("Parent Company"), "fieldtype": "Link", "options": "Company", "width": 180},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "width": 80},
		{"fieldname": "income", "label": _("Income"), **cur},
		{"fieldname": "expense", "label": _("Expenses"), **cur},
		{"fieldname": "net_profit", "label": _("Net Profit"), **cur},
		{"fieldname": "receivable", "label": _("Receivables"), **cur},
		{"fieldname": "payable", "label": _("Payables"), **cur},
		{"fieldname": "cash", "label": _("Cash & Bank"), **cur},
		{"fieldname": "open_sales_orders", "label": _("Open SOs"), "fieldtype": "Int", "width": 90},
		{"fieldname": "open_purchase_orders", "label": _("Open POs"), "fieldtype": "Int", "width": 90},
		{"fieldname": "draft_journal_entries", "label": _("Draft JEs"), "fieldtype": "Int", "width": 90},
	]
	rows = []
	for g in data.get("groups") or []:
		rows.append({**g, "company": _("{0} - Group consolidated ({1})").format(g["group"], g["currency"]),
					 "parent_company": None, "indent": 0, "bold": 1})
		members = [r for r in data["rows"] if r["company"] in set(g["members"])]
		for r in members:
			rows.append({**r, "indent": 1 + (r.get("level") or 0)})
	grouped = {m for g in data.get("groups") or [] for m in g["members"]}
	for r in data["rows"]:
		if r["company"] not in grouped:
			rows.append({**r, "indent": 0})
	for t in data.get("totals") or []:
		rows.append({**t, "company": _("All companies ({0})").format(t["currency"]), "indent": 0, "bold": 1})
	return columns, rows
