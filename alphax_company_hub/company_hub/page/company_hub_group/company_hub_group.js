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
	page.add_inner_button(__("Consolidated Financial Statement"), () =>
		frappe.set_route("query-report", "Consolidated Financial Statement")
	);
	page.add_inner_button(__("Snapshot Report"), () => frappe.set_route("query-report", "Company Hub Group Snapshot"));

	const $body = $(`<div class="chub-group"></div>`).appendTo(page.main);
	const ctx = (frappe.boot && frappe.boot.company_hub) || {};
	const color = (name) => ((ctx.companies || []).find((c) => c.name === name) || {}).color || "var(--primary)";
	const money = (v, cur) => format_currency(v, cur);
	const kv = (label, value, neg) =>
		`<div class="chub-kv"><span>${label}</span><span class="${neg ? "neg" : ""}">${value}</span></div>`;

	function card(r, total) {
		const title = total
			? __("Group total ({0}) - {1} companies", [r.currency, r.companies])
			: frappe.utils.escape_html(r.company);
		return `<div class="chub-card ${total ? "chub-total" : ""}">
			<h5><span class="chub-dot" style="background:${total ? "var(--purple-500)" : color(r.company)}"></span>${title}</h5>
			${kv(__("Income"), money(r.income, r.currency))}
			${kv(__("Expenses"), money(r.expense, r.currency))}
			${kv(__("Net Profit"), money(r.net_profit, r.currency), r.net_profit < 0)}
			${kv(__("Receivables"), money(r.receivable, r.currency))}
			${kv(__("Payables"), money(r.payable, r.currency))}
			${kv(__("Cash & Bank"), money(r.cash, r.currency), r.cash < 0)}
			${kv(__("Open Sales Orders"), r.open_sales_orders || 0)}
			${kv(__("Open Purchase Orders"), r.open_purchase_orders || 0)}
			${kv(__("Draft Journal Entries"), r.draft_journal_entries || 0)}
			${
				!total && alphax_company_hub && alphax_company_hub.switch_to
					? `<button class="btn btn-xs btn-default chub-switch-btn" data-company="${frappe.utils.escape_html(r.company)}">${__("Work in this company")}</button>`
					: ""
			}
		</div>`;
	}

	function load() {
		$body.html(`<div class="text-muted" style="padding:20px">${__("Loading...")}</div>`);
		frappe
			.call("alphax_company_hub.consolidated.get_snapshot", { from_date: state.from_date, to_date: state.to_date })
			.then((r) => {
				const d = r.message || {};
				if (!(d.rows || []).length) {
					$body.html(`<div class="text-muted" style="padding:20px">${__("No companies available.")}</div>`);
					return;
				}
				$body.html(
					`<div class="chub-cards">${(d.totals || []).map((t) => card(t, true)).join("")}</div>
					 <div class="chub-cards">${d.rows.map((x) => card(x, false)).join("")}</div>`
				);
			});
	}

	$body.on("click", ".chub-switch-btn", function () {
		alphax_company_hub.switch_to($(this).attr("data-company"));
	});
	load();
};
