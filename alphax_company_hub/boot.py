import copy

import frappe

from alphax_company_hub import __version__
from alphax_company_hub.hub import (
	GROUP,
	get_active_company,
	get_allowed_companies,
	get_company_visibility,
	get_hidden_workspaces,
	get_settings,
	get_transaction_company,
	get_visibility,
	is_enabled,
	is_group_user,
)


def boot_session(bootinfo):
	if frappe.session.user == "Guest":
		return
	try:
		bootinfo.company_hub = get_hub_context()
	except Exception:
		frappe.log_error(title="Company Hub: boot failed")
		return
	try:
		hidden = filter_v16_navigation(bootinfo)
		bootinfo.company_hub["hidden_modules"] = hidden
	except Exception:
		frappe.log_error(title="Company Hub: v16 navigation filter failed")


def filter_v16_navigation(bootinfo, user: str | None = None) -> list[str]:
	"""v16 navigates by module sidebars (app rail / dock), not only workspaces.

	`Workspace.is_permitted` has already emptied the `workspaces` list of module sidebars whose
	workspaces are not mapped. Here a module is hidden from the rail when it owns public
	workspaces and none of them survived (and it is not mapped as a module). Module sidebars
	themselves are kept so direct routes still resolve; records stay protected by User
	Permissions. No-op on v15 (no `module_sidebars` in boot).
	"""
	user = user or frappe.session.user
	sidebars = bootinfo.get("module_sidebars")
	vis = get_visibility(user)
	if not sidebars or not isinstance(sidebars, dict) or not vis:
		return []

	modules_with_ws = set(
		frappe.get_all("Workspace", filters={"public": 1}, pluck="module", distinct=True, ignore_permissions=True)
	)
	visible = set(vis.get("modules") or [])
	for key, sb in sidebars.items():
		if (sb or {}).get("workspaces"):
			visible.add((sb or {}).get("module") or key)

	hidden = sorted(
		key
		for key, sb in sidebars.items()
		if ((sb or {}).get("module") or key) in modules_with_ws and ((sb or {}).get("module") or key) not in visible
	)
	if not hidden:
		return []
	hidden_set = set(hidden)

	def is_hidden_entry(d):
		return isinstance(d, dict) and d.get("link_type") == "Sidebar" and d.get("link_to") in hidden_set

	if bootinfo.get("app_data"):
		app_data = copy.deepcopy(bootinfo.app_data)
		for app in app_data:
			if isinstance(app, dict) and app.get("dock"):
				app["dock"] = [d for d in app["dock"] if not is_hidden_entry(d)]
		bootinfo.app_data = app_data

	if isinstance(bootinfo.get("dock"), dict):
		dock = copy.deepcopy(bootinfo.dock)
		for rows in dock.values():
			for d in rows or []:
				if is_hidden_entry(d):
					d["hidden"] = 1
		bootinfo.dock = dock

	if bootinfo.get("home_shell") in hidden_set:
		landing = vis.get("landing")
		landing_module = landing and frappe.db.get_value("Workspace", landing, "module")
		if landing_module in sidebars and landing_module not in hidden_set:
			bootinfo.home_shell = landing_module
		else:
			for key in sidebars:
				if key not in hidden_set and (sidebars[key] or {}).get("workspaces"):
					bootinfo.home_shell = key
					break
	return hidden


def get_hub_context(user: str | None = None) -> dict:
	user = user or frappe.session.user
	if not is_enabled():
		return {"enabled": 0, "version": __version__}

	s = get_settings()
	allowed = get_allowed_companies(user)
	active = get_active_company(user)
	group = is_group_user(user)

	meta = {}
	if allowed:
		for c in frappe.get_all(
			"Company",
			filters={"name": ["in", allowed]},
			fields=["name", "abbr", "default_currency", "company_name_in_arabic as name_ar"]
			if frappe.get_meta("Company").has_field("company_name_in_arabic")
			else ["name", "abbr", "default_currency"],
		):
			vis = get_company_visibility(c.name) or {}
			meta[c.name] = {
				"abbr": c.abbr,
				"currency": c.default_currency,
				"name_ar": c.get("name_ar"),
				"color": vis.get("color"),
				"landing": vis.get("landing"),
			}

	return {
		"enabled": 1,
		"version": __version__,
		**get_group_sites(user),
		"dimensions": _dimension_states(user),
		"active": active,
		"is_group_view": int(active == GROUP),
		"group_key": GROUP,
		"transaction_company": get_transaction_company(user),
		"companies": [{"name": c, **meta.get(c, {})} for c in allowed],
		"is_group_user": int(group),
		"hidden_workspaces": get_hidden_workspaces(user),
		"hide_for_workspace_managers": int(bool(s and s.hide_for_workspace_managers)),
		"show_when_single": int(bool(s and s.show_switcher_when_single)),
		"isolation_mode": (s and s.isolation_mode) or "Allowed Companies",
		"is_admin": int("System Manager" in frappe.get_roles(user)),
	}


def get_group_sites(user: str) -> dict:
	"""Other sites of the group this user may open (multi-site deployments only)."""
	import json

	from alphax_company_hub.federation.common import mode, site_label

	m = mode()
	out = {"deployment_mode": m, "site_label": site_label(), "sites": [], "current_site": None}
	try:
		if m == "Hub":
			from alphax_company_hub.federation.hub import get_user_sites

			out["sites"] = get_user_sites(user)
			out["current_site"] = "__hub__"
		elif m == "Member":
			s = get_settings()
			directory = json.loads((s and s.group_directory) or "{}")
			allowed = set((directory.get("users") or {}).get(user) or [])
			here = frappe.utils.get_url().rstrip("/")
			sites = []
			for site in directory.get("sites") or []:
				is_here = (site.get("url") or "").rstrip("/") == here
				if site.get("name") in allowed or is_here:
					sites.append(site)
					if is_here:
						out["current_site"] = site.get("name")
			out["sites"] = sites if len(sites) > 1 else []
	except Exception:
		frappe.log_error(title="Company Hub: group sites")
	return out


def _dimension_states(user):
	try:
		from alphax_company_hub.dimensions import get_all_states

		return get_all_states(user)
	except Exception:
		frappe.log_error(title="Company Hub: dimension boot")
		return []
