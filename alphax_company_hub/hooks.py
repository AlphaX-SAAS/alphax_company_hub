app_name = "alphax_company_hub"
app_title = "AlphaX Company Hub"
app_publisher = "Neotec Integrated Solutions"
app_description = (
	"Company switcher, per-company workspaces and server-side company isolation for ERPNext"
)
app_email = "info@neotec.ai"
app_license = "Proprietary"
app_version = "1.2.0"

required_apps = ["frappe/erpnext"]

# Plain asset paths (no bundler step) so the app works identically on v15 and v16
app_include_js = ["/assets/alphax_company_hub/js/company_hub.js"]
app_include_css = ["/assets/alphax_company_hub/css/company_hub.css"]

after_install = "alphax_company_hub.install.after_install"
after_migrate = "alphax_company_hub.install.after_migrate"
before_uninstall = "alphax_company_hub.install.before_uninstall"

# Wrap the desk's workspace permission check (idempotent, wraps - never replaces - core logic)
before_request = ["alphax_company_hub.overrides.desktop.apply_patches"]
before_job = ["alphax_company_hub.overrides.desktop.apply_patches"]

boot_session = "alphax_company_hub.boot.boot_session"

# Direct links to a workspace that is not mapped to the active company are refused server-side
override_whitelisted_methods = {
	"frappe.desk.desktop.get_desktop_page": "alphax_company_hub.overrides.desktop.get_desktop_page",
}

doc_events = {
	"*": {
		"before_insert": "alphax_company_hub.guard.check_company_on_insert",
	},
	"Company": {
		"on_trash": "alphax_company_hub.events.on_company_trash",
	},
	"User": {
		"on_trash": "alphax_company_hub.events.on_user_trash",
	},
}

scheduler_events = {
	"hourly": ["alphax_company_hub.federation.hub.scheduled_sync"],
}
