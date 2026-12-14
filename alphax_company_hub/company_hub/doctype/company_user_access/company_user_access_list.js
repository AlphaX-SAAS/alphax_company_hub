// Copyright (c) 2026, Neotec Integrated Solutions

frappe.listview_settings["Company User Access"] = {
	add_fields: ["group_manager", "enabled"],
	get_indicator(doc) {
		if (!doc.enabled) return [__("Not Managed"), "gray", "enabled,=,0"];
		if (doc.group_manager) return [__("Group Manager"), "purple", "group_manager,=,1"];
		return [__("Restricted"), "green", "group_manager,=,0"];
	},
	onload(listview) {
		listview.page.add_inner_button(__("Grant Company Access"), () => {
			const d = new frappe.ui.Dialog({
				title: __("Grant Company Access"),
				fields: [
					{
						fieldname: "users",
						fieldtype: "MultiSelectList",
						label: __("Users"),
						reqd: 1,
						get_data: (txt) =>
							frappe.db
								.get_list("User", {
									filters: { user_type: "System User", enabled: 1, name: ["not in", ["Administrator", "Guest"]] },
									or_filters: txt ? { name: ["like", `%${txt}%`], full_name: ["like", `%${txt}%`] } : undefined,
									fields: ["name as value", "full_name as description"],
									limit: 30,
								}),
					},
					{
						fieldname: "companies",
						fieldtype: "MultiSelectList",
						label: __("Companies"),
						reqd: 1,
						get_data: (txt) => frappe.db.get_link_options("Company", txt),
					},
					{ fieldname: "default_company", fieldtype: "Link", options: "Company", label: __("Default Company") },
					{
						fieldname: "replace",
						fieldtype: "Check",
						label: __("Replace existing companies (otherwise add to them)"),
					},
				],
				primary_action_label: __("Grant"),
				primary_action(values) {
					frappe
						.call({
							method: "alphax_company_hub.api.bulk_grant",
							args: values,
							freeze: true,
						})
						.then((r) => {
							d.hide();
							frappe.show_alert({
								message: __("Access updated for {0} user(s)", [(r.message.updated || []).length]),
								indicator: "green",
							});
							listview.refresh();
						});
				},
			});
			d.show();
		});
	},
};
