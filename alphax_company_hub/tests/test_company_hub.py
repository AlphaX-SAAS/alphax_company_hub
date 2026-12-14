"""Integration tests - run with: bench --site <site> run-tests --app alphax_company_hub"""

import json

import frappe

try:  # v16
	from frappe.tests import IntegrationTestCase as _Base
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as _Base

from alphax_company_hub import hub
from alphax_company_hub.overrides.desktop import apply_patches, get_desktop_page

USER = "chub.tester@example.com"
COMPANIES = (("CHub Alpha", "CHA"), ("CHub Beta", "CHB"), ("CHub Gamma", "CHG"))


def _company(name, abbr):
	if not frappe.db.exists("Company", name):
		frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": name,
				"abbr": abbr,
				"default_currency": "SAR",
				"country": "Saudi Arabia",
				"create_chart_of_accounts_based_on": "Standard Template",
				"chart_of_accounts": "Standard",
			}
		).insert(ignore_permissions=True)
	return name


def _clear_request_cache(fn):
	"""v16 memoises get_workspaces per request; tests switch company mid-"request"."""
	for attr in ("clear_cache", "cache_clear"):
		if hasattr(fn, attr):
			getattr(fn, attr)()
	if hasattr(frappe.local, "request_cache"):
		frappe.local.request_cache.clear()


def _settings(**kw):
	s = frappe.get_single("Company Hub Settings")
	s.update(kw)
	s.save(ignore_permissions=True)
	hub.reset_memo()


class TestCompanyHub(_Base):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.A, cls.B, cls.C = (_company(n, a) for n, a in COMPANIES)
		if not frappe.db.exists("User", USER):
			u = frappe.get_doc(
				{"doctype": "User", "email": USER, "first_name": "Hub", "last_name": "Tester", "send_welcome_email": 0}
			)
			u.append("roles", {"role": "Accounts User"})
			u.append("roles", {"role": "Projects User"})
			u.insert(ignore_permissions=True)
		_settings(enabled=1, deployment_mode="Single Site", isolation_mode="Allowed Companies", mismatch_guard="Warn",
				  unmapped_company_behaviour="Show All Workspaces", system_managers_are_group=1)
		if frappe.db.exists("Company User Access", USER):
			frappe.delete_doc("Company User Access", USER, force=True)
		frappe.db.delete("User Permission", {"user": USER})
		frappe.defaults.clear_user_default(hub.ACTIVE_KEY, USER)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.flags.company_hub_test_guard = False
		hub.reset_memo()

	def _grant(self, companies, default=None, group=0):
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Company User Access", USER) if frappe.db.exists("Company User Access", USER) \
			else frappe.new_doc("Company User Access")
		doc.user = USER
		doc.enabled = 1
		doc.group_manager = group
		doc.set("companies", [{"company": c} for c in companies])
		doc.default_company = default
		doc.save(ignore_permissions=True)
		hub.reset_memo()
		return doc

	def _ups(self):
		return {
			r.for_value: r.is_default
			for r in frappe.get_all("User Permission", {"user": USER, "allow": "Company"}, ["for_value", "is_default"])
		}

	# ------------------------------------------------------------------

	def test_01_seed(self):
		self.assertTrue(frappe.db.exists("Role", hub.GROUP_ROLE))
		self.assertTrue(frappe.get_single("Company Hub Settings").enabled)

	def test_02_grant_creates_user_permissions(self):
		self._grant([self.A, self.B], default=self.A)
		ups = self._ups()
		self.assertEqual(set(ups), {self.A, self.B})
		self.assertEqual(ups[self.A], 1)

		frappe.set_user(USER)
		self.assertEqual(hub.get_allowed_companies(), [self.A, self.B])
		self.assertEqual(hub.get_active_company(), self.A)
		self.assertEqual(frappe.defaults.get_user_default("Company"), self.A)
		# server-side isolation: Gamma is invisible everywhere
		self.assertNotIn(self.C, frappe.get_list("Company", pluck="name"))
		ccs = frappe.get_list("Cost Center", fields=["company"], limit=500)
		self.assertTrue(ccs)
		self.assertFalse([c for c in ccs if c.company == self.C])

	def test_03_switch_sets_transaction_default(self):
		self._grant([self.A, self.B], default=self.A)
		frappe.set_user(USER)
		hub.set_active_company(self.B)
		self.assertEqual(hub.get_active_company(), self.B)
		self.assertEqual(frappe.defaults.get_user_default("Company"), self.B)
		frappe.set_user("Administrator")
		self.assertEqual(self._ups()[self.B], 1)
		self.assertEqual(self._ups()[self.A], 0)
		new_project = frappe.new_doc("Project")
		frappe.set_user(USER)
		new_project = frappe.new_doc("Project")
		self.assertEqual(new_project.company, self.B)

	def test_04_switch_to_unallowed_company_is_refused(self):
		self._grant([self.A, self.B], default=self.A)
		frappe.set_user(USER)
		self.assertRaises(frappe.PermissionError, hub.set_active_company, self.C)
		self.assertRaises(frappe.PermissionError, hub.set_active_company, hub.GROUP)

	def test_05_active_company_only_mode(self):
		self._grant([self.A, self.B], default=self.A)
		_settings(isolation_mode="Active Company Only")
		try:
			hub.sync_user_permissions(USER)
			self.assertEqual(len(self._ups()), 1)
			frappe.set_user(USER)
			hub.set_active_company(self.B)
			frappe.set_user("Administrator")
			self.assertEqual(set(self._ups()), {self.B})
			frappe.set_user(USER)
			self.assertEqual({c.company for c in frappe.get_list("Cost Center", fields=["company"])}, {self.B})
			# can still switch back to A - allowed list comes from the access record
			hub.set_active_company(self.A)
			frappe.set_user("Administrator")
			self.assertEqual(set(self._ups()), {self.A})
		finally:
			frappe.set_user("Administrator")
			_settings(isolation_mode="Allowed Companies")
			hub.sync_user_permissions(USER)

	def test_06_workspace_mapping(self):
		self._grant([self.A, self.B], default=self.A)
		if frappe.db.exists("Company Workspace Map", self.A):
			frappe.delete_doc("Company Workspace Map", self.A, force=True)
		frappe.get_doc(
			{"doctype": "Company Workspace Map", "company": self.A, "enabled": 1,
			 "landing_workspace": "Projects", "workspaces": [{"workspace": "Projects"}]}
		).insert(ignore_permissions=True)
		_settings(always_visible=[{"workspace": "Home"}])
		apply_patches()

		frappe.set_user(USER)
		hub.set_active_company(self.A)
		hidden = set(hub.get_hidden_workspaces())
		self.assertIn("Selling", hidden)
		self.assertNotIn("Projects", hidden)
		self.assertNotIn("Home", hidden)

		from frappe.desk import desktop

		# v15: get_workspace_sidebar_items, v16: get_workspaces (both go through is_permitted)
		get_workspace_sidebar_items = getattr(desktop, "get_workspaces", None) or desktop.get_workspace_sidebar_items
		_clear_request_cache(get_workspace_sidebar_items)
		pages = {p["name"] for p in get_workspace_sidebar_items()["pages"]}
		self.assertIn("Projects", pages)
		self.assertNotIn("Selling", pages)
		self.assertNotIn("Buying", pages)

		self.assertRaises(frappe.PermissionError, get_desktop_page, json.dumps({"name": "Selling", "title": "Selling"}))
		self.assertIsInstance(get_desktop_page(json.dumps({"name": "Projects", "title": "Projects", "public": 1})), dict)

		# company B has no map -> everything visible
		hub.set_active_company(self.B)
		self.assertEqual(hub.get_hidden_workspaces(), [])
		_clear_request_cache(get_workspace_sidebar_items)
		pages_b = {p["name"] for p in get_workspace_sidebar_items()["pages"]}
		self.assertIn("Selling", pages_b)

	def test_07_module_mapping(self):
		self._grant([self.A, self.B], default=self.A)
		m = frappe.get_doc("Company Workspace Map", self.A) if frappe.db.exists("Company Workspace Map", self.A) \
			else frappe.get_doc({"doctype": "Company Workspace Map", "company": self.A, "workspaces": [{"workspace": "Projects"}]})
		m.set("modules", [{"module": "Buying"}])
		m.save(ignore_permissions=True)
		frappe.set_user(USER)
		hub.set_active_company(self.A)
		hidden = set(hub.get_hidden_workspaces())
		self.assertNotIn("Buying", hidden)
		self.assertIn("Selling", hidden)

	def test_08_group_manager(self):
		self._grant([self.A], default=self.A, group=1)
		self.assertEqual(self._ups(), {})
		self.assertIn(hub.GROUP_ROLE, frappe.get_roles(USER))
		frappe.set_user(USER)
		self.assertEqual(set(hub.get_allowed_companies()) >= {self.A, self.B, self.C}, True)
		hub.set_active_company(hub.GROUP)
		self.assertEqual(hub.get_active_company(), hub.GROUP)
		self.assertEqual(hub.get_hidden_workspaces(), [])
		frappe.set_user("Administrator")
		self._grant([self.A, self.B], default=self.A, group=0)
		self.assertNotIn(hub.GROUP_ROLE, frappe.get_roles(USER))
		self.assertEqual(set(self._ups()), {self.A, self.B})

	def test_09_wrong_company_guard(self):
		self._grant([self.A, self.B], default=self.A)
		frappe.set_user(USER)
		hub.set_active_company(self.A)
		frappe.flags.company_hub_test_guard = True
		frappe.set_user("Administrator")
		_settings(mismatch_guard="Block")
		frappe.set_user(USER)
		p = frappe.get_doc({"doctype": "Project", "project_name": "CHub guard test", "company": self.B})
		self.assertRaises(frappe.ValidationError, p.insert)
		frappe.set_user("Administrator")
		_settings(mismatch_guard="Warn")
		frappe.set_user(USER)
		p = frappe.get_doc({"doctype": "Project", "project_name": "CHub guard test 2", "company": self.B}).insert()
		self.assertTrue(p.name)
		frappe.set_user("Administrator")
		frappe.delete_doc("Project", p.name, force=True)

	def test_10_boot_and_snapshot(self):
		self._grant([self.A, self.B], default=self.A)
		frappe.set_user(USER)
		from alphax_company_hub.boot import get_hub_context

		ctx = get_hub_context()
		self.assertEqual([c["name"] for c in ctx["companies"]], [self.A, self.B])
		self.assertEqual(ctx["is_group_user"], 0)
		frappe.set_user("Administrator")
		from alphax_company_hub.consolidated import get_snapshot

		snap = get_snapshot()
		names = {r["company"] for r in snap["rows"]}
		self.assertTrue({self.A, self.B, self.C} <= names)
		self.assertTrue(any(t["currency"] == "SAR" for t in snap["totals"]))

	def test_11_boot_navigation_filtered(self):
		"""v15: allowed_workspaces; v16: module rail (app_data dock) drops unmapped modules."""
		self._grant([self.A, self.B], default=self.A)
		if not frappe.db.exists("Company Workspace Map", self.A):
			frappe.get_doc(
				{"doctype": "Company Workspace Map", "company": self.A, "workspaces": [{"workspace": "Projects"}]}
			).insert(ignore_permissions=True)
		apply_patches()
		frappe.set_user(USER)
		hub.set_active_company(self.A)
		if hasattr(frappe.local, "request_cache"):
			frappe.local.request_cache.clear()
		from frappe.boot import get_bootinfo

		boot = get_bootinfo()
		if boot.get("module_sidebars"):  # v16
			self.assertIn("Selling", boot.company_hub.get("hidden_modules") or [])
			rail = [d.get("link_to") for a in boot.app_data for d in (a.get("dock") or [])]
			self.assertNotIn("Selling", rail)
			self.assertIn("Projects", rail)
			self.assertNotIn(boot.get("home_shell"), boot.company_hub["hidden_modules"])
		else:  # v15
			names = {p["name"] for p in boot.allowed_workspaces}
			self.assertNotIn("Selling", names)
			self.assertIn("Projects", names)

	def test_12_snapshot_respects_company_hierarchy(self):
		"""Parent + subsidiaries form one consolidated group block; parent row stays own-books."""
		frappe.set_user("Administrator")
		frappe.db.set_value("Company", self.A, "is_group", 1)
		frappe.db.set_value("Company", self.B, "parent_company", self.A)
		frappe.db.set_value("Company", self.C, "parent_company", self.A)
		from alphax_company_hub.consolidated import get_snapshot

		snap = get_snapshot(companies=[self.A, self.B, self.C])
		self.assertEqual(len(snap["groups"]), 1)
		g = snap["groups"][0]
		self.assertEqual(g["group"], self.A)
		self.assertEqual(g["subsidiaries"], 2)
		self.assertEqual(set(g["members"]), {self.A, self.B, self.C})
		# all three sit under one parent -> no separate "all companies" block (it would duplicate the group)
		self.assertEqual(snap["totals"], [])
		rows = {r["company"]: r for r in snap["rows"]}
		self.assertEqual(rows[self.A]["is_parent"], 1)
		self.assertEqual(rows[self.B]["parent_company"], self.A)
		self.assertEqual(rows[self.B]["level"], 1)
		for k in ("receivable", "payable", "cash", "expense"):
			self.assertAlmostEqual(g[k], sum(rows[n][k] for n in g["members"]), places=2)

		from alphax_company_hub.company_hub.report.company_hub_group_snapshot.company_hub_group_snapshot import execute

		_cols, data = execute({"companies": [self.A, self.B, self.C]})
		self.assertEqual(len(data), 4)  # group row + parent + 2 subsidiaries
		self.assertTrue(data[0]["bold"])
