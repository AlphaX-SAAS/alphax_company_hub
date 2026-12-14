// Copyright (c) 2026, Neotec Integrated Solutions

frappe.ui.form.on("Company Hub Settings", {
	resync_button(frm) {
		frappe.confirm(
			__("Re-apply Company User Permissions for every managed user now?"),
			() =>
				frappe
					.call({ method: "alphax_company_hub.api.resync_all", freeze: true })
					.then((r) => {
						const n = Object.keys(r.message || {}).length;
						frappe.msgprint(__("User Permissions re-applied for {0} user(s).", [n]));
					})
		);
	},
	isolation_mode(frm) {
		if (!frm.is_dirty()) return;
		frm.dashboard.set_headline_alert(
			__("After saving, use <b>Re-apply User Permissions for All Users</b> so the new mode takes effect."),
			"orange"
		);
	},
});
