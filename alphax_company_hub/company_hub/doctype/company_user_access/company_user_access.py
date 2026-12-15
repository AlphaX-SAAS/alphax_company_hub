# Copyright (c) 2026, Neotec Integrated Solutions

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from alphax_company_hub.hub import release_user, reset_memo, sync_user_permissions


class CompanyUserAccess(Document):
	def validate(self):
		if self.user in ("Administrator", "Guest"):
			frappe.throw(_("Administrator and Guest cannot be managed by Company Hub."))
		dims = set()
		for r in self.get("dimension_values") or []:
			if (r.dimension, r.value) in dims:
				frappe.throw(_("Row {0}: {1} {2} is listed twice.").format(r.idx, r.dimension, r.value))
			dims.add((r.dimension, r.value))
		seen, rows = set(), []
		for r in self.companies:
			if r.company and r.company not in seen:
				seen.add(r.company)
				rows.append(r)
		self.set("companies", rows)

		if self.group_manager:
			return
		if self.enabled and not self.companies:
			from alphax_company_hub.federation.common import is_hub

			if not (is_hub() and self.member_sites):
				frappe.throw(_("Allow at least one company, or tick Group Manager."))
		if self.default_company and self.default_company not in seen:
			self.append("companies", {"company": self.default_company})
		if not self.default_company and self.companies:
			self.default_company = self.companies[0].company

	def on_update(self):
		reset_memo()
		frappe.clear_document_cache(self.doctype, self.name)
		from alphax_company_hub.federation.common import is_hub

		if is_hub() and (self.member_sites or self.provisioned_sites):
			from alphax_company_hub.federation.hub import enqueue_provisioning

			enqueue_provisioning(self.user)
		if not self.enabled:
			return
		result = sync_user_permissions(self.user)
		summary = _("Added: {0} | Removed: {1} | Default: {2}").format(
			", ".join(result.get("added") or []) or "-",
			", ".join(result.get("removed") or []) or "-",
			result.get("default") or "-",
		)
		self.db_set({"last_synced": now_datetime(), "sync_summary": summary}, update_modified=False)
		from alphax_company_hub.dimensions import sync_all_for_user

		sync_all_for_user(self.user)

	def on_trash(self):
		release_user(self.user)
		frappe.msgprint(
			_("Company restrictions for {0} were kept. Remove them from User Permission if intended.").format(
				self.user
			),
			alert=True,
		)
