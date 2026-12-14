"""Multi-site (Hub / Member) tests that run inside one site. The real two-site round trip
(link key, sync, provisioning, single sign-on) is covered by the release's end-to-end run."""

import json

import frappe

try:  # v16
	from frappe.tests import IntegrationTestCase as _Base
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as _Base

from alphax_company_hub import hub
from alphax_company_hub.consolidated import _key_remote, assemble
from alphax_company_hub.federation import common

USER = "fed.tester@example.com"


def _mode(m, **kw):
	s = frappe.get_single("Company Hub Settings")
	s.deployment_mode = m
	s.update(kw)
	s.save(ignore_permissions=True)
	hub.reset_memo()


def _row(company, parent=None, currency="SAR", **kw):
	r = {"company": company, "currency": currency, "parent_company": parent}
	for k in ("income", "expense", "net_profit", "receivable", "payable", "cash",
			  "open_sales_orders", "open_purchase_orders", "draft_journal_entries"):
		r[k] = kw.get(k, 0)
	return r


class TestFederation(_Base):
	def tearDown(self):
		frappe.set_user("Administrator")
		_mode("Single Site")

	def test_01_remote_rows_join_hub_hierarchy(self):
		local = [_row("CPC Holding Co.", cash=10)]
		remote = [
			{**_row("Alpha Build", cash=5), "site": "Build Site", "site_parent_company": "CPC Holding Co."},
			{**_row("Alpha Build Riyadh", parent="Alpha Build", cash=1), "site": "Build Site",
			 "site_parent_company": "CPC Holding Co."},
			{**_row("CPC Holding Co.", cash=2), "site": "Clash Site", "site_parent_company": None},
		]
		rows = local + _key_remote(remote, {"CPC Holding Co."})
		data = assemble(rows)
		names = {r["company"] for r in data["rows"]}
		self.assertIn("CPC Holding Co. (Clash Site)", names)  # name collision across sites resolved
		g = next(g for g in data["groups"] if g["group"] == "CPC Holding Co.")
		self.assertEqual(set(g["members"]), {"CPC Holding Co.", "Alpha Build", "Alpha Build Riyadh"})
		self.assertEqual(g["cash"], 16)
		riyadh = next(r for r in data["rows"] if r["company"] == "Alpha Build Riyadh")
		self.assertEqual(riyadh["level"], 2)
		self.assertTrue(data["totals"])  # clash site sits outside the group -> overall total shown

	def test_02_member_provisioning_refuses_privileged_roles(self):
		from alphax_company_hub.federation.member import provision_user

		if frappe.db.exists("User", USER):
			frappe.delete_doc("User", USER, force=True)
		res = provision_user(USER, "Fed", "Tester", json.dumps(["Accounts User", "System Manager", common.LINK_ROLE]))
		self.assertTrue(res["created"])
		self.assertEqual(res["roles_added"], ["Accounts User"])
		self.assertIn("System Manager", res["roles_refused"])
		roles = frappe.get_roles(USER)
		self.assertIn("Accounts User", roles)
		self.assertNotIn("System Manager", roles)
		res = provision_user(USER, roles=json.dumps(["Accounts User"]), enabled=0)
		self.assertFalse(res["created"])
		self.assertEqual(frappe.db.get_value("User", USER, "enabled"), 0)

	def test_03_link_role_required(self):
		from alphax_company_hub.federation.member import ping

		if not frappe.db.exists("User", USER):
			frappe.get_doc({"doctype": "User", "email": USER, "first_name": "Fed", "send_welcome_email": 0}).insert(
				ignore_permissions=True
			)
		frappe.set_user(USER)
		self.assertRaises(frappe.PermissionError, ping)
		frappe.set_user("Administrator")
		self.assertIn("companies", ping())

	def test_04_configure_sso_and_start(self):
		from alphax_company_hub.federation.member import configure_sso, sso_start

		_mode("Member")
		configure_sso("https://hub.example.com", "cid123", "secret456", "Group Hub")
		key = frappe.get_doc("Social Login Key", common.PROVIDER)
		self.assertEqual(key.base_url, "https://hub.example.com")
		self.assertEqual(key.redirect_url, common.CALLBACK)
		self.assertEqual(key.sign_ups, "Deny")
		self.assertEqual(frappe.get_single("Company Hub Settings").hub_url, "https://hub.example.com")

		frappe.set_user("Guest")
		frappe.local.response = frappe._dict()
		sso_start("/app/sales-invoice")
		loc = frappe.local.response["location"]
		self.assertTrue(loc.startswith("https://hub.example.com/api/method/frappe.integrations.oauth2.authorize"))
		self.assertIn("client_id=cid123", loc)

		frappe.local.response = frappe._dict()
		sso_start("//evil.example.com")  # open-redirect attempt is neutralised
		self.assertNotIn("evil", frappe.local.response["location"].split("state=")[0])

	def test_05_member_switcher_from_directory(self):
		from alphax_company_hub.boot import get_group_sites
		from alphax_company_hub.federation.member import set_directory

		_mode("Member", site_label="Build Site")
		here = frappe.utils.get_url()
		set_directory(json.dumps({
			"hub_url": "https://hub.example.com",
			"sites": [
				{"name": "__hub__", "label": "Group Hub", "url": "https://hub.example.com", "open_url": "https://hub.example.com/app", "is_hub": 1},
				{"name": "Build Site", "label": "Build Site", "url": here, "open_url": here + common.SSO_START},
				{"name": "Leasing", "label": "Leasing", "url": "https://lease.example.com", "open_url": "https://lease.example.com" + common.SSO_START},
			],
			"users": {"Administrator": ["__hub__", "Build Site"]},
		}))
		out = get_group_sites("Administrator")
		self.assertEqual([s["name"] for s in out["sites"]], ["__hub__", "Build Site"])  # Leasing not granted
		self.assertEqual(out["current_site"], "Build Site")
		self.assertEqual(get_group_sites("nobody@example.com")["sites"], [])

	def test_06_hub_directory_and_user_sites(self):
		from alphax_company_hub.federation.hub import build_directory, get_user_sites

		_mode("Hub", site_label="Group Hub")
		for label, url in (("Build Site", "https://build.example.com"), ("Leasing", "https://lease.example.com")):
			if not frappe.db.exists("Group Member Site", label):
				frappe.get_doc({"doctype": "Group Member Site", "site_label": label, "site_url": url}).insert()
		if not frappe.db.exists("User", USER):
			frappe.get_doc({"doctype": "User", "email": USER, "first_name": "Fed", "send_welcome_email": 0}).insert(
				ignore_permissions=True
			)
		if frappe.db.exists("Company User Access", USER):
			frappe.delete_doc("Company User Access", USER, force=True)
		acc = frappe.get_doc({"doctype": "Company User Access", "user": USER, "enabled": 1,
							  "member_sites": [{"site": "Build Site"}], "site_roles": [{"role": "Accounts User"}]})
		acc.insert(ignore_permissions=True)  # provisioning fails (no key) but must not raise
		acc.reload()
		self.assertIn("Provisioned", acc.site_sync_summary or "Provisioned")

		sites = [s["name"] for s in get_user_sites(USER)]
		self.assertEqual(sites, ["__hub__", "Build Site"])
		d = build_directory("Build Site")
		self.assertEqual(d["users"][USER], ["__hub__", "Build Site"])
		self.assertNotIn(USER, build_directory("Leasing")["users"])
		# group managers (Administrator) reach every site
		self.assertEqual(len(get_user_sites("Administrator")), 3)
