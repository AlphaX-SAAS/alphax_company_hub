// AlphaX Company Hub - company switcher, workspace filtering, form defaults.
// Works on Frappe v15 (top navbar) and v16 (sidebar desk); falls back to a floating pill.
// Copyright (c) 2026, Neotec Integrated Solutions

(function () {
	"use strict";

	frappe.provide("alphax_company_hub");
	const H = alphax_company_hub;
	const ROOT_ID = "company-hub-switcher";
	const LANDING_KEY = "company_hub_landing";

	H.ctx = () => (frappe.boot && frappe.boot.company_hub) || null;

	H.enabled = () => {
		const c = H.ctx();
		return !!(c && c.enabled && frappe.session && frappe.session.user !== "Guest");
	};

	H.should_show = () => {
		const c = H.ctx();
		if (!H.enabled()) return false;
		const n = (c.companies || []).length;
		return (
			n > 1 ||
			c.is_group_user ||
			(n === 1 && c.show_when_single) ||
			(c.sites || []).length > 1 ||
			H.switcher_dims().length > 0
		);
	};

	const esc = (s) => frappe.utils.escape_html(s == null ? "" : String(s));
	const is_rtl = () => (frappe.boot.lang || "").startsWith("ar");

	H.company_label = (name) => {
		const c = H.ctx();
		if (!name) return __("No company");
		if (name === c.group_key) return __("All Companies");
		const row = (c.companies || []).find((r) => r.name === name) || {};
		return (is_rtl() && row.name_ar) || name;
	};

	H.switcher_dims = () => ((H.ctx() || {}).dimensions || []).filter((d) => d.show_in_switcher);

	H.dim_summary = (d) => {
		if (d.mode === "All" || !(d.values || []).length) return __("All");
		if (d.mode === "Single" || d.values.length === 1) return d.values[0];
		return __("{0} selected", [d.values.length]);
	};

	H.company_color = (name) => {
		const c = H.ctx();
		if (name === c.group_key) return "var(--purple-500, #7c3aed)";
		const row = (c.companies || []).find((r) => r.name === name) || {};
		return row.color || "var(--primary, #2490ef)";
	};

	// ------------------------------------------------------------------ switcher UI

	H.render = function () {
		const c = H.ctx();
		const active = c.active;
		const items = (c.companies || [])
			.map((r) => {
				const on = r.name === active;
				return `<button type="button" class="chub-item ${on ? "active" : ""}" data-company="${esc(r.name)}">
					<span class="chub-dot" style="background:${esc(r.color || "var(--gray-400, #a0aec0)")}"></span>
					<span class="chub-item-label">${esc((is_rtl() && r.name_ar) || r.name)}</span>
					${r.abbr ? `<span class="chub-abbr">${esc(r.abbr)}</span>` : ""}
					${on ? `<span class="chub-check">✓</span>` : ""}
				</button>`;
			})
			.join("");

		const group = c.is_group_user
			? `<div class="chub-sep"></div>
			   <button type="button" class="chub-item ${c.is_group_view ? "active" : ""}" data-company="${esc(c.group_key)}">
					<span class="chub-dot" style="background:var(--purple-500, #7c3aed)"></span>
					<span class="chub-item-label">${__("All Companies (Group View)")}</span>
					${c.is_group_view ? `<span class="chub-check">✓</span>` : ""}
			   </button>`
			: "";

		const dims = H.switcher_dims().length
			? `<div class="chub-sep"></div><div class="chub-menu-title">${__("Working context")}</div>
			   ${H.switcher_dims()
					.map(
						(d) => `<button type="button" class="chub-dim" data-dim="${esc(d.dimension)}">
							<span class="chub-dim-label">${esc(__(d.label))}</span>
							<span class="chub-dim-value ${d.mode === "All" ? "muted" : ""}">${esc(H.dim_summary(d))}</span>
						</button>`
					)
					.join("")}`
			: "";

		const sites = (c.sites || []).length > 1
			? `<div class="chub-sep"></div><div class="chub-menu-title">${__("Group sites")}</div>
			   ${c.sites
					.map((st) => {
						const here = st.name === c.current_site;
						return `<button type="button" class="chub-site ${here ? "active" : ""}" data-url="${esc(here ? "" : st.open_url)}">
							<i class="chub-site-ico">${here ? "●" : "↗"}</i>
							<span class="chub-item-label">${esc(st.label)}</span>
							${st.is_hub ? `<span class="chub-abbr">${__("Hub")}</span>` : ""}
						</button>`;
					})
					.join("")}`
			: "";

		const admin = c.is_admin
			? `<div class="chub-sep"></div>
			   <button type="button" class="chub-link" data-route='["List","Company User Access"]'>${__("Manage Company Access")}</button>
			   <button type="button" class="chub-link" data-route='["List","Company Workspace Map"]'>${__("Company Workspaces")}</button>
			   <button type="button" class="chub-link" data-route='["Form","Company Hub Settings"]'>${__("Company Hub Settings")}</button>`
			: "";

		const search =
			(c.companies || []).length > 7
				? `<input type="text" class="chub-search form-control input-xs" placeholder="${__("Search company...")}">`
				: "";

		return `<div id="${ROOT_ID}" class="chub-root" dir="${is_rtl() ? "rtl" : "ltr"}">
			<button type="button" class="chub-toggle" aria-haspopup="true" aria-expanded="false" title="${esc(__("Switch company"))}">
				<span class="chub-dot" style="background:${esc(H.company_color(active))}"></span>
				<span class="chub-current">${esc(H.company_label(active))}${(c.sites || []).length > 1 && c.site_label ? ` <span class="chub-site-tag">· ${esc(c.site_label)}</span>` : ""}</span>
				<svg class="chub-caret" width="10" height="10" viewBox="0 0 10 10"><path d="M2 4l3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>
			</button>
			<div class="chub-menu" role="menu">
				<div class="chub-menu-title">${__("Working in")}</div>
				${search}
				<div class="chub-list">${items}</div>
				${group}
				${dims}
				${sites}
				${admin}
			</div>
		</div>`;
	};

	H.mount = function () {
		if (!H.should_show() || document.getElementById(ROOT_ID)) return;
		const $el = $(H.render());

		const $v15 = $("header.navbar .navbar-collapse > .navbar-nav").first();
		const $v16 = $(".body-sidebar .standard-items-band").first();
		if ($v15.length) {
			$("<li class='nav-item chub-nav-item'></li>").append($el).prependTo($v15);
			$el.addClass("chub-v15");
		} else if ($v16.length) {
			$el.addClass("chub-v16").prependTo($v16);
		} else if ($(".body-sidebar").length) {
			$el.addClass("chub-v16").prependTo($(".body-sidebar").first());
		} else {
			$el.addClass("chub-floating").appendTo(document.body);
		}
		H.bind($el);
	};

	H.bind = function ($el) {
		const close = () => {
			$el.removeClass("open");
			$el.find(".chub-toggle").attr("aria-expanded", "false");
		};
		$el.on("click", ".chub-toggle", (e) => {
			e.preventDefault();
			e.stopPropagation();
			const open = !$el.hasClass("open");
			$el.toggleClass("open", open);
			$el.find(".chub-toggle").attr("aria-expanded", String(open));
			if (open) setTimeout(() => $el.find(".chub-search").trigger("focus"), 30);
		});
		$el.on("input", ".chub-search", function () {
			const q = (this.value || "").toLowerCase();
			$el.find(".chub-list .chub-item").each(function () {
				$(this).toggle($(this).text().toLowerCase().includes(q));
			});
		});
		$el.on("click", ".chub-item", function (e) {
			e.preventDefault();
			const company = $(this).attr("data-company");
			close();
			if (company && company !== H.ctx().active) H.switch_to(company);
		});
		$el.on("click", ".chub-dim", function (e) {
			e.preventDefault();
			close();
			H.pick_dimension($(this).attr("data-dim"));
		});
		$el.on("click", ".chub-site", function (e) {
			e.preventDefault();
			const url = $(this).attr("data-url");
			close();
			if (url) H.open_site(url);
		});
		$el.on("click", ".chub-link", function (e) {
			e.preventDefault();
			close();
			frappe.set_route(...JSON.parse($(this).attr("data-route")));
		});
		$(document).off("click.chub keydown.chub");
		$(document).on("click.chub", (e) => {
			if (!$(e.target).closest("#" + ROOT_ID).length) close();
		});
		$(document).on("keydown.chub", (e) => {
			if (e.key === "Escape") close();
		});
	};

	H.switch_to = function (company) {
		frappe
			.call({
				method: "alphax_company_hub.api.switch_company",
				type: "POST",
				args: { company },
				freeze: true,
				freeze_message: __("Switching to {0}...", [H.company_label(company)]),
			})
			.then((r) => {
				const m = r.message || {};
				try {
					if (m.group_page) localStorage.setItem(LANDING_KEY, JSON.stringify(["page", m.group_page]));
					else if (m.landing) localStorage.setItem(LANDING_KEY, JSON.stringify(["Workspaces", m.landing]));
					else localStorage.removeItem(LANDING_KEY);
				} catch (e) {
					/* storage unavailable */
				}
				// a fresh boot reloads defaults, permissions and the sidebar for the new company
				const route = frappe.get_route ? frappe.get_route() : [];
				if (route[0] === "Form" && route[1] && !m.group_page && !m.landing) {
					try {
						localStorage.setItem(LANDING_KEY, JSON.stringify(["List", route[1]]));
					} catch (e) {
						/* ignore */
					}
				}
				H.reload();
			});
	};

	H.reload = () => window.location.reload();

	// ------------------------------------------------------------------ working-context dimensions

	H.pick_dimension = function (dimension) {
		const d = (H.ctx().dimensions || []).find((x) => x.dimension === dimension);
		if (!d) return;
		const options = (txt) =>
			frappe
				.call({ method: "alphax_company_hub.dimensions.get_options", args: { dimension, txt }, type: "GET" })
				.then((r) => r.message || []);
		const dlg = new frappe.ui.Dialog({
			title: __("Working {0}", [__(d.label)]),
			fields: [
				{
					fieldname: "mode",
					fieldtype: "Select",
					label: __("Mode"),
					options: d.modes.map((m) => ({ value: m, label: __(m) })),
					default: d.mode,
					reqd: 1,
					description: __("Single: one value, used as the default on new documents. Multiple: several values, the first is the default. All: no default."),
				},
				{
					fieldname: "single",
					fieldtype: "Link",
					options: d.dimension,
					label: __(d.label),
					depends_on: "eval:doc.mode==='Single'",
					default: d.mode === "Single" ? (d.values || [])[0] : "",
					get_query: () => ({
						query: "alphax_company_hub.dimensions.link_query",
						filters: { dimension: d.dimension },
					}),
				},
				{
					fieldname: "multiple",
					fieldtype: "MultiSelectList",
					label: __(d.label),
					depends_on: "eval:doc.mode==='Multiple'",
					default: d.mode === "Multiple" ? d.values : [],
					get_data: (txt) => options(txt),
				},
			],
			primary_action_label: __("Apply"),
			primary_action(v) {
				const values = v.mode === "Single" ? (v.single ? [v.single] : []) : v.mode === "Multiple" ? v.multiple || [] : [];
				if (v.mode !== "All" && !values.length) {
					frappe.msgprint(__("Pick at least one {0}.", [__(d.label)]));
					return;
				}
				frappe
					.call({
						method: "alphax_company_hub.dimensions.set_dimension",
						type: "POST",
						args: { dimension, mode: v.mode, values: JSON.stringify(values) },
						freeze: true,
					})
					.then(() => {
						dlg.hide();
						H.reload();
					});
			},
		});
		dlg.show();
		H._last_dialog = dlg;
	};
	// another site of the group: its sso_start endpoint signs the user in through the hub
	H.open_site = (url) => window.location.assign(url);

	H.open_landing = function () {
		let target = null;
		try {
			target = JSON.parse(localStorage.getItem(LANDING_KEY) || "null");
			localStorage.removeItem(LANDING_KEY);
		} catch (e) {
			return;
		}
		if (!target) return;
		if (target[0] === "page") frappe.set_route(target[1]);
		else frappe.set_route(target[0], target[1]);
	};

	// ------------------------------------------------------------------ workspace filtering (browser side)
	// The server already removes unmapped workspaces for normal users; this also covers
	// Workspace Managers (who bypass Frappe's sidebar filter) when the setting asks for it.

	H.hidden = () => {
		const c = H.ctx();
		if (!H.enabled() || !c.hidden_workspaces || !c.hidden_workspaces.length) return null;
		const is_wm = (frappe.user_roles || []).includes("Workspace Manager");
		if (is_wm && !c.hide_for_workspace_managers) return null;
		return new Set(c.hidden_workspaces);
	};

	H.apply_hiding = function () {
		const hidden = H.hidden();
		if (!hidden) return;
		document.querySelectorAll(".sidebar-item-container[item-name]").forEach((el) => {
			if (hidden.has(el.getAttribute("item-name"))) el.classList.add("chub-hidden");
		});
	};

	H.guard_route = function () {
		const hidden = H.hidden();
		if (!hidden || !frappe.get_route) return;
		const route = frappe.get_route();
		if (route && route[0] === "Workspaces" && route[1] && route[1] !== "private" && hidden.has(route[1])) {
			frappe.show_alert({
				message: __("{0} is not enabled for {1}", [__(route[1]), H.company_label(H.ctx().active)]),
				indicator: "orange",
			});
			const landing = ((H.ctx().companies || []).find((r) => r.name === H.ctx().active) || {}).landing;
			if (landing && !hidden.has(landing)) frappe.set_route("Workspaces", landing);
			else frappe.set_route("");
		}
	};

	// ------------------------------------------------------------------ form defaults

	$(document).on("form-refresh", function (e, frm) {
		if (!H.enabled() || !frm || !frm.doc || !frm.is_new()) return;
		const c = H.ctx();
		const df = frm.fields_dict.company && frm.fields_dict.company.df;
		if (!df || df.fieldtype !== "Link" || df.options !== "Company") return;
		const target = c.transaction_company;
		if (!target) return;
		if (!frm.doc.company && !frm.__chub_defaulted) {
			frm.__chub_defaulted = true;
			frm.set_value("company", target);
		} else if (frm.doc.company && frm.doc.company !== target && !c.is_group_view) {
			frm.set_intro(
				__("This document is for {0}, but you are working in {1}.", [
					frappe.utils.escape_html(frm.doc.company).bold(),
					frappe.utils.escape_html(target).bold(),
				]),
				"orange"
			);
		}
	});

	$(document).on("form-refresh", function (e, frm) {
		if (!H.enabled() || !frm || !frm.doc || !frm.is_new()) return;
		(H.ctx().dimensions || []).forEach((d) => {
			if (d.mode === "All" || !(d.values || []).length) return;
			Object.values(frm.fields_dict || {}).forEach((f) => {
				const df = f.df || {};
				if (df.fieldtype !== "Link" || df.options !== d.dimension || df.read_only || df.hidden) return;
				const key = "__chub_dim_" + df.fieldname;
				if (!frm.doc[df.fieldname] && !frm[key]) {
					frm[key] = true;
					frm.set_value(df.fieldname, d.values[0]);
				}
			});
		});
	});

	// ------------------------------------------------------------------ boot

	let observer = null;
	let pending = null;
	const refresh = () => {
		if (pending) return;
		pending = requestAnimationFrame(() => {
			pending = null;
			H.mount();
			H.apply_hiding();
		});
	};

	let initialised = false;
	H.init = function () {
		if (!H.enabled()) return;
		if (initialised) return refresh();
		initialised = true;
		document.documentElement.classList.toggle("chub-group-view", !!H.ctx().is_group_view);
		refresh();
		if (!observer && window.MutationObserver) {
			observer = new MutationObserver(refresh);
			observer.observe(document.body, { childList: true, subtree: true });
		}
		if (frappe.router && frappe.router.on) {
			frappe.router.on("change", () => {
				H.guard_route();
				refresh();
			});
		}
		setTimeout(() => {
			H.open_landing();
			H.guard_route();
		}, 300);
	};

	$(document).on("toolbar_setup", () => H.init());
	$(document).on("app_ready", () => H.init());
	frappe.after_ajax && frappe.after_ajax(() => setTimeout(() => H.init(), 0));
})();
