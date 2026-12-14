// Copyright (c) 2026, Neotec Integrated Solutions

frappe.ui.form.on("Group Member Site", {
	refresh(frm) {
		if (frm.is_new()) return;
		const run = (method, label, done) =>
			frappe
				.call({ method: `alphax_company_hub.federation.hub.${method}`, args: { member: frm.doc.name }, freeze: true, freeze_message: label })
				.then((r) => {
					frm.reload_doc();
					done && done(r.message);
				});
		frm.add_custom_button(__("Test Connection"), () =>
			run("test_connection", __("Connecting..."), (m) =>
				frappe.msgprint(__("Connected to {0} ({1} companies).", [m.site_label, (m.companies || []).length]))
			), __("Actions"));
		frm.add_custom_button(__("Set up Single Sign-On"), () =>
			run("setup_sso", __("Configuring single sign-on..."), () =>
				frappe.msgprint(__("Users of this hub can now open {0} without signing in again.", [frm.doc.site_label]))
			), __("Actions"));
		frm.add_custom_button(__("Sync Now"), () =>
			run("sync_now", __("Syncing..."), (m) => {
				const r = (m || {})[frm.doc.name] || {};
				frappe.show_alert({ message: r.error || __("Synced"), indicator: r.error ? "red" : "green" });
			}), __("Actions"));
		frm.add_custom_button(__("Open Site"), () =>
			window.open(frm.doc.site_url + "/api/method/alphax_company_hub.federation.member.sso_start", "_blank"));
		const ind = { Connected: "green", Error: "red" }[frm.doc.status] || "gray";
		frm.page.set_indicator(__(frm.doc.status || "Not Connected"), ind);
		if (frm.doc.status === "Error" && frm.doc.last_error) frm.set_intro(frappe.utils.escape_html(frm.doc.last_error), "red");
	},
});
