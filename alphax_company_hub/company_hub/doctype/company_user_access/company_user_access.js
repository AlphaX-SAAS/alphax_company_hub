// Copyright (c) 2026, Neotec Integrated Solutions

frappe.ui.form.on("Company User Access", {
	setup(frm) {
		frm.set_query("user", () => ({ filters: { user_type: "System User", enabled: 1 } }));
		frm.set_query("default_company", () => ({
			filters: { name: ["in", (frm.doc.companies || []).map((r) => r.company)] },
		}));
	},
	refresh(frm) {
		if (frm.doc.group_manager) {
			frm.set_intro(__("Group manager: full access to every company and the consolidated group view."), "yellow");
		} else if (frm.doc.last_synced) {
			frm.set_intro(__("Enforced through ERPNext User Permissions. Last sync: {0}", [frm.doc.sync_summary || ""]), "green");
		}
		if (!frm.is_new()) {
			frm.add_custom_button(__("View User Permissions"), () =>
				frappe.set_route("List", "User Permission", { user: frm.doc.user, allow: "Company" })
			);
		}
	},
});
