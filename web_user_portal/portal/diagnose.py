"""Portal self-check.

From the server:
    bench --site <site> execute web_user_portal.portal.diagnose.run --kwargs "{'user': 'customer@email.com'}"

From the desk: Web Portal Settings > Check Portal.
"""
import os
import sys
import traceback

import frappe
from frappe.utils import cint, cstr


def checks(user=None):
	out = []

	def add(name, ok, detail="", fix=""):
		out.append({"check": name, "ok": bool(ok), "detail": cstr(detail), "fix": fix})

	import web_user_portal

	app_dir = os.path.dirname(web_user_portal.__file__)
	add("App version", True, f"{web_user_portal.__version__} (Python {sys.version.split()[0]})")
	add("App folder", True, app_dir)

	apps = frappe.get_installed_apps()
	add("Installed on this site", "web_user_portal" in apps, ", ".join(apps), "bench --site <site> install-app web_user_portal")

	# ---------------- code that is actually loaded
	renderers = frappe.get_hooks("page_renderer") or []
	add(
		"Portal page handler loaded",
		"web_user_portal.portal.page.PortalPage" in renderers,
		", ".join(renderers) or "none",
		"Files are not updated or the server was not restarted: git pull, then bench restart and clear-cache",
	)
	redirects = [r.get("source") for r in (frappe.get_hooks("website_redirects") or []) if isinstance(r, dict)]
	add("Old portal pages redirect to /portal", any("(me|" in cstr(s) for s in redirects), "; ".join(map(cstr, redirects)) or "none")
	home_hooks = frappe.get_hooks("get_website_user_home_page") or []
	add(
		"Login lands on /portal",
		bool(home_hooks) and home_hooks[-1] == "web_user_portal.install.website_user_home_page",
		", ".join(home_hooks) or "none",
		"Another app sets the website home page and was installed after this app",
	)
	resolvers = frappe.get_hooks("website_path_resolver") or []
	add("No other app replaces website routing", not resolvers, ", ".join(resolvers) or "none", "An app defines website_path_resolver; /portal may be routed elsewhere")

	# which handler would serve /portal
	try:
		from frappe.website.path_resolver import PathResolver

		endpoint, renderer = PathResolver("portal").resolve()
		name = type(renderer).__name__
		add("/portal is served by the portal", name == "PortalPage", f"{name} (endpoint: {endpoint})", "bench restart, then clear-cache and clear-website-cache")
	except Exception:
		add("/portal is served by the portal", False, _short_tb())

	# conflicting website records
	for doctype, field in (("Web Page", "route"), ("Web Form", "route"), ("Blog Post", "route")):
		try:
			hit = frappe.db.get_value(doctype, {field: ["like", "portal%"]}, "name")
			add(f"No {doctype} uses /portal", not hit, hit or "", f"Change the route of {doctype} '{hit}'")
		except Exception:
			pass
	try:
		rr = frappe.db.sql("select source, target from `tabWebsite Route Redirect` where source like %s", ("%portal%",))
		add("No website redirect for /portal", not rr, "; ".join(f"{a} -> {b}" for a, b in rr), "Website Settings > Route Redirects: remove the /portal rule")
	except Exception:
		pass

	# ---------------- settings and data
	try:
		s = frappe.get_cached_doc("Web Portal Settings")
		add("Customer portal switched on", cint(s.enable_customer_portal), "", "Web Portal Settings > General")
		add("Supplier portal", True, "on" if cint(s.enable_supplier_portal) else "off (switch on only if suppliers use the portal)")
	except Exception:
		add("Settings readable", False, _short_tb())
	docs = frappe.get_all("Web Portal Document", filters={"enabled": 1}, pluck="name")
	add("Documents shared with the portal", bool(docs), ", ".join(docs) or "none", "Web Portal Settings > Documents > Add recommended")

	assets = os.path.join(frappe.local.sites_path, "assets", "web_user_portal", "portal", "app.js")
	add("Portal screen files built", os.path.exists(assets), assets, "bench build --app web_user_portal")

	# ---------------- page as a visitor (not signed in)
	_as(None, "Visitor", add)

	# ---------------- page as the given portal user
	if user:
		user = cstr(user).strip()
		if not frappe.db.exists("User", user):
			add(f"User {user}", False, "No such user")
		else:
			u = frappe.db.get_value("User", user, ["enabled", "user_type"], as_dict=True)
			add(f"{user}: enabled", cint(u.enabled), "", "Open the User and tick Enabled")
			add(f"{user}: is a Website User", u.user_type == "Website User", u.user_type, "Set User Type to Website User")
			wpu = frappe.db.get_value("Web Portal User", {"user": user}, ["name", "enabled", "customer", "supplier", "portal_role"], as_dict=True)
			add(f"{user}: has Web Portal User record", bool(wpu), "", "Create a Web Portal User for this user")
			if wpu:
				add(f"{user}: portal access enabled", cint(wpu.enabled), "", "Tick Enabled on the Web Portal User")
				add(f"{user}: linked account", wpu.customer or wpu.supplier, f"Customer: {wpu.customer or '-'} · Supplier: {wpu.supplier or '-'} · Role: {wpu.portal_role or 'full access'}")
			for doctype, label in (("Role", "role home page"),):
				try:
					rows = frappe.db.sql(
						"select r.name, r.home_page from `tabRole` r join `tabHas Role` h on h.role=r.name where h.parent=%s and ifnull(r.home_page,'')!=''",
						(user,),
					)
					add(f"{user}: no {label} overrides the portal", not rows, "; ".join(f"{a}: {b}" for a, b in rows), "Open each Role listed and empty Home Page")
				except Exception:
					pass
			try:
				dph = frappe.db.get_single_value("Portal Settings", "default_portal_home")
				add("Portal Settings home does not override the portal", not dph or "portal" in cstr(dph), dph or "empty", "Portal Settings > empty Default Portal Home")
			except Exception:
				pass
			_as(user, user, add)

	return out


def _as(user, label, add):
	from web_user_portal.portal import access
	from web_user_portal.portal import page as portal_page

	previous = frappe.session.user
	try:
		frappe.set_user(user or "Guest")
		frappe.local.wup_accounts = {}
		try:
			if user:
				from frappe.website.utils import get_home_page

				frappe.cache.hdel("home_page", user)
				home = get_home_page()
				add(f"{label}: home page after login", cstr(home).strip("/") == "portal", home, "See the Role / Portal Settings checks above")
				acc = access.get_account(user)
				add(f"{label}: portal account found", bool(acc), ", ".join(m for m in (acc.modes if acc else [])) if acc else "not linked or switched off")
			parts = portal_page.page_parts()
			add(f"{label}: portal page builds", True, f"{len(parts['boot_json'])} bytes")
		except Exception:
			add(f"{label}: portal page builds", False, _short_tb())
	finally:
		frappe.set_user(previous)
		frappe.local.wup_accounts = {}


def _short_tb():
	lines = traceback.format_exc().strip().splitlines()
	keep = [ln for ln in lines if "web_user_portal" in ln or ln.startswith(("  File", "    ")) is False]
	return "\n".join((keep or lines)[-12:])


def run(user=None):
	"""Print the check results (bench execute)."""
	frappe.set_user("Administrator")
	results = checks(user)
	bad = 0
	for r in results:
		mark = "OK  " if r["ok"] else "FAIL"
		if not r["ok"]:
			bad += 1
		print(f"[{mark}] {r['check']}" + (f"  ->  {r['detail']}" if r["detail"] else ""))
		if not r["ok"] and r["fix"]:
			print(f"        fix: {r['fix']}")
	print(f"\n{len(results) - bad} OK, {bad} problem(s)")
