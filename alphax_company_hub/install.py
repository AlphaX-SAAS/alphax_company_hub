"""Idempotent seeders - safe to run on every migrate."""

import frappe

from alphax_company_hub.hub import ACTIVE_KEY, GROUP_ROLE, SETTINGS, clear_visibility_cache

DEFAULT_ALWAYS_VISIBLE = ("Home", "Tools", "Settings", "Users")


def after_install():
	seed()


def after_migrate():
	seed()


def seed():
	_ensure_role()
	_ensure_settings()
	clear_visibility_cache()


def _ensure_role():
	from alphax_company_hub.federation.common import LINK_ROLE

	for role, desk in ((GROUP_ROLE, 1), (LINK_ROLE, 0)):
		if not frappe.db.exists("Role", role):
			frappe.get_doc(
				{"doctype": "Role", "role_name": role, "desk_access": desk, "is_custom": 0}
			).insert(ignore_permissions=True)


def _ensure_settings():
	s = frappe.get_single(SETTINGS)
	if not s.get("dimensions_seeded"):
		from alphax_company_hub.dimensions import seed_dimensions

		seed_dimensions(s)
		s.dimensions_seeded = 1
		s.flags.ignore_permissions = True
		s.save(ignore_permissions=True)
		s = frappe.get_single(SETTINGS)
	if not s.deployment_mode:
		s.db_set("deployment_mode", "Single Site")
	if s.get("seeded"):
		return
	s.enabled = 1
	s.isolation_mode = s.isolation_mode or "Allowed Companies"
	s.mismatch_guard = s.mismatch_guard or "Warn"
	s.unmapped_company_behaviour = s.unmapped_company_behaviour or "Show All Workspaces"
	s.system_managers_are_group = 1
	if not s.always_visible:
		for ws in DEFAULT_ALWAYS_VISIBLE:
			if frappe.db.exists("Workspace", ws):
				s.append("always_visible", {"workspace": ws})
	s.seeded = 1
	s.flags.ignore_permissions = True
	s.save(ignore_permissions=True)


def before_uninstall():
	"""Leave the site clean: drop Company Hub's own user defaults. User Permissions are kept on
	purpose - removing them would silently widen data access for restricted users."""
	frappe.db.delete("DefaultValue", {"defkey": ACTIVE_KEY})
	frappe.clear_cache()
