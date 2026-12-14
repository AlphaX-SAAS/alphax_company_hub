# Copyright (c) 2026, Neotec Integrated Solutions

import frappe
from frappe import _
from frappe.model.document import Document

from alphax_company_hub.hub import clear_visibility_cache


class CompanyWorkspaceMap(Document):
	def validate(self):
		seen = set()
		rows = []
		for r in self.workspaces:
			if r.workspace and r.workspace not in seen:
				seen.add(r.workspace)
				rows.append(r)
		self.set("workspaces", rows)
		if self.landing_workspace and self.landing_workspace not in seen:
			self.append("workspaces", {"workspace": self.landing_workspace})
		if self.enabled and not self.workspaces and not self.modules:
			frappe.throw(_("Add at least one workspace or module, or untick Enabled."))

	def on_update(self):
		clear_visibility_cache()

	def on_trash(self):
		clear_visibility_cache()


@frappe.whitelist()
def suggest_workspaces(modules):
	"""Public workspaces that belong to the given modules - used by the "Add from modules" button."""
	modules = frappe.parse_json(modules) if isinstance(modules, str) else modules
	if not modules:
		return []
	return frappe.get_all(
		"Workspace",
		filters={"module": ["in", modules], "public": 1},
		fields=["name", "module"],
		order_by="module asc, sequence_id asc",
	)
