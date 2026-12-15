"""Working-context dimensions (Cost Center, Branch, Department...) - Single / Multiple / All."""

import frappe

try:  # v16
	from frappe.tests import IntegrationTestCase as _Base
except ImportError:  # v15
	from frappe.tests.utils import FrappeTestCase as _Base

from alphax_company_hub import dimensions as D
from alphax_company_hub import hub
from alphax_company_hub.tests.test_company_hub import _company

USER = "dim.tester@example.com"


def _dim_settings(dimension, **kw):
	s = frappe.get_single("Company Hub Settings")
	s.enabled = 1
	s.deployment_mode = "Single Site"
	row = next((d for d in s.dimensions if d.dimension == dimension), None)
	if not row:
		row = s.append("dimensions", {"dimension": dimension, "label": dimension})
	base = {"enabled": 1, "show_in_switcher": 1, "allow_single": 1, "allow_multiple": 1, "allow_all": 1,
			"default_mode": "All", "set_transaction_default": 1, "enforce": 0}
	base.update(kw)
	row.update(base)
	s.save(ignore_permissions=True)
	hub.reset_memo()


def _leaf_cc(name, company, abbr):
	full = f"{name} - {abbr}"
	if not frappe.db.exists("Cost Center", full):
		frappe.get_doc({"doctype": "Cost Center", "cost_center_name": name, "company": company,
						"parent_cost_center": f"{company} - {abbr}", "is_group": 0}).insert(ignore_permissions=True)
	return full


class TestDimensions(_Base):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.A = _company("CHub Alpha", "CHA")
		cls.B = _company("CHub Beta", "CHB")
		cls.cc_main_a = "Main - CHA"
		cls.cc_ops_a = _leaf_cc("Ops", cls.A, "CHA")
		cls.cc_main_b = "Main - CHB"
		for b in ("Riyadh HQ", "Jeddah"):
			if not frappe.db.exists("Branch", b):
				frappe.get_doc({"doctype": "Branch", "branch": b}).insert(ignore_permissions=True)
		if not frappe.db.exists("User", USER):
			u = frappe.get_doc({"doctype": "User", "email": USER, "first_name": "Dim", "send_welcome_email": 0})
			u.append("roles", {"role": "Accounts User"})
			u.append("roles", {"role": "Projects User"})
			u.append("roles", {"role": "HR User"})  # Branch is usable by HR roles only in ERPNext
			u.insert(ignore_permissions=True)
		_dim_settings("Cost Center")
		_dim_settings("Branch")
		cls._grant([cls.A, cls.B])

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		super().tearDownClass()
		frappe.clear_document_cache("Company Hub Settings", "Company Hub Settings")
		frappe.clear_cache()

	@classmethod
	def _grant(cls, companies, dim_values=None):
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Company User Access", USER) if frappe.db.exists("Company User Access", USER) \
			else frappe.new_doc("Company User Access")
		doc.user = USER
		doc.enabled = 1
		doc.group_manager = 0
		doc.set("companies", [{"company": c} for c in companies])
		doc.default_company = companies[0]
		doc.set("dimension_values", [{"dimension": d, "value": v} for d, v in (dim_values or [])])
		doc.save(ignore_permissions=True)
		hub.reset_memo()

	def setUp(self):
		frappe.set_user(USER)
		hub.set_active_company(self.A)

	def tearDown(self):
		frappe.set_user("Administrator")
		hub.reset_memo()

	def _ups(self, allow):
		return {r.for_value: r.is_default for r in frappe.get_all(
			"User Permission", {"user": USER, "allow": allow}, ["for_value", "is_default"])}

	# ------------------------------------------------------------------

	def test_01_seeded_and_in_boot(self):
		frappe.set_user("Administrator")
		names = [d.dimension for d in frappe.get_single("Company Hub Settings").dimensions]
		for dt in ("Cost Center", "Branch", "Department"):
			self.assertIn(dt, names)
		frappe.set_user(USER)
		from alphax_company_hub.boot import get_hub_context

		dims = {d["dimension"]: d for d in get_hub_context()["dimensions"]}
		self.assertEqual(dims["Cost Center"]["modes"], ["Single", "Multiple", "All"])
		self.assertEqual(dims["Cost Center"]["company_bound"], 1)
		self.assertEqual(dims["Branch"]["company_bound"], 0)

	def test_02_single_sets_transaction_default(self):
		D.apply(USER, "Cost Center", "Single", [self.cc_main_a])
		self.assertEqual(frappe.defaults.get_user_default("cost_center"), self.cc_main_a)
		self.assertEqual(frappe.new_doc("Project").cost_center, self.cc_main_a)
		self.assertEqual(D.get_state("Cost Center")["values"], [self.cc_main_a])

	def test_03_other_company_value_refused(self):
		self.assertRaises(frappe.PermissionError, D.apply, USER, "Cost Center", "Single", [self.cc_main_b])
		opts = [o["value"] for o in D.get_options("Cost Center")]
		self.assertIn(self.cc_main_a, opts)
		self.assertNotIn(self.cc_main_b, opts)
		self.assertNotIn("CHub Alpha - CHA", opts)  # group cost centers are not postable

	def test_04_company_switch_resets_company_bound_dimension(self):
		D.apply(USER, "Cost Center", "Single", [self.cc_main_a])
		D.apply(USER, "Branch", "Single", ["Riyadh HQ"])
		hub.set_active_company(self.B)
		self.assertEqual(D.get_state("Cost Center")["mode"], "All")
		self.assertFalse(frappe.defaults.get_user_default("cost_center"))
		# Branch has no company: the selection survives the switch
		self.assertEqual(D.get_state("Branch")["values"], ["Riyadh HQ"])
		self.assertEqual(frappe.defaults.get_user_default("branch"), "Riyadh HQ")

	def test_05_multiple_enforced_then_all(self):
		frappe.set_user("Administrator")
		_dim_settings("Cost Center", enforce=1)
		frappe.set_user(USER)
		try:
			D.apply(USER, "Cost Center", "Multiple", [self.cc_ops_a, self.cc_main_a])
			ups = self._ups("Cost Center")
			self.assertEqual(set(ups), {self.cc_ops_a, self.cc_main_a})
			self.assertEqual(ups[self.cc_ops_a], 1)  # first pick = default
			self.assertEqual(frappe.defaults.get_user_default("cost_center"), self.cc_ops_a)
			visible = set(frappe.get_list("Cost Center", pluck="name"))
			self.assertEqual(visible, {self.cc_ops_a, self.cc_main_a})
			D.apply(USER, "Cost Center", "All", [])
			self.assertEqual(self._ups("Cost Center"), {})
			self.assertFalse(frappe.defaults.get_user_default("cost_center"))
		finally:
			frappe.set_user("Administrator")
			_dim_settings("Cost Center", enforce=0)

	def test_06_allowed_values_on_access_record(self):
		self._grant([self.A, self.B], dim_values=[("Cost Center", self.cc_ops_a)])
		frappe.set_user("Administrator")
		_dim_settings("Cost Center", enforce=1)
		try:
			frappe.set_user(USER)
			self.assertEqual([o["value"] for o in D.get_options("Cost Center")], [self.cc_ops_a])
			self.assertRaises(frappe.PermissionError, D.apply, USER, "Cost Center", "Single", [self.cc_main_a])
			D.apply(USER, "Cost Center", "All", [])
			# "All" for a restricted user = all of *their* values, enforced
			self.assertEqual(set(self._ups("Cost Center")), {self.cc_ops_a})
		finally:
			frappe.set_user("Administrator")
			_dim_settings("Cost Center", enforce=0)
			self._grant([self.A, self.B])

	def test_07_mode_not_allowed(self):
		frappe.set_user("Administrator")
		_dim_settings("Branch", allow_multiple=0)
		try:
			frappe.set_user(USER)
			self.assertRaises(frappe.ValidationError, D.apply, USER, "Branch", "Multiple", ["Riyadh HQ", "Jeddah"])
			D.apply(USER, "Branch", "Single", ["Jeddah"])
			self.assertEqual(frappe.defaults.get_user_default("branch"), "Jeddah")
		finally:
			frappe.set_user("Administrator")
			_dim_settings("Branch")

	def test_08_whitelisted_endpoint(self):
		import json

		state = D.set_dimension("Branch", "Multiple", json.dumps(["Riyadh HQ", "Jeddah"]))
		self.assertEqual(state, {"mode": "Multiple", "values": ["Riyadh HQ", "Jeddah"]})
		self.assertEqual(frappe.defaults.get_user_default("branch"), "Riyadh HQ")
		rows = D.link_query("Branch", "jed", "name", 0, 20, {"dimension": "Branch"})
		self.assertEqual(rows, [("Jeddah",)])

	def test_09_dimension_hidden_without_permission(self):
		"""A user who cannot link a Branch anywhere in ERPNext does not get a Branch picker."""
		frappe.set_user("Administrator")
		frappe.db.delete("Has Role", {"parent": USER, "role": "HR User"})
		frappe.clear_cache(user=USER)
		try:
			frappe.set_user(USER)
			dims = [d["dimension"] for d in D.get_all_states()]
			self.assertNotIn("Branch", dims)
			self.assertIn("Cost Center", dims)
			self.assertEqual(D.get_options("Branch"), [])
		finally:
			frappe.set_user("Administrator")
			frappe.get_doc("User", USER).add_roles("HR User")
