# Copyright (c) 2026, Neotec Integrated Solutions

from frappe.model.document import Document

from alphax_company_hub.hub import clear_visibility_cache


class CompanyHubSettings(Document):
	def on_update(self):
		clear_visibility_cache()
