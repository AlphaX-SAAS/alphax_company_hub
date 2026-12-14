# Copyright (c) 2026, Neotec Integrated Solutions

from frappe import _

from alphax_company_hub.consolidated import get_snapshot


def execute(filters=None):
	filters = filters or {}
	data = get_snapshot(filters.get("from_date"), filters.get("to_date"), filters.get("companies"))
	cur = {"fieldtype": "Currency", "options": "currency", "width": 140}
	columns = [
		{"fieldname": "company", "label": _("Company"), "fieldtype": "Link", "options": "Company", "width": 220},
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
	rows = list(data["rows"])
	for t in data["totals"]:
		rows.append({**t, "company": _("Group total ({0})").format(t["currency"]), "bold": 1})
	return columns, rows
