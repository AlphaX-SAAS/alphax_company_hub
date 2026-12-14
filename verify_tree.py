#!/usr/bin/env python3
"""Structural guard for alphax_company_hub - run before every push: python3 verify_tree.py"""

import ast
import csv
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent
APP = ROOT / "alphax_company_hub"
MOD = APP / "company_hub"
errors: list[str] = []


def err(msg):
	errors.append(msg)


# 1. required files
for rel in [
	"pyproject.toml", "README.md", "license.txt",
	"alphax_company_hub/__init__.py", "alphax_company_hub/hooks.py", "alphax_company_hub/modules.txt",
	"alphax_company_hub/patches.txt", "alphax_company_hub/public/js/company_hub.js",
	"alphax_company_hub/public/css/company_hub.css", "alphax_company_hub/translations/ar.csv",
]:
	if not (ROOT / rel).exists():
		err(f"missing {rel}")

# 2. every python file parses; every package dir has __init__.py
for py in APP.rglob("*.py"):
	try:
		ast.parse(py.read_text(), str(py))
	except SyntaxError as e:
		err(f"syntax error {py}: {e}")
for d in [p for p in APP.rglob("*") if p.is_dir() and p.name not in ("public", "js", "css", "translations", "__pycache__")]:
	if not (d / "__init__.py").exists():
		err(f"missing __init__.py in {d.relative_to(ROOT)}")

# 3. version consistency
init_v = re.search(r'__version__\s*=\s*"([^"]+)"', (APP / "__init__.py").read_text()).group(1)
hooks_v = re.search(r'app_version\s*=\s*"([^"]+)"', (APP / "hooks.py").read_text()).group(1)
if init_v != hooks_v:
	err(f"version mismatch __init__ {init_v} vs hooks {hooks_v}")

# 4. doctype json: folder == scrubbed name, module, fields referenced in field_order exist
doctypes = {}
for j in (MOD / "doctype").glob("*/*.json"):
	d = json.loads(j.read_text())
	name = d.get("name")
	doctypes[name] = d
	if j.parent.name != name.lower().replace(" ", "_") or j.stem != j.parent.name:
		err(f"doctype folder mismatch {j}")
	if d.get("module") != "Company Hub":
		err(f"{name}: wrong module")
	names = [f["fieldname"] for f in d.get("fields", [])]
	if sorted(names) != sorted(d.get("field_order", [])):
		err(f"{name}: field_order does not match fields")
	if len(set(names)) != len(names):
		err(f"{name}: duplicate fieldnames")
	ctrl = j.with_suffix(".py")
	if not ctrl.exists():
		err(f"{name}: missing controller")
for name, d in doctypes.items():
	for f in d["fields"]:
		if f["fieldtype"] in ("Table", "Table MultiSelect"):
			child = doctypes.get(f.get("options"))
			if not child or not child.get("istable"):
				err(f"{name}.{f['fieldname']}: child doctype {f.get('options')} missing/not istable")

# 5. hooks reference importable dotted paths inside this app
hooks_src = (APP / "hooks.py").read_text()
for path in set(re.findall(r'"(alphax_company_hub\.[a-z_.]+)"', hooks_src)):
	mod, _, attr = path.rpartition(".")
	f = ROOT / (mod.replace(".", "/") + ".py")
	if not f.exists():
		err(f"hook target module missing: {path}")
	elif not re.search(rf"^def {attr}\b", f.read_text(), re.M):
		err(f"hook target function missing: {path}")

# 6. whitelisted js calls point at real whitelisted functions
js_calls = set()
for js in APP.rglob("*.js"):
	js_calls |= set(re.findall(r'"(alphax_company_hub\.[a-z_.]+)"', js.read_text()))
for path in js_calls:
	mod, _, attr = path.rpartition(".")
	f = ROOT / (mod.replace(".", "/") + ".py")
	src = f.read_text() if f.exists() else ""
	if not re.search(rf"@frappe\.whitelist\([^)]*\)\n(?:@[^\n]+\n)*def {attr}\b", src):
		err(f"js calls non-whitelisted/missing method: {path}")

# 7. translations well-formed
for row in csv.reader((APP / "translations/ar.csv").open()):
	if len(row) != 3:
		err(f"bad translation row: {row}")

# 8. no third-party product names in shipped code
for p in APP.rglob("*"):
	if p.is_file() and p.suffix in (".py", ".js", ".json", ".css"):
		if re.search(r"\bodoo\b", p.read_text(), re.I):
			err(f"third-party product name in {p.relative_to(ROOT)}")

if errors:
	print("verify_tree: FAIL")
	for e in errors:
		print("  -", e)
	sys.exit(1)
print(f"verify_tree: OK ({len(doctypes)} doctypes, {len(js_calls)} js->py calls checked, v{init_v})")
