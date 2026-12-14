"""Wrong-subsidiary guard.

When a user saves a *new* document from the desk form and its Company differs from the company
they are working in, Company Hub warns (default) or blocks, per Company Hub Settings. Imports,
API integrations, background jobs, patches and group managers are never affected.
"""

import frappe
from frappe import _

from alphax_company_hub.hub import GROUP, get_active_company, get_settings, is_group_user

DESK_SAVE_METHODS = {"frappe.desk.form.save.savedocs", "frappe.client.save", "frappe.client.insert"}
EXEMPT = {
	"Company User Access",
	"Company Workspace Map",
	"Company Hub Settings",
	"User Permission",
	"Company",
	"Error Log",
	"Version",
	"Comment",
}


def _is_desk_save() -> bool:
	if frappe.flags.in_import or frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch:
		return False
	if frappe.flags.in_test and not frappe.flags.company_hub_test_guard:
		return False
	if not getattr(frappe.local, "request", None) and not frappe.flags.company_hub_test_guard:
		return False
	cmd = (getattr(frappe.local, "form_dict", None) or {}).get("cmd")
	return bool(frappe.flags.company_hub_test_guard) or cmd in DESK_SAVE_METHODS


def check_company_on_insert(doc, method=None):
	if doc.doctype in EXEMPT or doc.meta.istable:
		return
	df = doc.meta.get_field("company")
	if not df or df.fieldtype != "Link" or df.options != "Company":
		return
	s = get_settings()
	if not s or not s.enabled:
		return
	mode = s.mismatch_guard or "Warn"
	if mode == "Off" or not _is_desk_save():
		return
	user = frappe.session.user
	if user == "Administrator" or is_group_user(user):
		return
	active = get_active_company(user)
	if not active or active == GROUP or not doc.get("company") or doc.company == active:
		return

	msg = _("This {0} is for {1}, but you are working in {2}.").format(
		_(doc.doctype), frappe.bold(doc.company), frappe.bold(active)
	)
	if mode == "Block":
		frappe.throw(
			msg + " " + _("Switch company from the navigation bar, or ask your administrator."),
			title=_("Company mismatch"),
		)
	else:
		frappe.msgprint(msg, title=_("Company mismatch"), indicator="orange", alert=True)
