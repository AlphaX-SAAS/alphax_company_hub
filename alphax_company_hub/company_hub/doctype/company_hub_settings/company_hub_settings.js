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
	link_key_button(frm) {
		frappe.confirm(
			__("Issue a new link key? Any previous key for the link user stops working."),
			() =>
				frappe.call({ method: "alphax_company_hub.federation.common.generate_link_key", freeze: true }).then((r) => {
					const m = r.message;
					frappe.msgprint({
						title: __("Link key - copy it now, the secret is shown only once"),
						indicator: "green",
						message: `<table class="table table-bordered small">
							<tr><td>${__("Site URL")}</td><td><code>${frappe.utils.escape_html(m.site_url)}</code></td></tr>
							<tr><td>${__("API Key")}</td><td><code>${frappe.utils.escape_html(m.api_key)}</code></td></tr>
							<tr><td>${__("API Secret")}</td><td><code>${frappe.utils.escape_html(m.api_secret)}</code></td></tr>
						</table><p class="text-muted small">${__("On the hub, create a Group Member Site with this URL and key, then use Actions → Test Connection and Set up Single Sign-On.")}</p>`,
					});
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
