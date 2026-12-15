import frappe
from frappe import _

from alphax_company_hub.hub import (
	ACCESS,
	GROUP,
	get_company_visibility,
	is_enabled,
	reset_memo,
	set_active_company,
	sync_user_permissions,
)


@frappe.whitelist()
def get_context():
	from alphax_company_hub.boot import get_hub_context

	return get_hub_context()


@frappe.whitelist(methods=["POST"])
def switch_company(company: str):
	if not is_enabled():
		frappe.throw(_("Company Hub is disabled."))
	set_active_company(company)
	landing = None
	if company != GROUP:
		landing = (get_company_visibility(company) or {}).get("landing")
	return {"active": company, "landing": landing, "group_page": "company-hub-group" if company == GROUP else None}


# ------------------------------------------------------------------ admin helpers


def _require_admin():
	if "System Manager" not in frappe.get_roles() and frappe.session.user != "Administrator":
		frappe.throw(_("Only a System Manager can manage company access."), frappe.PermissionError)


@frappe.whitelist(methods=["POST"])
def bulk_grant(users, companies, default_company: str | None = None, replace: int = 0):
	"""Grant one or more companies to one or more users (creates/updates Company User Access)."""
	_require_admin()
	users = frappe.parse_json(users) if isinstance(users, str) else users
	companies = frappe.parse_json(companies) if isinstance(companies, str) else companies
	if not users or not companies:
		frappe.throw(_("Select at least one user and one company."))

	done = []
	for user in users:
		if user in ("Administrator", "Guest"):
			continue
		if frappe.db.exists(ACCESS, user):
			doc = frappe.get_doc(ACCESS, user)
		else:
			doc = frappe.new_doc(ACCESS)
			doc.user = user
			doc.enabled = 1
		current = [] if int(replace or 0) else [r.company for r in doc.companies]
		doc.set("companies", [])
		for c in dict.fromkeys(current + list(companies)):
			doc.append("companies", {"company": c})
		if default_company and default_company in [r.company for r in doc.companies]:
			doc.default_company = default_company
		elif doc.default_company not in [r.company for r in doc.companies]:
			doc.default_company = doc.companies[0].company
		doc.save(ignore_permissions=True)
		done.append(user)
	reset_memo()
	return {"updated": done}


@frappe.whitelist(methods=["POST"])
def resync_all():
	"""Re-apply User Permissions for every managed user (e.g. after changing isolation mode)."""
	_require_admin()
	out = {}
	from alphax_company_hub.dimensions import sync_all_for_user

	for user in frappe.get_all(ACCESS, filters={"enabled": 1}, pluck="name"):
		out[user] = sync_user_permissions(user)
		sync_all_for_user(user)
	return out
