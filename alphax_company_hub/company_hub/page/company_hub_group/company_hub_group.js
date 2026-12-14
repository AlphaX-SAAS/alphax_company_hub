// Copyright (c) 2026, Neotec Integrated Solutions

frappe.pages["company-hub-group"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Group Overview"), single_column: true });
	const state = { from_date: frappe.datetime.month_start(), to_date: frappe.datetime.get_today() };

	page.add_field({
		fieldname: "from_date", label: __("From"), fieldtype: "Date", default: state.from_date,
		change() { state.from_date = this.get_value(); load(); },
	});
	page.add_field({
		fieldname: "to_date", label: __("To"), fieldtype: "Date", default: state.to_date,
		change() { state.to_date = this.get_value(); load(); },
	});
	page.set_primary_action(__("Refresh"), () => load(), "refresh");
	if ((ctx_mode()) === "Hub") page.add_inner_button(__("Refresh live from sites"), () => load(1));
	page.add_inner_button(__("Consolidated Financial Statement"), () =>
		frappe.set_route("query-report", "Consolidated Financial Statement")
	);
	page.add_inner_button(__("Snapshot Report"), () => frappe.set_route("query-report", "Company Hub Group Snapshot"));

	function ctx_mode() {
		return ((frappe.boot && frappe.boot.company_hub) || {}).deployment_mode;
	}
	const $body = $(`<div class="chub-group"></div>`).appendTo(page.main);
	const ctx = (frappe.boot && frappe.boot.company_hub) || {};
	const color = (name) => ((ctx.companies || []).find((c) => c.name === name) || {}).color || "var(--primary)";
	const money = (v, cur) => format_currency(v, cur);
	const kv = (label, value, neg) =>
		`<div class="chub-kv"><span>${label}</span><span class="${neg ? "neg" : ""}">${value}</span></div>`;

	function card(r, kind) {
		// kind: "group" (consolidated parent + subsidiaries), "total" (all companies), "parent", "sub", "solo"
		const esc = frappe.utils.escape_html;
		let title, sub = "";
		if (kind === "group") {
			title = __("{0} - Group consolidated", [esc(r.group)]);
			sub = __("Parent + {0} subsidiaries · {1}", [r.subsidiaries, r.currency]);
		} else if (kind === "total") {
			title = __("All companies ({0})", [r.currency]);
			sub = __("{0} companies", [r.companies]);
		} else {
			title = esc(r.company);
			if (kind === "parent") sub = __("Parent company · own books only");
			if (kind === "sub") sub = __("Subsidiary of {0}", [esc(r.parent_company)]);
			if (r.site) sub += `${sub ? " · " : ""}<span class="chub-site-badge">${__("Site")}: ${esc(r.site)}</span>` +
				(r.as_of ? ` · ${__("as of {0}", [frappe.datetime.str_to_user(r.as_of)])}` : "");
		}
		const tint = kind === "group" || kind === "total";
		return `<div class="chub-card ${tint ? "chub-total" : ""} chub-kind-${kind}">
			<h5><span class="chub-dot" style="background:${tint ? "var(--purple-500)" : color(r.company)}"></span>${title}</h5>
			${sub ? `<div class="chub-sub">${sub}</div>` : ""}
			${kv(__("Income"), money(r.income, r.currency))}
			${kv(__("Expenses"), money(r.expense, r.currency))}
			${kv(__("Net Profit"), money(r.net_profit, r.currency), r.net_profit < 0)}
			${kv(__("Receivables"), money(r.receivable, r.currency), r.receivable < 0)}
			${kv(__("Payables"), money(r.payable, r.currency), r.payable < 0)}
			${kv(__("Cash & Bank"), money(r.cash, r.currency), r.cash < 0)}
			${kv(__("Open Sales Orders"), r.open_sales_orders || 0)}
			${kv(__("Open Purchase Orders"), r.open_purchase_orders || 0)}
			${kv(__("Draft Journal Entries"), r.draft_journal_entries || 0)}
			${
				tint
					? ""
					: r.open_url
					? `<button class="btn btn-xs btn-default chub-open-btn" data-url="${esc(r.open_url)}">${__("Open this site")}</button>`
					: alphax_company_hub && alphax_company_hub.switch_to
					? `<button class="btn btn-xs btn-default chub-switch-btn" data-company="${esc(r.company)}">${__("Work in this company")}</button>`
					: ""
			}
		</div>`;
	}

	function render(d) {
		const rows = d.rows || [];
		const by_parent = {};
		rows.forEach((r) => r.parent_company && (by_parent[r.parent_company] = by_parent[r.parent_company] || []).push(r));
		const shown = new Set();
		let html = "";
		(d.site_errors || []).forEach((e) => {
			html += `<div class="alert alert-warning small" style="margin-top:10px">${__("Could not read {0}: {1}", [
				frappe.utils.escape_html(e.site), frappe.utils.escape_html(e.error)])}</div>`;
		});

		const section = (root) => {
			// root's consolidated block(s), then its own books, then its subsidiaries (depth-first)
			const groups = (d.groups || []).filter((g) => g.group === root.company);
			let out = `<div class="chub-section">`;
			out += `<div class="chub-cards">${groups.map((g) => card(g, "group")).join("")}</div>`;
			const members = [];
			const walk = (r) => {
				members.push(r);
				(by_parent[r.company] || []).forEach(walk);
			};
			walk(root);
			out += `<div class="chub-cards">${members
				.map((m) => {
					shown.add(m.company);
					return card(m, m.company === root.company ? "parent" : "sub");
				})
				.join("")}</div></div>`;
			return out;
		};

		if ((d.totals || []).length) {
			html += `<div class="chub-cards">${d.totals.map((t) => card(t, "total")).join("")}</div>`;
		}
		rows.filter((r) => !r.parent_company && r.is_parent).forEach((root) => (html += section(root)));
		const solo = rows.filter((r) => !shown.has(r.company));
		if (solo.length) {
			html += `<div class="chub-section"><div class="chub-section-title">${__("Standalone companies")}</div>
				<div class="chub-cards">${solo.map((r) => card(r, "solo")).join("")}</div></div>`;
		}
		html += `<div class="chub-footnote text-muted">${__(
			"Group figures are a straight sum of each company's ledger - inter-company balances are not eliminated. Use Consolidated Financial Statement for eliminated statements."
		)}</div>`;
		return html;
	}

	function load(live) {
		$body.html(`<div class="text-muted" style="padding:20px">${__("Loading...")}</div>`);
		frappe
			.call("alphax_company_hub.consolidated.get_snapshot", { from_date: state.from_date, to_date: state.to_date, live: live ? 1 : 0 })
			.then((r) => {
				const d = r.message || {};
				if (!(d.rows || []).length) {
					$body.html(`<div class="text-muted" style="padding:20px">${__("No companies available.")}</div>`);
					return;
				}
				$body.html(render(d));
			});
	}

	$body.on("click", ".chub-open-btn", function () {
		window.open($(this).attr("data-url"), "_blank");
	});
	$body.on("click", ".chub-switch-btn", function () {
		alphax_company_hub.switch_to($(this).attr("data-company"));
	});
	load();
};
