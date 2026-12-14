"""Shared pieces for multi-site (one database per company) deployments.

Hub    = the parent company's site: login provider, group switcher directory, group overview.
Member = a subsidiary's site: trusts the hub for login, exposes a small read-only API to it.

All site-to-site traffic is HTTPS + Frappe API key auth. The key on each member belongs to a
dedicated user that holds only the "Company Hub Link" role, so a leaked key can read KPIs and
provision ordinary users - nothing else.
"""

from __future__ import annotations

import json

import frappe
from frappe import _

LINK_ROLE = "Company Hub Link"
PROVIDER = "company_hub"  # Social Login Key name on members
CALLBACK = "/api/method/frappe.integrations.oauth2_logins.custom/" + PROVIDER
SSO_START = "/api/method/alphax_company_hub.federation.member.sso_start"

# roles a hub may never hand out on a member through provisioning
BLOCKED_ROLES = {"Administrator", "System Manager", "Guest", "All", "Desk User", LINK_ROLE, "Workspace Manager"}


def mode() -> str:
	from alphax_company_hub.hub import get_settings

	s = get_settings()
	return (s and s.deployment_mode) or "Single Site"


def is_hub() -> bool:
	return mode() == "Hub"


def is_member() -> bool:
	return mode() == "Member"


def site_label() -> str:
	from alphax_company_hub.hub import get_settings

	s = get_settings()
	return (s and s.site_label) or frappe.local.site


def base_url(url: str) -> str:
	url = (url or "").strip().rstrip("/")
	if url and not url.startswith(("http://", "https://")):
		url = "https://" + url
	return url


def require_link_role():
	"""Endpoints called by the hub: only the dedicated link user (or Administrator) may call them."""
	if frappe.session.user == "Administrator":
		return
	if LINK_ROLE not in frappe.get_roles():
		frappe.throw(_("This endpoint is reserved for the Company Hub link."), frappe.PermissionError)


class RemoteError(Exception):
	pass


def call(site_url: str, method: str, api_key: str, api_secret: str, data: dict | None = None, timeout: int = 20):
	"""POST a whitelisted method on another site and return its `message`."""
	import requests

	url = f"{base_url(site_url)}/api/method/{method}"
	try:
		r = requests.post(
			url,
			headers={"Authorization": f"token {api_key}:{api_secret}", "Accept": "application/json"},
			data={k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in (data or {}).items()},
			timeout=timeout,
		)
	except requests.RequestException as e:
		raise RemoteError(_("Cannot reach {0}: {1}").format(site_url, e)) from e

	try:
		body = r.json()
	except ValueError:
		raise RemoteError(_("{0} returned HTTP {1} (not JSON)").format(site_url, r.status_code))

	if r.status_code >= 400 or body.get("exc_type") or body.get("exception"):
		msg = body.get("exception") or body.get("exc_type") or f"HTTP {r.status_code}"
		try:
			server_msgs = json.loads(body.get("_server_messages") or "[]")
			if server_msgs:
				msg = json.loads(server_msgs[0]).get("message") or msg
		except Exception:
			pass
		raise RemoteError(_("{0}: {1}").format(site_url, frappe.utils.strip_html(str(msg))))
	return body.get("message")


@frappe.whitelist(methods=["POST"])
def generate_link_key():
	"""Create (or reuse) the dedicated link user and issue a fresh API key/secret for it."""
	if "System Manager" not in frappe.get_roles():
		frappe.throw(_("Only a System Manager can generate the link key."), frappe.PermissionError)

	from frappe.core.doctype.user.user import generate_keys

	email = f"company-hub-link@{frappe.local.site}".replace("_", "-")
	if not frappe.db.exists("User", email):
		u = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Company Hub Link",
				"send_welcome_email": 0,
				"user_type": "System User",
			}
		)
		u.append("roles", {"role": LINK_ROLE})
		u.insert(ignore_permissions=True)
	else:
		u = frappe.get_doc("User", email)
		if LINK_ROLE not in [r.role for r in u.roles]:
			u.append("roles", {"role": LINK_ROLE})
			u.save(ignore_permissions=True)

	res = generate_keys(email)
	api_key = res.get("api_key") if isinstance(res, dict) else frappe.db.get_value("User", email, "api_key")
	api_secret = res.get("api_secret") if isinstance(res, dict) else None
	return {"user": email, "api_key": api_key, "api_secret": api_secret, "site_url": frappe.utils.get_url()}
