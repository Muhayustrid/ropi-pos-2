import ast
import importlib
import json
import pathlib
import re
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
APP_ROOT = pathlib.Path(__file__).resolve().parents[1]
POS_SRC_ROOT = REPO_ROOT / "POS" / "src"

ALLOWED_GUEST_ENDPOINTS = frozenset(
	{
		"ropi_pos_2.api.auth.get_branding",
		"ropi_pos_2.api.auth.login",
		"ropi_pos_2.api.purchasing.receive_hq_so_webhook",
	}
)

# Per-file allowlist of identifiers permitted inside SQL f-strings (static column tuples,
# placeholder builders, allowlisted table/column constants, and validated condition lists).
# Scoped per file so modules using frappe.qb (e.g. orders.py) cannot drift into raw SQL where_sql builders.
ALLOWED_SQL_INTERPOLATIONS_BY_FILE: dict[str, frozenset[str]] = {
	"ropi_pos_2/api/cashier.py": frozenset({"header_cols", "item_cols"}),
	"ropi_pos_2/api/common.py": frozenset({"doctype", "fieldname"}),
	"ropi_pos_2/api/finance.py": frozenset({"cols_sql", "where_sql"}),
	"ropi_pos_2/api/inventory.py": frozenset(
		{"join_type", "placeholders", "' AND '.join(ledger_conditions)", "' AND '.join(product_conditions)"}
	),
	"ropi_pos_2/api/orders.py": frozenset({"cols", "item_cols", "placeholders"}),
	"ropi_pos_2/api/purchasing.py": frozenset({"cols_sql", "doctype", "item_cols_sql"}),
	"ropi_pos_2/api/reports.py": frozenset({"join_sql", "ph", "' AND '.join(conditions)"}),
	"ropi_pos_2/api/shifts.py": frozenset({"placeholders"}),
	"ropi_pos_2/api/updates.py": frozenset({"APK_RELEASE_DOCTYPE"}),
	"ropi_pos_2/ropi_pos_2/doctype/pos_2_order/pos_2_order.py": frozenset({"UNIQUE_REQUEST_INDEX"}),
	"ropi_pos_2/ropi_pos_2/doctype/pos_2_queue_counter/pos_2_queue_counter.py": frozenset(
		{"UNIQUE_QUEUE_INDEX"}
	),
}

_FRONTEND_API_CALL_RE = re.compile(
	r"\b(callMethod|callGetMethod|uploadFile|downloadMethodFile)\s*\(\s*['\"`](ropi_pos_2\.[A-Za-z0-9_.]+)['\"`]"
)
_FRONTEND_API_STR_RE = re.compile(r"['\"`](ropi_pos_2\.api\.[A-Za-z0-9_.]+)['\"`]")


def _iter_app_python_files(*, include_tests: bool = False):
	for py_file in sorted(APP_ROOT.rglob("*.py")):
		if not include_tests and "tests" in py_file.parts:
			continue
		yield py_file


def _iter_doctype_schemas():
	for json_file in sorted((APP_ROOT / "ropi_pos_2" / "doctype").glob("*/*.json")):
		data = json.loads(json_file.read_text(encoding="utf-8"))
		if data.get("doctype") == "DocType":
			yield json_file, data


def _collect_whitelisted_endpoints() -> dict[str, dict]:
	endpoints: dict[str, dict] = {}
	for py_file in _iter_app_python_files():
		rel = py_file.relative_to(REPO_ROOT).with_suffix("")
		module_path = ".".join(rel.parts)
		tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
		for node in tree.body:
			if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
				continue
			for dec in node.decorator_list:
				if "whitelist" not in ast.unparse(dec):
					continue
				methods = None
				allow_guest = False
				if isinstance(dec, ast.Call):
					for kw in dec.keywords:
						if kw.arg == "methods":
							methods = tuple(ast.literal_eval(kw.value))
						elif kw.arg == "allow_guest":
							allow_guest = bool(ast.literal_eval(kw.value))
				missing_hints = [
					arg.arg
					for arg in (*node.args.args, *node.args.kwonlyargs)
					if arg.arg not in ("self", "cls") and arg.annotation is None
				]
				endpoints[f"{module_path}.{node.name}"] = {
					"file": str(py_file.relative_to(REPO_ROOT)),
					"lineno": node.lineno,
					"methods": methods,
					"allow_guest": allow_guest,
					"missing_hints": missing_hints,
				}
	return endpoints


def _symbol_exists_in_repo(dotted_path: str) -> bool:
	module_name, attr_name = dotted_path.rsplit(".", 1)
	mod_file = REPO_ROOT / (module_name.replace(".", "/") + ".py")
	if not mod_file.exists():
		return False
	tree = ast.parse(mod_file.read_text(encoding="utf-8"), filename=str(mod_file))
	defined = set()
	for node in tree.body:
		if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
			defined.add(node.name)
		elif isinstance(node, ast.Assign):
			for target in node.targets:
				if isinstance(target, ast.Name):
					defined.add(target.id)
	return attr_name in defined


class TestAppStructure(unittest.TestCase):
	def test_hooks_declares_no_erpnext_and_valid_spa_route(self):
		hooks = importlib.import_module("ropi_pos_2.hooks")
		self.assertEqual(hooks.app_name, "ropi_pos_2")
		self.assertEqual(hooks.required_apps, [])
		self.assertIn(
			{"from_route": "/ropi-pos-2/<path:app_path>", "to_route": "ropi-pos-2"},
			hooks.website_route_rules,
		)

	def test_install_defines_three_pos2_roles(self):
		install = importlib.import_module("ropi_pos_2.install")
		self.assertEqual(
			install.ALL_ROLES,
			("POS 2 Admin", "POS 2 Outlet Admin", "POS 2 Cashier"),
		)
		self.assertEqual(
			install.DEFAULT_ROLE_PROFILES,
			("Admin", "Admin Outlet", "Cashier"),
		)

	def test_no_erpnext_or_hrms_imports_anywhere_in_app(self):
		forbidden = {"erpnext", "hrms"}
		for py_file in _iter_app_python_files():
			tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
			for node in ast.walk(tree):
				if isinstance(node, ast.Import):
					roots = {alias.name.split(".")[0] for alias in node.names}
				elif isinstance(node, ast.ImportFrom) and node.module:
					roots = {node.module.split(".")[0]}
				else:
					continue
				self.assertFalse(
					roots & forbidden,
					f"Forbidden import {roots & forbidden} in {py_file}",
				)

	def test_all_hooks_dotted_paths_resolve(self):
		hooks = importlib.import_module("ropi_pos_2.hooks")
		paths: list[tuple[str, str]] = []
		for attr in ("after_install", "after_migrate"):
			value = getattr(hooks, attr, None)
			if isinstance(value, str):
				paths.append((attr, value))
		for value in getattr(hooks, "before_request", []):
			paths.append(("before_request", value))
		for entry in getattr(hooks, "add_to_apps_screen", []):
			perm_path = entry.get("has_permission")
			if isinstance(perm_path, str):
				paths.append(("add_to_apps_screen", perm_path))
		for dt, value in getattr(hooks, "permission_query_conditions", {}).items():
			paths.append((f"permission_query_conditions:{dt}", value))
		for dt, value in getattr(hooks, "has_permission", {}).items():
			paths.append((f"has_permission:{dt}", value))
		for dt, events in getattr(hooks, "doc_events", {}).items():
			for event, handler in events.items():
				handlers = [handler] if isinstance(handler, str) else list(handler)
				for item in handlers:
					paths.append((f"doc_events:{dt}.{event}", item))
		for sched_key, value in getattr(hooks, "scheduler_events", {}).items():
			if isinstance(value, list):
				for item in value:
					paths.append((f"scheduler_events:{sched_key}", item))
			elif isinstance(value, dict):
				for expr, items in value.items():
					for item in items:
						paths.append((f"scheduler_events:{sched_key}:{expr}", item))

		self.assertGreater(len(paths), 0)
		missing = [(label, path) for label, path in paths if not _symbol_exists_in_repo(path)]
		self.assertEqual(missing, [], f"Unresolved hook paths: {missing}")

	def test_every_doctype_registered_in_permission_hooks(self):
		hooks = importlib.import_module("ropi_pos_2.hooks")
		scoped = set(hooks._POS2_SCOPED_DOCTYPES)
		has_perm = set(hooks.has_permission.keys())
		pqc = set(hooks.permission_query_conditions.keys())

		for _, schema in _iter_doctype_schemas():
			name = schema["name"]
			if schema.get("istable"):
				continue
			if schema.get("issingle"):
				self.assertIn(name, has_perm, f"Single DocType {name} missing from has_permission")
				self.assertNotIn(
					name,
					pqc,
					f"Single DocType {name} must not be in permission_query_conditions",
				)
			else:
				self.assertIn(name, scoped, f"DocType {name} missing from hooks._POS2_SCOPED_DOCTYPES")
				self.assertIn(name, has_perm, f"DocType {name} missing from has_permission")
				self.assertIn(name, pqc, f"DocType {name} missing from permission_query_conditions")

	def test_every_whitelisted_endpoint_has_methods_and_param_type_hints(self):
		endpoints = _collect_whitelisted_endpoints()
		self.assertGreater(len(endpoints), 0)
		no_methods = [name for name, meta in endpoints.items() if not meta["methods"]]
		no_hints = [
			f"{name} ({meta['missing_hints']})"
			for name, meta in endpoints.items()
			if meta["missing_hints"]
		]
		self.assertEqual(no_methods, [], f"@frappe.whitelist missing methods=[...]: {no_methods}")
		self.assertEqual(no_hints, [], f"@frappe.whitelist missing parameter type hints: {no_hints}")

	def test_allow_guest_endpoints_match_explicit_allowlist(self):
		endpoints = _collect_whitelisted_endpoints()
		guest_endpoints = {name for name, meta in endpoints.items() if meta["allow_guest"]}
		self.assertEqual(
			guest_endpoints,
			ALLOWED_GUEST_ENDPOINTS,
			f"Unexpected allow_guest=True endpoints: {guest_endpoints ^ ALLOWED_GUEST_ENDPOINTS}",
		)

	def test_has_permission_never_returns_none(self):
		security_file = APP_ROOT / "security.py"
		tree = ast.parse(security_file.read_text(encoding="utf-8"), filename=str(security_file))
		hp_func = next(
			node
			for node in tree.body
			if isinstance(node, ast.FunctionDef) and node.name == "has_permission"
		)
		none_returns = [
			sub.lineno
			for sub in ast.walk(hp_func)
			if isinstance(sub, ast.Return)
			and (sub.value is None or (isinstance(sub.value, ast.Constant) and sub.value.value is None))
		]
		self.assertEqual(none_returns, [], f"has_permission must return bool, not None: {none_returns}")

	def test_no_frappe_qb_get_query_without_explicit_ignore_permissions(self):
		offenders: list[str] = []
		for py_file in _iter_app_python_files():
			tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
			for node in ast.walk(tree):
				if isinstance(node, ast.Call) and ast.unparse(node.func).endswith(".get_query"):
					if not any(kw.arg == "ignore_permissions" for kw in node.keywords):
						offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno}")
		self.assertEqual(offenders, [], f"get_query() without ignore_permissions=: {offenders}")

	def test_no_commit_or_rollback_in_doctype_controllers(self):
		offenders: list[str] = []
		for py_file in sorted((APP_ROOT / "ropi_pos_2" / "doctype").glob("*/*.py")):
			tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
			for node in ast.walk(tree):
				if isinstance(node, ast.Call) and ast.unparse(node.func) in (
					"frappe.db.commit",
					"frappe.db.rollback",
				):
					offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno}")
		self.assertEqual(offenders, [], f"Transaction control in DocType controller: {offenders}")

	def test_no_eval_exec_or_shell_true_anywhere(self):
		offenders: list[str] = []
		for py_file in _iter_app_python_files():
			tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
			for node in ast.walk(tree):
				if not isinstance(node, ast.Call):
					continue
				fn = ast.unparse(node.func)
				if fn in ("eval", "exec"):
					offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno} {fn}")
				if "subprocess." in fn:
					for kw in node.keywords:
						if kw.arg == "shell" and ast.unparse(kw.value) == "True":
							offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno} shell=True")
		self.assertEqual(offenders, [], f"Unsafe dynamic execution calls: {offenders}")

	def test_raw_sql_interpolations_restricted_to_known_builders(self):
		offenders: list[str] = []
		for py_file in _iter_app_python_files():
			rel = str(py_file.relative_to(REPO_ROOT))
			allowed_for_file = ALLOWED_SQL_INTERPOLATIONS_BY_FILE.get(rel, frozenset())
			tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
			for node in ast.walk(tree):
				if not (isinstance(node, ast.Call) and ast.unparse(node.func) == "frappe.db.sql"):
					continue
				if not node.args:
					continue
				first_arg = node.args[0]
				if isinstance(first_arg, ast.JoinedStr):
					for part in first_arg.values:
						if isinstance(part, ast.FormattedValue):
							expr = ast.unparse(part.value)
							if expr not in allowed_for_file:
								offenders.append(f"{rel}:{node.lineno} {{{expr}}}")
				elif isinstance(first_arg, ast.BinOp):
					offenders.append(f"{rel}:{node.lineno} BinOp SQL")
		self.assertEqual(offenders, [], f"Unapproved SQL interpolation: {offenders}")

	def test_no_negative_cashier_role_denylist_in_app(self):
		"""Enforce positive role allowlists (e.g. can_view_hpp / has_min_role) instead of `!= ROLE_CASHIER`."""
		offenders: list[str] = []
		for py_file in _iter_app_python_files():
			rel = str(py_file.relative_to(REPO_ROOT))
			tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
			for node in ast.walk(tree):
				if not isinstance(node, ast.Compare):
					continue
				if any(isinstance(op, ast.NotEq) for op in node.ops):
					sides = [ast.unparse(node.left), *(ast.unparse(c) for c in node.comparators)]
					if any("ROLE_CASHIER" in s or "POS 2 Cashier" in s for s in sides):
						offenders.append(f"{rel}:{node.lineno} {ast.unparse(node)}")
		self.assertEqual(
			offenders,
			[],
			f"Use positive allowlist helpers (can_view_hpp/has_min_role) instead of != ROLE_CASHIER: {offenders}",
		)

	def test_outlet_scoped_doctypes_enforce_set_only_once_and_secret_permlevels(self):
		schemas = {schema["name"]: schema for _, schema in _iter_doctype_schemas()}

		for name, schema in schemas.items():
			if schema.get("istable"):
				continue
			for field in schema.get("fields", []):
				if field.get("fieldname") == "outlet" and field.get("options") == "POS 2 Outlet":
					self.assertEqual(
						field.get("set_only_once"),
						1,
						f"{name}.outlet must have set_only_once=1",
					)

		outlet_fields = {f["fieldname"]: f for f in schemas["POS 2 Outlet"]["fields"]}
		for secret_field in ("hq_api_secret", "hq_webhook_secret"):
			self.assertEqual(outlet_fields[secret_field]["fieldtype"], "Password")
			self.assertEqual(outlet_fields[secret_field].get("permlevel"), 2)
		self.assertEqual(outlet_fields["hq_api_key"].get("permlevel"), 2)

		order_fields = {f["fieldname"]: f for f in schemas["POS 2 Order"]["fields"]}
		for hpp_field in ("total_hpp", "gross_profit"):
			self.assertGreaterEqual(order_fields[hpp_field].get("permlevel", 0), 1)

		order_item_fields = {f["fieldname"]: f for f in schemas["POS 2 Order Item"]["fields"]}
		for hpp_field in ("unit_hpp_snapshot", "total_hpp"):
			self.assertGreaterEqual(order_item_fields[hpp_field].get("permlevel", 0), 1)

	def test_frontend_api_calls_resolve_and_match_http_methods(self):
		endpoints = _collect_whitelisted_endpoints()
		missing: list[str] = []
		mismatches: list[str] = []
		total_refs = 0

		for src_file in sorted(POS_SRC_ROOT.rglob("*")):
			if "__tests__" in src_file.parts or src_file.suffix not in (".js", ".vue", ".ts"):
				continue
			text = src_file.read_text(encoding="utf-8")
			rel = str(src_file.relative_to(REPO_ROOT))
			for match in _FRONTEND_API_CALL_RE.finditer(text):
				helper, target = match.group(1), match.group(2)
				total_refs += 1
				if target not in endpoints:
					missing.append(f"{rel}: {helper}({target})")
					continue
				allowed = set(endpoints[target]["methods"] or ())
				expected = "GET" if helper in ("callGetMethod", "downloadMethodFile") else "POST"
				if expected not in allowed:
					mismatches.append(f"{rel}: {helper}({target}) expects {expected}, backend allows {sorted(allowed)}")
			for match in _FRONTEND_API_STR_RE.finditer(text):
				target = match.group(1)
				total_refs += 1
				if target not in endpoints:
					missing.append(f"{rel}: ref({target})")

		self.assertGreater(total_refs, 0)
		self.assertEqual(missing, [], f"Frontend references missing backend endpoints: {missing}")
		self.assertEqual(mismatches, [], f"Frontend/backend HTTP method mismatches: {mismatches}")

	def test_www_entry_preserves_boot_script_and_no_placeholder_route(self):
		www_html = (APP_ROOT / "www" / "ropi-pos-2.html").read_text(encoding="utf-8")
		self.assertIn("window.boot = {{ boot | tojson }};", www_html)

		router_js = (POS_SRC_ROOT / "router" / "index.js").read_text(encoding="utf-8")
		self.assertNotIn("PlaceholderPage", router_js)

	def test_desk_workspace_sidebar_and_desktop_icon_are_valid(self):
		hooks = importlib.import_module("ropi_pos_2.hooks")
		self.assertTrue(getattr(hooks, "add_to_apps_screen", []))
		self.assertTrue((APP_ROOT / "public" / "images" / "ropi-pos-2.svg").is_file())

		known_doctypes = {schema["name"] for _, schema in _iter_doctype_schemas()}
		ws = json.loads(
			(APP_ROOT / "ropi_pos_2" / "workspace" / "ropi_pos_2" / "ropi_pos_2.json").read_text(
				encoding="utf-8"
			)
		)
		self.assertEqual(ws["name"], "ROPI POS 2")
		self.assertEqual(ws["public"], 1)
		self.assertEqual(ws["is_hidden"], 0)
		for link in ws.get("links", []):
			if link.get("type") == "Link" and link.get("link_type") == "DocType":
				self.assertIn(link["link_to"], known_doctypes)

		sidebar = json.loads(
			(APP_ROOT / "sidebar" / "ropi_pos_2" / "ropi_pos_2.json").read_text(encoding="utf-8")
		)
		self.assertEqual(sidebar["name"], "ROPI POS 2")
		for item in sidebar.get("items", []):
			if item.get("type") == "Link" and item.get("link_type") == "DocType":
				self.assertIn(item["link_to"], known_doctypes)

		ws_sidebar = json.loads(
			(APP_ROOT / "ropi_pos_2" / "workspace_sidebar" / "ropi_pos_2" / "ropi_pos_2.json").read_text(
				encoding="utf-8"
			)
		)
		self.assertEqual(ws_sidebar["name"], "ROPI POS 2")

		dock = json.loads((APP_ROOT / "dock" / "ropi_pos_2" / "ropi_pos_2.json").read_text(encoding="utf-8"))
		self.assertEqual(dock["name"], "ropi_pos_2")
		self.assertEqual(dock["app"], "ropi_pos_2")

		icon = json.loads((APP_ROOT / "desktop_icon" / "ropi_pos_2.json").read_text(encoding="utf-8"))
		self.assertEqual(icon["name"], "ROPI POS 2")
		self.assertEqual(icon["link_type"], "Workspace Sidebar")
		self.assertEqual(icon["link_to"], "ROPI POS 2")
		self.assertEqual(icon["hidden"], 0)
