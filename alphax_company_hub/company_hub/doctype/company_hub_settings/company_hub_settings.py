# Copyright (c) 2026, Neotec Integrated Solutions

import frappe
from frappe import _
from frappe.model.document import Document

from alphax_company_hub.hub import clear_visibility_cache


class CompanyHubSettings(Document):
	def validate(self):
		from alphax_company_hub.dimensions import company_field

		seen = set()
		for d in self.get("dimensions") or []:
			if d.dimension in seen:
				frappe.throw(_("{0} is listed twice in Dimensions.").format(d.dimension))
			seen.add(d.dimension)
			if d.dimension == "Company":
				frappe.throw(_("Company is handled by the main switcher - remove it from Dimensions."))
			d.company_field = company_field(d.dimension)
			if not (d.allow_single or d.allow_multiple or d.allow_all):
				d.allow_all = 1
			modes = [m for m, f in (("Single", d.allow_single), ("Multiple", d.allow_multiple), ("All", d.allow_all)) if f]
			if d.default_mode not in modes:
				d.default_mode = modes[0]

	def on_update(self):
		clear_visibility_cache()
