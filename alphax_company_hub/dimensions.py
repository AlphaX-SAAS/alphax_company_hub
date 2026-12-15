"""Working-context dimensions: Cost Center, Branch, Department, Project, accounting dimensions...

For each enabled dimension a user works in one of three modes:
  Single   - one value: it becomes the default on new transactions (and, if enforced, the only value)
  Multiple - several values: the first is the default; if enforced, records are limited to the set
  All      - no default; if enforced, limited to the values allowed on the user's access record

The selection is stored per user as a user default (`company_hub_dim:<DocType>`), follows the
active company for company-bound dimensions (Cost Center, Department, Project...), and is
reconciled whenever the company changes.
"""

from __future__ import annotations

import json

import frappe
from frappe import _

from alphax_company_hub.hub import ACCESS, GROUP, get_active_company, get_settings, reset_memo

KEY_PREFIX = "company_hub_dim:"
MODES = ("Single", "Multiple", "All")
STANDARD_DIMENSIONS = ("Cost Center", "Branch", "Department", "Project")


# ------------------------------------------------------------------ configuration


def get_config() -> list:
	s = get_settings()
	if not s or not s.enabled:
		return []
	return [d for d in (s.get("dimensions") or []) if d.enabled and frappe.db.exists("DocType", d.dimension)]


def get_dim(doctype: str):
	for d in get_config():
		if d.dimension == doctype:
			return d
	frappe.throw(_("{0} is not an enabled working-context dimension.").format(_(doctype)))


def allowed_modes(d) -> list[str]:
	out = [m for m, flag in (("Single", d.allow_single), ("Multiple", d.allow_multiple), ("All", d.allow_all)) if flag]
	return out or ["All"]


def company_field(doctype: str) -> str | None:
	meta = frappe.get_meta(doctype)
	df = meta.get_field("company")
	return "company" if df and df.fieldtype == "Link" and df.options == "Company" else None


def fieldname(doctype: str) -> str:
	return frappe.scrub(doctype)


# ------------------------------------------------------------------ values a user may pick


def can_use(doctype: str, user: str | None = None) -> bool:
	"""Same rule as ERPNext link fields: select or read permission on the dimension."""
	user = user or frappe.session.user
	return bool(frappe.has_permission(doctype, "select", user=user) or frappe.has_permission(doctype, "read", user=user))


def user_allowed_values(doctype: str, user: str | None = None) -> list[str] | None:
	"""Values on the user's access record for this dimension; None = unrestricted."""
	user = user or frappe.session.user
	if not frappe.db.exists(ACCESS, user):
		return None
	acc = frappe.get_cached_doc(ACCESS, user)
	if not acc.enabled:
		return None
	vals = [r.value for r in acc.get("dimension_values") or [] if r.dimension == doctype and r.value]
	return vals or None


def _base_filters(doctype: str, company: str | None) -> dict:
	meta = frappe.get_meta(doctype)
	f = {}
	if meta.has_field("is_group"):
		f["is_group"] = 0  # only postable leaves can sit on a transaction
	if meta.has_field("disabled"):
		f["disabled"] = 0
	if meta.has_field("enabled"):
		f["enabled"] = 1
	cf = company_field(doctype)
	if cf and company and company != GROUP:
		f[cf] = company
	return f


@frappe.whitelist()
def get_options(dimension: str, txt: str | None = None, limit: int = 50):
	"""Values for the switcher dialog: permitted, active company, allowed list, search text."""
	d = get_dim(dimension)
	user = frappe.session.user
	if not can_use(d.dimension, user):
		return []
	filters = _base_filters(d.dimension, get_active_company(user))
	allowed = user_allowed_values(d.dimension, user)
	if allowed is not None:
		filters["name"] = ["in", allowed]
	or_filters = None
	if txt:
		meta = frappe.get_meta(d.dimension)
		or_filters = {"name": ["like", f"%{txt}%"]}
		title = meta.get_title_field()
		if title and title != "name":
			or_filters[title] = ["like", f"%{txt}%"]
	names = frappe.get_list(
		d.dimension, filters=filters, or_filters=or_filters, pluck="name", limit_page_length=int(limit),
		order_by="name asc",
	)
	return [{"value": n, "description": ""} for n in names]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def link_query(doctype, txt, searchfield, start, page_len, filters):
	"""Search query for the Single picker - same rules as get_options."""
	dimension = (filters or {}).get("dimension") or doctype
	rows = get_options(dimension, txt, limit=int(page_len or 20) + int(start or 0))
	return [(r["value"],) for r in rows][int(start or 0):]


def _valid_values(d, values: list[str], user: str) -> list[str]:
	if not values or not can_use(d.dimension, user):
		return []
	filters = _base_filters(d.dimension, get_active_company(user))
	filters["name"] = ["in", values]
	ok = set(frappe.get_list(d.dimension, filters=filters, pluck="name", limit_page_length=0, user=user))
	allowed = user_allowed_values(d.dimension, user)
	if allowed is not None:
		ok &= set(allowed)
	return [v for v in values if v in ok]


# ------------------------------------------------------------------ state


def get_state(doctype: str, user: str | None = None) -> dict:
	user = user or frappe.session.user
	raw = frappe.defaults.get_user_default(KEY_PREFIX + doctype, user=user)
	if isinstance(raw, (list, tuple)):
		raw = raw[0] if raw else None
	try:
		state = json.loads(raw) if raw else None
	except Exception:
		state = None
	if not state:
		d = next((x for x in get_config() if x.dimension == doctype), None)
		mode = (d and d.default_mode) or "All"
		if d and mode not in allowed_modes(d):
			mode = allowed_modes(d)[0]
		state = {"mode": mode, "values": []}
	return state


def get_all_states(user: str | None = None) -> list[dict]:
	user = user or frappe.session.user
	out = []
	for d in get_config():
		if not can_use(d.dimension, user):
			continue  # e.g. Branch for a user without HR roles: nothing to pick, so not shown
		st = get_state(d.dimension, user)
		out.append(
			{
				"dimension": d.dimension,
				"label": d.label or d.dimension,
				"fieldname": fieldname(d.dimension),
				"show_in_switcher": int(d.show_in_switcher or 0),
				"modes": allowed_modes(d),
				"mode": st["mode"],
				"values": st.get("values") or [],
				"enforce": int(d.enforce or 0),
				"company_bound": int(bool(company_field(d.dimension))),
			}
		)
	return out


@frappe.whitelist(methods=["POST"])
def set_dimension(dimension: str, mode: str, values=None):
	user = frappe.session.user
	values = frappe.parse_json(values) if isinstance(values, str) and values.startswith("[") else (
		[values] if isinstance(values, str) and values else (values or [])
	)
	apply(user, dimension, mode, values, strict=True)
	frappe.clear_cache(user=user)
	return get_state(dimension, user)


def apply(user: str, dimension: str, mode: str, values: list[str], strict: bool = True):
	d = get_dim(dimension)
	if mode not in MODES or mode not in allowed_modes(d):
		frappe.throw(_("{0} mode is not allowed for {1}.").format(_(mode), _(d.label or d.dimension)))

	values = list(dict.fromkeys(values or []))
	valid = _valid_values(d, values, user)
	if strict and len(valid) != len(values):
		bad = [v for v in values if v not in valid]
		frappe.throw(
			_("You cannot select {0} for {1}.").format(", ".join(frappe.bold(b) for b in bad), _(d.label or d.dimension)),
			frappe.PermissionError,
		)
	if mode == "Single":
		if len(valid) != 1:
			frappe.throw(_("Pick exactly one {0}.").format(_(d.label or d.dimension)))
	elif mode == "Multiple":
		if not valid:
			frappe.throw(_("Pick at least one {0}.").format(_(d.label or d.dimension)))
	else:
		valid = []

	frappe.defaults.set_user_default(KEY_PREFIX + d.dimension, json.dumps({"mode": mode, "values": valid}), user)
	_apply_default(user, d, valid)
	if d.enforce:
		sync_enforcement(user, d, mode, valid)
	reset_memo()


def _apply_default(user: str, d, values: list[str]):
	key = fieldname(d.dimension)
	if d.set_transaction_default and values:
		frappe.defaults.set_user_default(key, values[0], user)
	else:
		frappe.defaults.clear_user_default(key, user)


def sync_enforcement(user: str, d, mode: str, values: list[str]):
	"""Company Hub owns `allow = <dimension>` User Permissions of managed users when enforced."""
	if not frappe.db.exists(ACCESS, user) or user == "Administrator":
		return
	acc = frappe.get_doc(ACCESS, user)
	if not acc.enabled or acc.group_manager:
		target: set[str] = set()
	elif mode in ("Single", "Multiple"):
		target = set(values)
	else:
		target = set(user_allowed_values(d.dimension, user) or [])

	existing = frappe.get_all(
		"User Permission", {"user": user, "allow": d.dimension},
		["name", "for_value", "apply_to_all_doctypes", "applicable_for"],
	)
	have = set()
	for up in existing:
		if up.for_value in target and up.apply_to_all_doctypes and not up.applicable_for and up.for_value not in have:
			have.add(up.for_value)
			continue
		frappe.delete_doc("User Permission", up.name, ignore_permissions=True, force=True)
	for v in sorted(target - have):
		frappe.get_doc(
			{"doctype": "User Permission", "user": user, "allow": d.dimension, "for_value": v,
			 "apply_to_all_doctypes": 1, "is_default": 0}
		).insert(ignore_permissions=True)

	primary = values[0] if values else None
	for r in frappe.get_all("User Permission", {"user": user, "allow": d.dimension}, ["name", "for_value", "is_default"]):
		want = 1 if (primary and r.for_value == primary and d.set_transaction_default) else 0
		if int(r.is_default or 0) != want:
			frappe.db.set_value("User Permission", r.name, "is_default", want, update_modified=False)
	frappe.cache.hdel("user_permissions", user)


# ------------------------------------------------------------------ company change + access change


def reconcile(user: str, company_changed: bool = False):
	"""Drop selections that no longer fit (other company, removed from allowed list, disabled)."""
	for d in get_config():
		if not can_use(d.dimension, user):
			continue
		st = get_state(d.dimension, user)
		vals = st.get("values") or []
		mode = st["mode"] if st["mode"] in allowed_modes(d) else allowed_modes(d)[0]
		valid = _valid_values(d, vals, user) if vals else []
		if mode != "All" and not valid:
			# nothing left (e.g. company switched): prefer All, else the first value now available
			if "All" in allowed_modes(d):
				mode = "All"
			else:
				valid = _first_value(d, user)
				if not valid:
					continue
		if mode == "Single":
			valid = valid[:1]
		if mode == st["mode"] and valid == vals and not company_changed and not d.enforce:
			continue
		try:
			apply(user, d.dimension, mode, valid, strict=False)
		except Exception:
			frappe.log_error(title=f"Company Hub: could not reconcile {d.dimension} for {user}")


def _first_value(d, user: str) -> list[str]:
	filters = _base_filters(d.dimension, get_active_company(user))
	allowed = user_allowed_values(d.dimension, user)
	if allowed is not None:
		filters["name"] = ["in", allowed]
	if not can_use(d.dimension, user):
		return []
	first = frappe.get_list(d.dimension, filters=filters, pluck="name", limit_page_length=1, order_by="name asc", user=user)
	return first[:1]


def sync_all_for_user(user: str):
	"""Re-apply every dimension for a user (access record saved, settings changed)."""
	if not get_config():
		return
	reconcile(user, company_changed=True)


# ------------------------------------------------------------------ seed


def seed_dimensions(settings):
	"""Add the standard dimensions and every ERPNext accounting dimension (idempotent)."""
	have = {d.dimension for d in settings.get("dimensions") or []}
	candidates = list(STANDARD_DIMENSIONS)
	if frappe.db.table_exists("Accounting Dimension"):
		candidates += frappe.get_all("Accounting Dimension", {"disabled": 0}, pluck="document_type")
	changed = False
	for dt in candidates:
		if dt in have or not frappe.db.exists("DocType", dt):
			continue
		settings.append(
			"dimensions",
			{
				"dimension": dt,
				"label": dt,
				"enabled": 1 if dt in ("Cost Center", "Branch", "Department") else 0,
				"show_in_switcher": 1,
				"allow_single": 1,
				"allow_multiple": 1,
				"allow_all": 1,
				"default_mode": "All",
				"set_transaction_default": 1,
				"enforce": 0,
				"company_field": company_field(dt),
			},
		)
		changed = True
	for d in settings.get("dimensions") or []:
		if frappe.db.exists("DocType", d.dimension):
			d.company_field = company_field(d.dimension)
	return changed
