import frappe

from alphax_company_hub.hub import ACCESS, WS_MAP, clear_visibility_cache


def on_company_trash(doc, method=None):
	if frappe.db.exists(WS_MAP, doc.name):
		frappe.delete_doc(WS_MAP, doc.name, ignore_permissions=True, force=True)
	frappe.db.delete("Company Hub Company Item", {"company": doc.name})
	frappe.db.sql(
		"update `tabCompany User Access` set default_company=null where default_company=%s", doc.name
	)
	clear_visibility_cache()


def on_user_trash(doc, method=None):
	if frappe.db.exists(ACCESS, doc.name):
		frappe.delete_doc(ACCESS, doc.name, ignore_permissions=True, force=True)
