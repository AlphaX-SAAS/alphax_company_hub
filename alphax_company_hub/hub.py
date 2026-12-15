"""Core logic for AlphaX Company Hub.

Everything that decides "which company is this user working in", "which companies may they
use", "which workspaces does that company show" and "which User Permissions enforce it"
lives here, so the API, boot, guard and desktop wrapper all share one source of truth.
"""

from __future__ import annotations

import frappe
from frappe import _

GROUP = "__group__"  # sentinel stored as the active company for consolidated (group) view
ACTIVE_KEY = "company_hub_active"
GROUP_ROLE = "Company Hub Group Manager"
SETTINGS = "Company Hub Settings"
ACCESS = "Company User Access"
WS_MAP = "Company Workspace Map"
VIS_CACHE = "company_hub_visibility"  # redis hash, keyed by company


# ---------------------------------------------------------------- per-request memo


def _memo() -> dict:
	if not hasattr(frappe.local, "company_hub_memo"):
		frappe.local.company_hub_memo = {}
	return frappe.local.company_hub_memo


def reset_memo():
	if hasattr(frappe.local, "company_hub_memo"):
		frappe.local.company_hub_memo = {}


# ---------------------------------------------------------------- settings


def get_settings():
	memo = _memo()
	if "settings" not in memo:
		try:
			memo["settings"] = frappe.get_cached_doc(SETTINGS)
		except Exception:
			memo["settings"] = None
	return memo["settings"]


def is_enabled() -> bool:
	s = get_settings()
	return bool(s and s.enabled)


def isolation_mode() -> str:
	s = get_settings()
	return (s and s.isolation_mode) or "Allowed Companies"


# ---------------------------------------------------------------- access records


def get_access(user: str | None = None):
	"""Return the enabled Company User Access record for a user, or None (user not managed)."""
	user = user or frappe.session.user
	memo = _memo()
	key = ("access", user)
	if key not in memo:
		doc = None
		if frappe.db.exists(ACCESS, user):
			d = frappe.get_cached_doc(ACCESS, user)
			if d.enabled:
				doc = d
		memo[key] = doc
	return memo[key]


def is_group_user(user: str | None = None) -> bool:
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	access = get_access(user)
	if access and access.group_manager:
		return True
	roles = frappe.get_roles(user)
	if GROUP_ROLE in roles:
		return True
	s = get_settings()
	if s and s.system_managers_are_group and "System Manager" in roles:
		return True
	return False


def all_companies() -> list[str]:
	return frappe.get_all("Company", pluck="name", order_by="lft asc, name asc")


def get_allowed_companies(user: str | None = None) -> list[str]:
	"""Companies the user may switch to.

	Managed users: the companies on their access record (all companies for group managers).
	Unmanaged users: whatever Company records their existing permissions let them read.
	"""
	user = user or frappe.session.user
	memo = _memo()
	key = ("allowed", user)
	if key in memo:
		return memo[key]

	companies: list[str]
	if is_group_user(user):
		companies = all_companies()
	else:
		access = get_access(user)
		if access:
			valid = set(all_companies())
			companies = [r.company for r in access.companies if r.company in valid]
		else:
			companies = frappe.get_list("Company", pluck="name", order_by="lft asc, name asc", user=user)
	memo[key] = companies
	return companies


# ---------------------------------------------------------------- active company


def get_active_company(user: str | None = None) -> str | None:
	"""The company the user is working in, or GROUP for consolidated view, or None."""
	user = user or frappe.session.user
	if user == "Guest":
		return None
	memo = _memo()
	key = ("active", user)
	if key in memo:
		return memo[key]

	allowed = get_allowed_companies(user)
	value = frappe.defaults.get_user_default(ACTIVE_KEY, user=user)
	if isinstance(value, (list, tuple)):
		value = value[0] if value else None

	if value == GROUP and is_group_user(user):
		result = GROUP
	elif value and value in allowed:
		result = value
	else:
		access = get_access(user)
		fallback = None
		if access and access.default_company in allowed:
			fallback = access.default_company
		if not fallback:
			current = frappe.defaults.get_user_default("Company", user=user)
			if current in allowed:
				fallback = current
		if not fallback and allowed:
			fallback = allowed[0]
		result = fallback

	memo[key] = result
	return result


def get_transaction_company(user: str | None = None) -> str | None:
	"""Company new transactions should default to (a real company even in group view)."""
	active = get_active_company(user)
	if active and active != GROUP:
		return active
	s = get_settings()
	if s and s.group_default_company:
		return s.group_default_company
	return frappe.defaults.get_user_default("Company", user=user or frappe.session.user)


def set_active_company(company: str, user: str | None = None) -> str:
	user = user or frappe.session.user
	if company == GROUP:
		if not is_group_user(user):
			frappe.throw(_("Group view is only available to group managers."), frappe.PermissionError)
	elif company not in get_allowed_companies(user):
		frappe.throw(
			_("You do not have access to company {0}.").format(frappe.bold(company)), frappe.PermissionError
		)

	frappe.defaults.set_user_default(ACTIVE_KEY, company, user)

	txn_company = company if company != GROUP else None
	if company == GROUP:
		s = get_settings()
		txn_company = (s and s.group_default_company) or None

	if txn_company:
		# lower-case key = the user default every ERPNext form and report reads for "Company"
		frappe.defaults.set_user_default("company", txn_company, user)

	access = get_access(user)
	if access and isolation_mode() == "Active Company Only" and not is_group_user(user):
		sync_user_permissions(user, active=company)
	elif txn_company:
		_set_default_permission(user, txn_company)

	reset_memo()
	try:
		from alphax_company_hub.dimensions import reconcile

		reconcile(user, company_changed=True)
	except Exception:
		frappe.log_error(title="Company Hub: dimension reconcile after company switch failed")
	reset_memo()
	frappe.clear_cache(user=user)
	return company


# ---------------------------------------------------------------- user permissions


def sync_user_permissions(user: str, active: str | None = None) -> dict:
	"""Make the user's Company User Permissions match their access record.

	Company Hub owns every `allow = Company` User Permission of a managed user:
	- group managers: none (full access across the group)
	- "Allowed Companies" mode: one apply-to-all permission per allowed company
	- "Active Company Only" mode: a single permission for the active company
	"""
	access = frappe.get_doc(ACCESS, user) if frappe.db.exists(ACCESS, user) else None
	if not access or not access.enabled:
		return {"added": [], "removed": [], "skipped": True}

	reset_memo()
	group = bool(access.group_manager)
	valid = set(all_companies())
	allowed = [r.company for r in access.companies if r.company in valid]

	if group:
		target: set[str] = set()
	elif isolation_mode() == "Active Company Only":
		chosen = active if active in allowed else None
		if not chosen:
			current = frappe.defaults.get_user_default(ACTIVE_KEY, user=user)
			chosen = current if current in allowed else (
				access.default_company if access.default_company in allowed else (allowed[0] if allowed else None)
			)
		target = {chosen} if chosen else set()
	else:
		target = set(allowed)

	existing = frappe.get_all(
		"User Permission",
		filters={"user": user, "allow": "Company"},
		fields=["name", "for_value", "apply_to_all_doctypes", "applicable_for"],
	)

	removed, added = [], []
	have = set()
	for up in existing:
		keep = up.for_value in target and up.apply_to_all_doctypes and not up.applicable_for
		if keep and up.for_value not in have:
			have.add(up.for_value)
			continue
		frappe.delete_doc("User Permission", up.name, ignore_permissions=True, force=True)
		removed.append(up.for_value)

	for company in sorted(target - have):
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": user,
				"allow": "Company",
				"for_value": company,
				"apply_to_all_doctypes": 1,
				"is_default": 0,
			}
		).insert(ignore_permissions=True)
		added.append(company)

	# group role follows the access record
	_sync_group_role(user, group)

	default = None
	if target:
		current = frappe.defaults.get_user_default(ACTIVE_KEY, user=user)
		default = current if current in target else (
			access.default_company if access.default_company in target else sorted(target)[0]
		)
		_set_default_permission(user, default)
		frappe.defaults.set_user_default("company", default, user)
		if current not in target and current != GROUP:
			frappe.defaults.set_user_default(ACTIVE_KEY, default, user)

	reset_memo()
	frappe.clear_cache(user=user)
	return {"added": added, "removed": removed, "default": default, "skipped": False}


def release_user(user: str, remove_permissions: bool = False):
	"""Stop managing a user. Company User Permissions are kept unless explicitly asked, because
	removing them would silently widen the user's data access."""
	if remove_permissions:
		for name in frappe.get_all("User Permission", filters={"user": user, "allow": "Company"}, pluck="name"):
			frappe.delete_doc("User Permission", name, ignore_permissions=True, force=True)
	_sync_group_role(user, False)
	frappe.defaults.clear_user_default(ACTIVE_KEY, user)
	frappe.clear_cache(user=user)


def _set_default_permission(user: str, company: str):
	"""Flag `company` as the user's default Company permission so every new form defaults to it."""
	rows = frappe.get_all(
		"User Permission", filters={"user": user, "allow": "Company"}, fields=["name", "for_value", "is_default"]
	)
	changed = False
	for r in rows:
		want = 1 if r.for_value == company else 0
		if int(r.is_default or 0) != want:
			frappe.db.set_value("User Permission", r.name, "is_default", want, update_modified=False)
			changed = True
	if changed:
		frappe.cache.hdel("user_permissions", user)


def _sync_group_role(user: str, group: bool):
	if user in ("Administrator", "Guest") or not frappe.db.exists("Role", GROUP_ROLE):
		return
	has = frappe.db.exists("Has Role", {"parent": user, "parenttype": "User", "role": GROUP_ROLE})
	if group and not has:
		u = frappe.get_doc("User", user)
		u.flags.ignore_permissions = True
		u.append("roles", {"role": GROUP_ROLE})
		u.save(ignore_permissions=True)
	elif not group and has:
		frappe.db.delete("Has Role", {"parent": user, "parenttype": "User", "role": GROUP_ROLE})


# ---------------------------------------------------------------- workspace visibility


def get_company_visibility(company: str) -> dict | None:
	"""Which workspaces/modules a company shows. None means "no restriction"."""
	memo = _memo()
	key = ("vis", company)
	if key in memo:
		return memo[key]

	cached = frappe.cache.hget(VIS_CACHE, company)
	if cached is None:
		cached = _build_visibility(company)
		frappe.cache.hset(VIS_CACHE, company, cached or {"unrestricted": 1})
	if cached and cached.get("unrestricted"):
		cached = None
	memo[key] = cached
	return cached


def _build_visibility(company: str) -> dict | None:
	s = get_settings()
	always = [r.workspace for r in (s.always_visible if s else [])]
	if frappe.db.exists(WS_MAP, {"company": company, "enabled": 1}):
		m = frappe.get_doc(WS_MAP, {"company": company, "enabled": 1})
		names = {r.workspace for r in m.workspaces} | set(always)
		if m.landing_workspace:
			names.add(m.landing_workspace)
		return {
			"workspaces": sorted(n for n in names if n),
			"modules": sorted({r.module for r in m.modules if r.module}),
			"landing": m.landing_workspace,
			"color": m.badge_color,
		}
	if s and s.unmapped_company_behaviour == "Show Only Always-Visible":
		return {"workspaces": sorted(always), "modules": [], "landing": None, "color": None}
	return None


def get_visibility(user: str | None = None) -> dict | None:
	user = user or frappe.session.user
	if not is_enabled() or user in ("Guest",):
		return None
	active = get_active_company(user)
	if not active or active == GROUP:
		return None
	return get_company_visibility(active)


def is_workspace_hidden(ws, user: str | None = None) -> bool:
	"""`ws` is a Workspace doc or a dict with name/title/module/parent_page/for_user."""
	user = user or frappe.session.user
	vis = get_visibility(user)
	if not vis:
		return False
	get = ws.get if hasattr(ws, "get") else (lambda k, d=None: getattr(ws, k, d))
	if get("for_user") and get("for_user") == user:
		return False  # the user's own private pages always stay
	allowed = set(vis["workspaces"])
	if get("name") in allowed or get("title") in allowed:
		return False
	if get("parent_page") and get("parent_page") in allowed:
		return False
	if get("module") and get("module") in set(vis["modules"]):
		return False
	return True


def get_hidden_workspaces(user: str | None = None) -> list[str]:
	user = user or frappe.session.user
	if not get_visibility(user):
		return []
	rows = frappe.get_all(
		"Workspace", fields=["name", "title", "module", "parent_page", "for_user"], ignore_permissions=True
	)
	hidden = set()
	for r in rows:
		if is_workspace_hidden(r, user):
			hidden.add(r.name)
			if r.title:
				hidden.add(r.title)
	return sorted(hidden)


def clear_visibility_cache():
	frappe.cache.delete_key(VIS_CACHE)
	frappe.cache.delete_key("bootinfo")
	reset_memo()
