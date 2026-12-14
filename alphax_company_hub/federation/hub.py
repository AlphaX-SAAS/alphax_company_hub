"""Hub (parent company site) side of a multi-site group."""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import add_to_date, get_datetime, get_first_day, getdate, now_datetime, nowdate

from alphax_company_hub.federation.common import (
	CALLBACK,
	SSO_START,
	RemoteError,
	base_url,
	call,
	is_hub,
	site_label,
)

MEMBER = "Group Member Site"
CACHE_MINUTES = 60


def _member(name):
	doc = frappe.get_doc(MEMBER, name)
	if not doc.api_key or not doc.get_password("api_secret", raise_exception=False):
		frappe.throw(_("Enter the API key and secret of {0} first.").format(doc.site_label))
	return doc


def _call(doc, method, data=None, timeout=20):
	return call(doc.site_url, method, doc.api_key, doc.get_password("api_secret"), data, timeout)


def _require_admin():
	if "System Manager" not in frappe.get_roles():
		frappe.throw(_("Not permitted"), frappe.PermissionError)


# ------------------------------------------------------------------ connection + sync


@frappe.whitelist(methods=["POST"])
def test_connection(member):
	_require_admin()
	doc = _member(member)
	try:
		info = _call(doc, "alphax_company_hub.federation.member.ping")
	except RemoteError as e:
		_mark(doc, "Error", str(e))
		frappe.throw(str(e))
	_apply_info(doc, info)
	_mark(doc, "Connected", None)
	return info


@frappe.whitelist(methods=["POST"])
def sync_now(member=None):
	_require_admin()
	names = [member] if member else frappe.get_all(MEMBER, {"enabled": 1}, pluck="name")
	return {n: sync_member(n) for n in names}


def scheduled_sync():
	if not is_hub():
		return
	for name in frappe.get_all(MEMBER, {"enabled": 1}, pluck="name"):
		try:
			sync_member(name)
		except Exception:
			frappe.log_error(title=f"Company Hub: sync of {name} failed")
		frappe.db.commit()


def sync_member(name, from_date=None, to_date=None) -> dict:
	"""Pull company list + KPI snapshot, push the group directory. Never raises for remote errors."""
	doc = _member(name)
	to_date = getdate(to_date or nowdate())
	from_date = getdate(from_date or get_first_day(to_date))
	try:
		info = _call(doc, "alphax_company_hub.federation.member.ping")
		_apply_info(doc, info)
		snap = _call(
			doc,
			"alphax_company_hub.federation.member.get_snapshot",
			{"from_date": str(from_date), "to_date": str(to_date)},
			timeout=60,
		)
		_call(doc, "alphax_company_hub.federation.member.set_directory", {"directory": build_directory(doc.name)})
	except RemoteError as e:
		_mark(doc, "Error", str(e))
		return {"status": "Error", "error": str(e)}

	doc.db_set(
		{
			"snapshot_json": json.dumps(snap, default=str),
			"snapshot_from": from_date,
			"snapshot_to": to_date,
			"last_sync": now_datetime(),
			"status": "Connected",
			"last_error": None,
		},
		update_modified=False,
	)
	return {"status": "Connected", "companies": len(snap.get("rows") or [])}


def _apply_info(doc, info):
	doc.set("companies", [])
	for c in info.get("companies") or []:
		doc.append(
			"companies",
			{"company": c.get("name"), "abbr": c.get("abbr"), "currency": c.get("default_currency"),
			 "parent_company": c.get("parent_company")},
		)
	doc.remote_version = f"{info.get('app_version')} / Frappe {info.get('frappe_version')}"
	doc.flags.ignore_permissions = True
	doc.flags.from_sync = True
	doc.save(ignore_permissions=True)


def _mark(doc, status, error):
	doc.db_set({"status": status, "last_error": (error or "")[:1000] or None}, update_modified=False)


# ------------------------------------------------------------------ single sign-on


@frappe.whitelist(methods=["POST"])
def setup_sso(member):
	"""Register the member as an OAuth client of this hub and configure its login button."""
	_require_admin()
	doc = _member(member)
	redirect = base_url(doc.site_url) + CALLBACK

	client = frappe.get_doc("OAuth Client", doc.oauth_client) if doc.oauth_client and frappe.db.exists(
		"OAuth Client", doc.oauth_client
	) else frappe.new_doc("OAuth Client")
	client.app_name = f"Company Hub - {doc.site_label}"
	client.scopes = "openid all"
	client.redirect_uris = redirect
	client.default_redirect_uri = redirect
	client.skip_authorization = 1
	client.grant_type = "Authorization Code"
	client.response_type = "Code"
	if client.meta.has_field("token_endpoint_auth_method"):  # v16
		client.token_endpoint_auth_method = "Client Secret Post"
	client.save(ignore_permissions=True)

	try:
		res = _call(
			doc,
			"alphax_company_hub.federation.member.configure_sso",
			{"hub_url": frappe.utils.get_url(), "client_id": client.client_id,
			 "client_secret": client.client_secret, "hub_label": site_label()},
		)
	except RemoteError as e:
		_mark(doc, "Error", str(e))
		frappe.throw(str(e))

	doc.db_set({"oauth_client": client.name, "sso_enabled": 1}, update_modified=False)
	return res


# ------------------------------------------------------------------ directory + switcher


def _site_entry(doc) -> dict:
	return {
		"name": doc.name,
		"label": doc.site_label,
		"url": base_url(doc.site_url),
		"open_url": base_url(doc.site_url) + SSO_START,
		"companies": [r.company for r in doc.companies],
	}


def hub_entry() -> dict:
	return {"name": "__hub__", "label": site_label(), "url": frappe.utils.get_url(),
			"open_url": frappe.utils.get_url("/app"), "is_hub": 1}


def sites_for_user(user: str) -> list[str]:
	"""Member site names a user may open (group managers: all)."""
	from alphax_company_hub.hub import ACCESS, is_group_user

	enabled = frappe.get_all(MEMBER, {"enabled": 1}, pluck="name", order_by="site_label asc")
	if is_group_user(user):
		return enabled
	if not frappe.db.exists(ACCESS, user):
		return []
	acc = frappe.get_doc(ACCESS, user)
	if not acc.enabled:
		return []
	return [r.site for r in acc.get("member_sites") or [] if r.site in enabled]


def build_directory(for_member: str | None = None) -> dict:
	from alphax_company_hub.hub import ACCESS

	sites = [hub_entry()] + [_site_entry(frappe.get_doc(MEMBER, n)) for n in frappe.get_all(
		MEMBER, {"enabled": 1}, pluck="name", order_by="site_label asc")]
	users = {}
	candidates = set(frappe.get_all(ACCESS, {"enabled": 1}, pluck="name"))
	candidates |= set(frappe.get_all("Has Role", {"role": "Company Hub Group Manager", "parenttype": "User"},
									 pluck="parent"))
	for user in candidates:
		allowed = sites_for_user(user)
		if for_member and for_member not in allowed:
			continue
		users[user] = ["__hub__"] + allowed
	return {"hub_url": frappe.utils.get_url(), "hub_label": site_label(), "sites": sites, "users": users}


def get_user_sites(user: str) -> list[dict]:
	"""Switcher entries for a user on the hub."""
	names = set(sites_for_user(user))
	out = [hub_entry()]
	for n in frappe.get_all(MEMBER, {"enabled": 1}, pluck="name", order_by="site_label asc"):
		if n in names:
			out.append(_site_entry(frappe.get_doc(MEMBER, n)))
	return out if len(out) > 1 else []


# ------------------------------------------------------------------ user provisioning


def provision_user_access(user: str):
	"""Push one user to every member site they should reach; disable them where access was removed."""
	from alphax_company_hub.hub import ACCESS

	if not frappe.db.exists(ACCESS, user):
		return {}
	acc = frappe.get_doc(ACCESS, user)
	u = frappe.db.get_value("User", user, ["first_name", "last_name"], as_dict=True) or {}
	roles = [r.role for r in acc.get("site_roles") or []]
	target = set(sites_for_user(user)) if acc.enabled else set()
	before = set(json.loads(acc.provisioned_sites or "[]"))
	results = {}

	for site in sorted(target | before):
		if not frappe.db.exists(MEMBER, site):
			continue
		doc = frappe.get_doc(MEMBER, site)
		if not doc.enabled or not doc.api_key:
			continue
		try:
			results[site] = _call(
				doc,
				"alphax_company_hub.federation.member.provision_user",
				{"email": user, "first_name": u.get("first_name"), "last_name": u.get("last_name"),
				 "roles": roles, "enabled": int(site in target)},
			)
		except RemoteError as e:
			results[site] = {"error": str(e)}

	ok = sorted(s for s in target if s in results and "error" not in results[s])
	failed = {s: r["error"] for s, r in results.items() if "error" in r}
	acc.db_set(
		{
			"provisioned_sites": json.dumps(ok),
			"site_sync_summary": (_("Provisioned: {0}").format(", ".join(ok) or "-")
								  + (" | " + _("Failed: {0}").format("; ".join(f"{k}: {v}" for k, v in failed.items())) if failed else "")),
		},
		update_modified=False,
	)
	return results


def enqueue_provisioning(user: str):
	if frappe.flags.in_test or frappe.flags.company_hub_sync_now:
		return provision_user_access(user)
	frappe.enqueue(
		"alphax_company_hub.federation.hub.provision_user_access",
		user=user,
		queue="short",
		enqueue_after_commit=True,
	)


# ------------------------------------------------------------------ group overview rows


def remote_rows(from_date, to_date, live: bool = False) -> list[dict]:
	"""Rows for the group overview from every member site (cached snapshot or live)."""
	out = []
	for name in frappe.get_all(MEMBER, {"enabled": 1}, pluck="name", order_by="site_label asc"):
		doc = frappe.get_doc(MEMBER, name)
		snap, as_of = None, doc.last_sync
		same_period = str(doc.snapshot_from) == str(from_date) and str(doc.snapshot_to) == str(to_date)
		fresh = doc.last_sync and get_datetime(doc.last_sync) > add_to_date(now_datetime(), minutes=-CACHE_MINUTES)
		if doc.snapshot_json and same_period and (fresh or not live):
			snap = json.loads(doc.snapshot_json)
		elif doc.api_key:
			try:
				snap = _call(doc, "alphax_company_hub.federation.member.get_snapshot",
							 {"from_date": str(from_date), "to_date": str(to_date)}, timeout=30)
				as_of = now_datetime()
			except RemoteError as e:
				out.append({"site": doc.site_label, "error": str(e)})
				continue
		if not snap:
			continue
		for r in snap.get("rows") or []:
			out.append({**r, "site": doc.site_label, "site_name": doc.name,
						"site_parent_company": doc.parent_company, "as_of": str(as_of or ""),
						"open_url": base_url(doc.site_url) + SSO_START})
	return out
