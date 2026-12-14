"""Endpoints a member (subsidiary) site exposes to its hub, plus the SSO entry point."""

from __future__ import annotations

import json
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import now_datetime

from alphax_company_hub.federation.common import (
	BLOCKED_ROLES,
	CALLBACK,
	PROVIDER,
	base_url,
	require_link_role,
	site_label,
)


@frappe.whitelist(methods=["POST"])
def ping():
	require_link_role()
	from alphax_company_hub import __version__

	companies = frappe.get_all(
		"Company", fields=["name", "abbr", "default_currency", "parent_company"], order_by="lft asc"
	)
	return {
		"site_label": site_label(),
		"site_url": frappe.utils.get_url(),
		"app_version": __version__,
		"frappe_version": frappe.__version__,
		"companies": companies,
	}


@frappe.whitelist(methods=["POST"])
def get_snapshot(from_date=None, to_date=None):
	require_link_role()
	from alphax_company_hub.consolidated import compute_snapshot

	return compute_snapshot(from_date, to_date, check_access=False)


@frappe.whitelist(methods=["POST"])
def provision_user(email, first_name=None, last_name=None, roles=None, enabled=1):
	"""Create or update a desk user so they can sign in through the hub.

	Roles are only ever added (never removed) and privileged roles are refused, so the hub
	cannot escalate anyone to administrator on this site.
	"""
	require_link_role()
	email = (email or "").strip().lower()
	if not email or email in ("administrator", "guest"):
		frappe.throw(_("Invalid user"))
	roles = json.loads(roles) if isinstance(roles, str) else (roles or [])
	wanted = [r for r in roles if r not in BLOCKED_ROLES and frappe.db.exists("Role", r)]
	refused = [r for r in roles if r not in wanted]

	if frappe.db.exists("User", email):
		u = frappe.get_doc("User", email)
		created = False
	else:
		u = frappe.new_doc("User")
		u.email = email
		u.first_name = first_name or email.split("@")[0]
		u.last_name = last_name
		u.send_welcome_email = 0
		u.user_type = "System User"
		created = True

	u.enabled = int(enabled or 0)
	have = {r.role for r in u.roles}
	for r in wanted:
		if r not in have:
			u.append("roles", {"role": r})
	u.flags.ignore_permissions = True
	u.flags.no_welcome_mail = True
	u.save(ignore_permissions=True) if not created else u.insert(ignore_permissions=True)
	return {"user": u.name, "created": created, "enabled": u.enabled, "roles_added": wanted, "roles_refused": refused}


@frappe.whitelist(methods=["POST"])
def configure_sso(hub_url, client_id, client_secret, hub_label=None):
	"""Point this site's "Login with group" button at the hub's OAuth server."""
	require_link_role()
	hub_url = base_url(hub_url)
	values = {
		"provider_name": "Company Hub",
		"social_login_provider": "Custom",
		"enable_social_login": 1,
		"client_id": client_id,
		"client_secret": client_secret,
		"base_url": hub_url,
		"custom_base_url": 1,
		"authorize_url": "/api/method/frappe.integrations.oauth2.authorize",
		"access_token_url": "/api/method/frappe.integrations.oauth2.get_token",
		"api_endpoint": "/api/method/frappe.integrations.oauth2.openid_profile",
		"redirect_url": CALLBACK,
		"auth_url_data": json.dumps({"response_type": "code", "scope": "openid"}),
		"sign_ups": "Deny",
	}
	if frappe.db.exists("Social Login Key", PROVIDER):
		doc = frappe.get_doc("Social Login Key", PROVIDER)
		doc.update(values)
		doc.save(ignore_permissions=True)
	else:
		doc = frappe.get_doc({"doctype": "Social Login Key", **values})
		doc.insert(ignore_permissions=True)

	s = frappe.get_single("Company Hub Settings")
	s.hub_url = hub_url
	if hub_label:
		s.hub_label = hub_label
	s.save(ignore_permissions=True)
	return {"provider": doc.name, "callback": frappe.utils.get_url(CALLBACK)}


@frappe.whitelist(methods=["POST"])
def set_directory(directory):
	"""Hub pushes the group directory (sites + which users may open which site)."""
	require_link_role()
	directory = json.loads(directory) if isinstance(directory, str) else directory
	s = frappe.get_single("Company Hub Settings")
	s.group_directory = json.dumps(directory)
	s.directory_synced_on = now_datetime()
	if directory.get("hub_url"):
		s.hub_url = base_url(directory["hub_url"])
	s.save(ignore_permissions=True)
	from alphax_company_hub.hub import clear_visibility_cache

	clear_visibility_cache()
	return {"ok": 1, "users": len(directory.get("users") or {})}


@frappe.whitelist(allow_guest=True, methods=["GET"])
def sso_start(redirect_to="/app"):
	"""Open this site signed in through the hub. Already signed in -> straight through."""
	if not (isinstance(redirect_to, str) and redirect_to.startswith("/") and not redirect_to.startswith("//")):
		redirect_to = "/app"

	if frappe.session.user != "Guest":
		location = redirect_to
	elif frappe.db.get_value("Social Login Key", PROVIDER, "enable_social_login"):
		from frappe.utils.oauth import get_oauth2_authorize_url

		location = get_oauth2_authorize_url(PROVIDER, redirect_to)
	else:
		location = "/login?redirect-to=" + quote(redirect_to)

	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = location
