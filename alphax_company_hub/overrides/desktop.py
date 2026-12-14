"""Desk integration that works on Frappe v15 and v16 without modifying core.

1. `Workspace.is_permitted` (frappe.desk.desktop) is wrapped, not replaced: the original check
   runs first and Company Hub can only *narrow* the result. Both v15's sidebar
   (`get_workspace_sidebar_items`) and v16's (`get_workspaces`) go through it, so the sidebar,
   the boot payload and the v16 app rail all drop workspaces not mapped to the active company.
2. `get_desktop_page` is overridden through `override_whitelisted_methods` so a bookmarked or
   typed link to an unmapped workspace is refused server-side, then delegates to the original.
"""

from __future__ import annotations

import json

import frappe
from frappe import _

_PATCH_FLAG = "_alphax_company_hub_patched"


def apply_patches(*args, **kwargs):
	"""Idempotent; runs on every request/job via hooks so each worker process is covered."""
	try:
		from frappe.desk import desktop
	except Exception:
		return

	Workspace = getattr(desktop, "Workspace", None)
	if Workspace is None or getattr(Workspace, _PATCH_FLAG, False):
		return

	original = getattr(Workspace, "is_permitted", None)
	if original is None:
		return

	def is_permitted(self, *a, **kw):
		result = original(self, *a, **kw)
		if not result:
			return result
		try:
			from alphax_company_hub.hub import is_workspace_hidden

			doc = getattr(self, "doc", None)
			if doc is not None and is_workspace_hidden(doc):
				return False
		except Exception:
			# never let Company Hub break the desk
			frappe.log_error(title="Company Hub: workspace filter failed")
		return result

	is_permitted.__wrapped__ = original
	Workspace.is_permitted = is_permitted
	setattr(Workspace, _PATCH_FLAG, True)


@frappe.whitelist()
@frappe.read_only()
def get_desktop_page(page: str):
	from frappe.desk.desktop import get_desktop_page as core_get_desktop_page

	from alphax_company_hub.hub import get_active_company, is_workspace_hidden

	try:
		data = json.loads(page) if isinstance(page, str) else page
	except Exception:
		data = {}

	name = (data or {}).get("name")
	if name and frappe.db.exists("Workspace", name):
		ws = frappe.db.get_value(
			"Workspace", name, ["name", "title", "module", "parent_page", "for_user"], as_dict=True
		)
		if ws and is_workspace_hidden(ws):
			frappe.throw(
				_("Workspace {0} is not enabled for {1}. Switch company to open it.").format(
					frappe.bold(_(name)), frappe.bold(get_active_company())
				),
				frappe.PermissionError,
			)

	return core_get_desktop_page(page)
