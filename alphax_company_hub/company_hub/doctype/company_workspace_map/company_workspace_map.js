// Copyright (c) 2026, Neotec Integrated Solutions

frappe.ui.form.on("Company Workspace Map", {
	refresh(frm) {
		frm.add_custom_button(__("Add Workspaces from Modules"), () => {
			const d = new frappe.ui.Dialog({
				title: __("Add Workspaces from Modules"),
				fields: [
					{
						fieldname: "modules",
						fieldtype: "MultiSelectList",
						label: __("Modules"),
						reqd: 1,
						get_data: (txt) =>
							frappe.db.get_link_options("Module Def", txt),
					},
				],
				primary_action_label: __("Add"),
				primary_action(values) {
					frappe
						.call(
							"alphax_company_hub.company_hub.doctype.company_workspace_map.company_workspace_map.suggest_workspaces",
							{ modules: values.modules }
						)
						.then((r) => {
							const have = new Set((frm.doc.workspaces || []).map((x) => x.workspace));
							let added = 0;
							(r.message || []).forEach((w) => {
								if (!have.has(w.name)) {
									frm.add_child("workspaces", { workspace: w.name });
									added++;
								}
							});
							frm.refresh_field("workspaces");
							frappe.show_alert({ message: __("{0} workspace(s) added", [added]), indicator: "green" });
							d.hide();
						});
				},
			});
			d.show();
		});
		if (!frm.is_new()) {
			frm.set_intro(
				__("Users working in {0} see only the workspaces and modules listed here, plus the always-visible ones in Company Hub Settings.", [frm.doc.company.bold()]),
				"blue"
			);
		}
	},
});
