import inspect
import json
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import frappe
import frappe.app
from frappe.exceptions import FrappeTypeError
from frappe.sessions import clear_sessions
from frappe.tests import IntegrationTestCase
from frappe.utils.password import update_password
from werkzeug.test import Client
from werkzeug.wrappers import Response

from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access
from ropi_pos_2.ropi_pos_2.tests.test_transaction_doctypes import make_shift

PERMLEVEL1_OUTLET_FIELDS = (
	"hq_bridge_mode",
	"hq_base_url",
	"hq_customer_name",
	"hq_auto_submit_so",
)


class TestAuthApiAndRoutes(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet(
			"AUTH-A",
			"Auth Outlet A",
			is_training=1,
			hq_bridge_mode="Remote REST API",
			hq_base_url="https://hq.example.com",
			hq_customer_name="HQ Customer A",
			hq_api_key="SECRET-KEY-123",
			hq_api_secret="TOP-SECRET-VALUE-999",
		)
		self.outlet_b = make_outlet("AUTH-B", "Auth Outlet B")
		self.outlet_inactive = make_outlet("AUTH-OFF", "Auth Outlet Inactive", is_active=0)

		self.cashier_a = make_user("pos2-auth-cashier-a@example.com")
		self.cashier_ab = make_user("pos2-auth-cashier-ab@example.com")
		self.manager_a = make_user("pos2-auth-manager-a@example.com")
		self.global_admin = make_user("pos2-auth-gadmin@example.com")
		self.no_access_user = make_user("pos2-auth-noaccess@example.com")
		self.inactive_user = make_user("pos2-auth-inactive@example.com")

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(
			self.cashier_ab.name, ROLE_CASHIER, [self.outlet_a.name, self.outlet_b.name]
		)
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)
		make_user_access(self.inactive_user.name, ROLE_CASHIER, [self.outlet_a.name], is_active=0)

		self.shift_a = make_shift(self.outlet_a.name, self.cashier_a.name, shift_label="Pagi")

		settings = frappe.get_single("POS 2 Settings")
		settings.app_name = "ROPI POS Test"
		settings.app_logo = "/files/test-logo.png"
		settings.save(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.defaults.clear_default("ropi_pos_2_active_outlet")
		frappe.db.rollback()
		frappe.clear_document_cache("POS 2 Settings", "POS 2 Settings")

	def test_guest_branding_returns_app_name(self):
		from ropi_pos_2.api import auth

		frappe.set_user("Guest")
		branding = auth.get_branding()
		self.assertEqual(branding["app_name"], "ROPI POS Test")
		self.assertEqual(branding["app_logo"], "/files/test-logo.png")

		# Enforce Frappe v16 whitelist hardening (explicit methods + type hints).
		# Frappe v16 automatically appends QUERY when GET is allowed.
		expected_methods = {
			auth.get_branding: (True, {"GET", "POST", "QUERY"}),
			auth.login: (True, {"POST"}),
			auth.logout: (False, {"POST"}),
			auth.get_context: (False, {"GET", "POST", "QUERY"}),
			auth.switch_outlet: (False, {"POST"}),
		}
		for fn, (is_guest, methods) in expected_methods.items():
			self.assertIn(fn, frappe.whitelisted)
			self.assertEqual(fn in frappe.guest_methods, is_guest)
			self.assertEqual(set(frappe.allowed_http_methods_for_whitelisted_func[fn]), methods)
			sig = inspect.signature(fn)
			self.assertIs(sig.return_annotation, dict)
			for param in sig.parameters.values():
				self.assertIsNot(param.annotation, inspect.Parameter.empty)

	def test_guest_and_unauthorized_user_rejected_in_get_context(self):
		from ropi_pos_2.api import auth

		frappe.set_user("Guest")
		with self.assertRaises(frappe.AuthenticationError):
			auth.get_context()

		for user in (self.no_access_user.name, self.inactive_user.name):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError):
				auth.get_context()

	def test_get_context_and_switch_outlet_omit_hq_secret(self):
		from ropi_pos_2.api import auth

		# Cashier receives only safe permlevel-0 operational fields and active shift.
		frappe.set_user(self.cashier_a.name)
		cashier_ctx = auth.get_context()
		serialized_cashier = json.dumps(cashier_ctx, default=str)
		self.assertNotIn("SECRET-KEY-123", serialized_cashier)
		self.assertNotIn("TOP-SECRET-VALUE-999", serialized_cashier)
		self.assertNotIn("hq_api_key", serialized_cashier)
		self.assertNotIn("hq_api_secret", serialized_cashier)
		self.assertEqual(cashier_ctx["active_outlet"]["name"], self.outlet_a.name)
		self.assertEqual(cashier_ctx["active_outlet"]["is_training"], 1)
		self.assertEqual([o["name"] for o in cashier_ctx["outlets"]], [self.outlet_a.name])
		self.assertEqual(cashier_ctx["active_shift"]["name"], self.shift_a.name)
		self.assertTrue(isinstance(cashier_ctx.get("csrf_token"), str) and cashier_ctx["csrf_token"])
		self.assertGreaterEqual(cashier_ctx["settings"]["min_supported_apk_version_code"], 1)
		self.assertNotIn("min_supported_apk_version_code", auth.get_branding())
		frappe.db.set_single_value("POS 2 Settings", "min_supported_apk_version_code", 7)
		self.assertEqual(auth.get_context()["settings"]["min_supported_apk_version_code"], 7)
		frappe.db.set_single_value("POS 2 Settings", "min_supported_apk_version_code", 1)
		for field in PERMLEVEL1_OUTLET_FIELDS:
			self.assertNotIn(field, cashier_ctx["active_outlet"])

		# Manager and Global Admin see permlevel-1 fields, still never HQ credentials.
		for user in (self.manager_a.name, self.global_admin.name):
			frappe.set_user(user)
			ctx = auth.get_context(outlet=self.outlet_a.name)
			serialized = json.dumps(ctx, default=str)
			self.assertNotIn("SECRET-KEY-123", serialized)
			self.assertNotIn("TOP-SECRET-VALUE-999", serialized)
			self.assertNotIn("hq_api_key", ctx["active_outlet"])
			self.assertNotIn("hq_api_secret", ctx["active_outlet"])
			for outlet in ctx["outlets"]:
				self.assertNotIn("hq_api_key", outlet)
				self.assertNotIn("hq_api_secret", outlet)
			for field in PERMLEVEL1_OUTLET_FIELDS:
				self.assertIn(field, ctx["active_outlet"])

		# Multi-outlet cashier persists switched outlet as user default.
		frappe.set_user(self.cashier_ab.name)
		switched = auth.switch_outlet(self.outlet_b.name)
		self.assertEqual(switched["active_outlet"]["name"], self.outlet_b.name)
		self.assertEqual(
			frappe.defaults.get_user_default("ropi_pos_2_active_outlet", user=self.cashier_ab.name),
			self.outlet_b.name,
		)
		self.assertEqual(auth.get_context()["active_outlet"]["name"], self.outlet_b.name)
		# Explicit outlet param overrides for this call only.
		override = auth.get_context(outlet=self.outlet_a.name)
		self.assertEqual(override["active_outlet"]["name"], self.outlet_a.name)
		self.assertEqual(
			frappe.defaults.get_user_default("ropi_pos_2_active_outlet", user=self.cashier_ab.name),
			self.outlet_b.name,
		)

	def test_get_context_falls_back_when_default_invalid_or_inactive(self):
		from ropi_pos_2.api import auth

		frappe.set_user(self.cashier_a.name)
		frappe.defaults.set_user_default(
			"ropi_pos_2_active_outlet", self.outlet_b.name, user=self.cashier_a.name
		)
		self.assertEqual(auth.get_context()["active_outlet"]["name"], self.outlet_a.name)

		frappe.set_user(self.global_admin.name)
		with self.assertRaises(frappe.ValidationError):
			auth.get_context(outlet=self.outlet_inactive.name)
		with self.assertRaises(frappe.ValidationError):
			auth.switch_outlet(self.outlet_inactive.name)

		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			auth.get_context(outlet=self.outlet_b.name)

	def test_switch_outlet_unauthorized_raises_permission_error(self):
		from ropi_pos_2.api import auth

		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			auth.switch_outlet(self.outlet_b.name)
		with self.assertRaises(frappe.PermissionError):
			auth.switch_outlet("")

		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			auth.switch_outlet(self.outlet_a.name)

	def test_non_string_type_confusion_inputs_rejected(self):
		from ropi_pos_2.api import auth

		frappe.set_user("Guest")
		with self.assertRaises(FrappeTypeError):
			auth.login(usr=["a"], pwd="secret-pass")

		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(FrappeTypeError):
			auth.get_context(outlet=["x"])
		with self.assertRaises(FrappeTypeError):
			auth.switch_outlet(outlet=["x"])

	def test_login_and_logout_use_login_manager(self):
		from ropi_pos_2.api import auth

		fake_lm = MagicMock()
		fake_lm.user = self.cashier_a.name
		fake_lm.force_user_to_reset_password.return_value = False

		def fake_post_login():
			frappe.set_user(fake_lm.user)
			frappe.local.response["home_page"] = "/app"
			frappe.local.response["redirect_to"] = "/app/secret"

		fake_lm.post_login.side_effect = fake_post_login

		frappe.set_user("Guest")
		frappe.local.form_dict["pwd"] = "secret-pass"
		with (
			patch.object(auth, "_get_login_manager", return_value=fake_lm),
			patch("ropi_pos_2.api.auth.should_run_2fa", return_value=False),
		):
			resp = auth.login(
				self.cashier_a.name,
				"secret-pass",
				redirect_to="/ropi-pos-2/shifts",
			)
		self.assertEqual(resp["user"], self.cashier_a.name)
		self.assertEqual(resp["redirect_to"], "/ropi-pos-2/shifts")
		self.assertTrue(isinstance(resp.get("csrf_token"), str) and resp["csrf_token"])
		fake_lm.authenticate.assert_called_once_with(user=self.cashier_a.name, pwd="secret-pass")
		fake_lm.post_login.assert_called_once()
		self.assertNotIn("pwd", frappe.local.form_dict)
		self.assertNotIn("home_page", frappe.local.response)
		self.assertNotIn("redirect_to", frappe.local.response)

		# Open-redirect targets are sanitized to /ropi-pos-2.
		fake_lm.reset_mock()
		frappe.set_user("Guest")
		with (
			patch.object(auth, "_get_login_manager", return_value=fake_lm),
			patch("ropi_pos_2.api.auth.should_run_2fa", return_value=False),
		):
			resp_bad = auth.login(self.cashier_a.name, "secret-pass", redirect_to="https://evil.example")
		self.assertEqual(resp_bad["redirect_to"], "/ropi-pos-2")

		# Early validation failure still scrubs pwd from form_dict.
		fake_lm.reset_mock()
		frappe.set_user("Guest")
		frappe.local.form_dict["pwd"] = "secret-pass"
		with self.assertRaises(frappe.AuthenticationError):
			auth.login("", "secret-pass")
		self.assertNotIn("pwd", frappe.local.form_dict)

		# Authentication failure still scrubs pwd from form_dict.
		fake_lm.reset_mock()
		fake_lm.authenticate.side_effect = frappe.AuthenticationError("Invalid login credentials")
		frappe.set_user("Guest")
		frappe.local.form_dict["pwd"] = "wrong-pass"
		with patch.object(auth, "_get_login_manager", return_value=fake_lm):
			with self.assertRaises(frappe.AuthenticationError):
				auth.login(self.cashier_a.name, "wrong-pass")
		self.assertNotIn("pwd", frappe.local.form_dict)
		fake_lm.authenticate.side_effect = None

		# disable_user_pass_login blocks password logins and scrubs pwd.
		fake_lm.reset_mock()
		frappe.set_user("Guest")
		frappe.local.form_dict["pwd"] = "secret-pass"
		with (
			patch.object(auth, "_get_login_manager", return_value=fake_lm),
			patch("ropi_pos_2.api.auth.frappe.get_system_settings", return_value=1),
		):
			with self.assertRaises(frappe.AuthenticationError):
				auth.login(self.cashier_a.name, "secret-pass")
		self.assertNotIn("pwd", frappe.local.form_dict)
		fake_lm.authenticate.assert_not_called()

		# Valid credentials for a user without POS 2 access are rejected before post_login().
		fake_lm.reset_mock()
		fake_lm.user = self.no_access_user.name
		frappe.set_user("Guest")
		frappe.local.form_dict["pwd"] = "secret-pass"
		with (
			patch.object(auth, "_get_login_manager", return_value=fake_lm),
			patch("ropi_pos_2.api.auth.should_run_2fa", return_value=False),
		):
			with self.assertRaises(frappe.PermissionError):
				auth.login(self.no_access_user.name, "secret-pass")
		self.assertNotIn("pwd", frappe.local.form_dict)
		fake_lm.post_login.assert_not_called()

		# 2FA-enabled accounts must not bypass OTP verification.
		fake_lm.reset_mock()
		fake_lm.user = self.cashier_a.name
		frappe.set_user("Guest")
		frappe.local.form_dict["pwd"] = "secret-pass"
		with (
			patch.object(auth, "_get_login_manager", return_value=fake_lm),
			patch("ropi_pos_2.api.auth.should_run_2fa", return_value=True),
		):
			with self.assertRaises(frappe.AuthenticationError):
				auth.login(self.cashier_a.name, "secret-pass")
		self.assertNotIn("pwd", frappe.local.form_dict)
		fake_lm.post_login.assert_not_called()

		# Expired passwords must not bypass reset enforcement.
		fake_lm.reset_mock()
		fake_lm.user = self.cashier_a.name
		fake_lm.force_user_to_reset_password.return_value = True
		frappe.set_user("Guest")
		frappe.local.form_dict["pwd"] = "secret-pass"
		with (
			patch.object(auth, "_get_login_manager", return_value=fake_lm),
			patch("ropi_pos_2.api.auth.should_run_2fa", return_value=False),
		):
			with self.assertRaises(frappe.AuthenticationError):
				auth.login(self.cashier_a.name, "secret-pass")
		self.assertNotIn("pwd", frappe.local.form_dict)
		fake_lm.post_login.assert_not_called()

		# Logout delegates to LoginManager.logout().
		fake_lm.reset_mock()
		frappe.set_user(self.cashier_a.name)
		with patch.object(auth, "_get_login_manager", return_value=fake_lm):
			logout_resp = auth.logout()
		fake_lm.logout.assert_called_once()
		self.assertEqual(logout_resp, {"ok": True})


class TestAuthRoutesWSGI(IntegrationTestCase):
	"""Separate class so WSGI requests never collide with uncommitted DB locks from setUp()."""

	def setUp(self):
		self.orig_user = frappe.session.user

	def tearDown(self):
		frappe.set_user(self.orig_user)

	def test_spa_deep_link_returns_200(self):
		site = frappe.local.site
		sites_path = frappe.local.sites_path
		try:
			with (
				patch.object(frappe.app, "_site", site),
				patch.object(frappe.app, "_sites_path", sites_path),
			):
				client = Client(frappe.app.application, Response)
				for path in ("/ropi-pos-2", "/ropi-pos-2/reports/sales"):
					resp = client.get(
						path,
						headers={"Accept": "text/html", "X-Frappe-Site-Name": site},
					)
					self.assertEqual(resp.status_code, 200, f"{path} returned {resp.status_code}")
					self.assertEqual(resp.headers.get("Cache-Control"), "no-store")
					body = resp.get_data(as_text=True)
					self.assertIn('lang="id"', body)
					self.assertIn('<div id="app"></div>', body)
					self.assertIn("window.boot =", body)
		finally:
			frappe.init(site, sites_path=sites_path, force=True)
			frappe.connect()
			frappe.set_user(self.orig_user)

	def test_sw_endpoint_headers(self):
		site = frappe.local.site
		sites_path = frappe.local.sites_path
		app_path = Path(frappe.get_app_path("ropi_pos_2"))
		sw_path = app_path / "public" / "pos" / "sw.js"
		created_dirs: list[Path] = []
		original_content: bytes | None = None

		if sw_path.exists():
			original_content = sw_path.read_bytes()
			sw_path.unlink()

		try:
			with (
				patch.object(frappe.app, "_site", site),
				patch.object(frappe.app, "_sites_path", sites_path),
			):
				client = Client(frappe.app.application, Response)
				missing_resp = client.get(
					"/ropi-pos-2-sw.js",
					headers={"X-Frappe-Site-Name": site},
				)
				self.assertEqual(missing_resp.status_code, 404)

				for candidate in (app_path / "public", app_path / "public" / "pos"):
					if not candidate.exists():
						candidate.mkdir()
						created_dirs.append(candidate)
				sw_marker = "// ropi-pos-2 test service worker"
				sw_path.write_text(f"{sw_marker}\n", encoding="utf-8")

				ok_resp = client.get(
					"/ropi-pos-2-sw.js",
					headers={"X-Frappe-Site-Name": site},
				)
				self.assertEqual(ok_resp.status_code, 200)
				self.assertIn(sw_marker, ok_resp.get_data(as_text=True))
				self.assertIn("no-cache", ok_resp.headers.get("Cache-Control", ""))
				self.assertEqual(ok_resp.headers.get("Service-Worker-Allowed"), "/ropi-pos-2")
				self.assertIn("javascript", ok_resp.headers.get("Content-Type", ""))
		finally:
			if original_content is not None:
				sw_path.parent.mkdir(parents=True, exist_ok=True)
				sw_path.write_bytes(original_content)
			elif sw_path.exists():
				sw_path.unlink()
			for d in reversed(created_dirs):
				if d.exists() and not any(d.iterdir()):
					d.rmdir()
			frappe.init(site, sites_path=sites_path, force=True)
			frappe.connect()
			frappe.set_user(self.orig_user)

	def test_wsgi_login_and_logout_round_trip(self):
		site = frappe.local.site
		sites_path = frappe.local.sites_path
		outlet_code = "AUTH-WSGI"
		email = "pos2-auth-wsgi-cashier@example.com"
		password = "Pos2-Test-Password-123!"

		try:
			frappe.set_user("Administrator")
			outlet = make_outlet(outlet_code, "Auth WSGI Outlet")
			user = make_user(email)
			update_password(user.name, password)
			make_user_access(user.name, ROLE_CASHIER, [outlet.name])
			frappe.cache.hset("redirect_after_login", user.name, "/app/should-be-stripped")
			frappe.db.commit()

			with (
				patch.object(frappe.app, "_site", site),
				patch.object(frappe.app, "_sites_path", sites_path),
			):
				client = Client(frappe.app.application, Response)
				login_resp = client.post(
					"/api/method/ropi_pos_2.api.auth.login",
					data={
						"usr": email,
						"pwd": password,
						"redirect_to": "/ropi-pos-2/shifts",
					},
					headers={"X-Frappe-Site-Name": site, "Accept": "application/json"},
				)
				self.assertEqual(login_resp.status_code, 200, login_resp.get_data(as_text=True))
				login_data = json.loads(login_resp.get_data(as_text=True))
				self.assertEqual(login_data["message"]["user"], email)
				self.assertEqual(login_data["message"]["redirect_to"], "/ropi-pos-2/shifts")
				self.assertTrue(
					isinstance(login_data["message"].get("csrf_token"), str)
					and login_data["message"]["csrf_token"]
				)
				self.assertNotIn("home_page", login_data)
				self.assertNotIn("redirect_to", login_data)

				set_cookies = login_resp.headers.getlist("Set-Cookie")
				sid_cookie = next((c for c in set_cookies if c.startswith("sid=")), "")
				self.assertTrue(sid_cookie)
				self.assertFalse(sid_cookie.startswith("sid=Guest"))

				ctx_resp = client.get(
					"/api/method/ropi_pos_2.api.auth.get_context",
					headers={"X-Frappe-Site-Name": site, "Accept": "application/json"},
				)
				self.assertEqual(ctx_resp.status_code, 200)
				ctx_data = json.loads(ctx_resp.get_data(as_text=True))
				self.assertEqual(ctx_data["message"]["active_outlet"]["name"], outlet_code)
				self.assertTrue(
					isinstance(ctx_data["message"].get("csrf_token"), str)
					and ctx_data["message"]["csrf_token"]
				)

				spa_resp = client.get(
					"/ropi-pos-2",
					headers={"X-Frappe-Site-Name": site, "Accept": "text/html"},
				)
				match = re.search(r"window\.boot = (\{.*?\});", spa_resp.get_data(as_text=True))
				self.assertIsNotNone(match)
				csrf_token = json.loads(match.group(1))["csrf_token"]

				logout_resp = client.post(
					"/api/method/ropi_pos_2.api.auth.logout",
					headers={
						"X-Frappe-Site-Name": site,
						"Accept": "application/json",
						"X-Frappe-CSRF-Token": csrf_token,
					},
				)
				self.assertEqual(logout_resp.status_code, 200, logout_resp.get_data(as_text=True))
				logout_data = json.loads(logout_resp.get_data(as_text=True))
				self.assertEqual(logout_data["message"], {"ok": True})

				after_logout = client.get(
					"/api/method/ropi_pos_2.api.auth.get_context",
					headers={"X-Frappe-Site-Name": site, "Accept": "application/json"},
				)
				self.assertEqual(after_logout.status_code, 401)
		finally:
			frappe.init(site, sites_path=sites_path, force=True)
			frappe.connect()
			frappe.set_user("Administrator")
			frappe.cache.hdel("redirect_after_login", email)
			clear_sessions(user=email, force=True)
			frappe.db.delete("Activity Log", {"user": email})
			if frappe.db.exists("POS 2 User Access", email):
				frappe.delete_doc("POS 2 User Access", email, ignore_permissions=True, force=True)
			if frappe.db.exists("User", email):
				frappe.delete_doc("User", email, ignore_permissions=True, force=True)
			if frappe.db.exists("POS 2 Outlet", outlet_code):
				frappe.delete_doc("POS 2 Outlet", outlet_code, ignore_permissions=True, force=True)
			frappe.db.commit()
			frappe.set_user(self.orig_user)
