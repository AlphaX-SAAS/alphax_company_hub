# Copyright (c) 2026, Neotec Integrated Solutions

import frappe
from frappe import _
from frappe.model.document import Document

from alphax_company_hub.federation.common import base_url


class GroupMemberSite(Document):
	def validate(self):
		self.site_url = base_url(self.site_url)
		if self.site_url.rstrip("/") == frappe.utils.get_url().rstrip("/"):
			frappe.throw(_("A member site cannot be this hub itself."))
		if self.has_value_changed("api_key") and not self.flags.from_sync:
			self.status = "Not Connected"

	def on_trash(self):
		if self.oauth_client and frappe.db.exists("OAuth Client", self.oauth_client):
			frappe.delete_doc("OAuth Client", self.oauth_client, ignore_permissions=True, force=True)
