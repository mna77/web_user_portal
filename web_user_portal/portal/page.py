"""Serves /portal and every page below it.

The portal is a single self-contained HTML page. It is served by this handler
(registered as a page renderer in hooks.py) instead of the normal website page
builder, so website themes, web pages, templates or website hooks from other apps
on the site can never change or break it.

If something does go wrong, the visitor sees a branded message with a reference
code and the full details are written to the Error Log under the same code.
"""
import html
import json
import zlib

import frappe
from frappe.website.page_renderers.base_renderer import BaseRenderer

ROUTE = "portal"


def is_portal_path(path):
	path = (path or "").strip("/ ")
	return path == ROUTE or path.startswith(ROUTE + "/")


class PortalPage(BaseRenderer):
	def can_render(self):
		if is_portal_path(self.path):
			return True
		# website_route_rules map /portal/<anything> to "portal"; check the real URL too
		request = getattr(frappe.local, "request", None)
		return bool(request and is_portal_path(getattr(request, "path", "")))

	def render(self):
		page_html, status = render_portal()
		return self.build_response(
			page_html,
			status,
			{
				"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
				"X-Robots-Tag": "noindex, nofollow",
				"X-Content-Type-Options": "nosniff",
				"Referrer-Policy": "same-origin",
			},
		)


# ------------------------------------------------------------------ page html
def _asset_version(boot):
	row = frappe.db.sql(
		"select `value` from `tabSingles` where `doctype`=%s and `field`='modified' limit 1",
		("Web Portal Settings",),
	)
	stamp = row[0][0] if row else ""
	return f"{boot.get('version', '0')}-{zlib.crc32(str(stamp).encode()) % 100000}"


def page_parts():
	"""Everything the page needs. Raises on failure (used by the page and by the check tool)."""
	from web_user_portal.portal.boot import build_boot

	boot = build_boot()
	branding = boot["branding"]
	return {
		"title": branding.get("portal_name") or "Portal",
		"favicon": branding.get("favicon") or "",
		"primary": branding.get("primary") or "#2563eb",
		"accent": branding.get("accent") or "#0ea5e9",
		"version": _asset_version(boot),
		# "</" is escaped so no value can close the script tag
		"boot_json": json.dumps(boot, default=str).replace("</", "<\\/"),
	}


def render_portal():
	try:
		parts = page_parts()
		return _page(parts), 200
	except Exception:
		reference = _log_failure()
		return _error_page(reference), 500


def _page(p):
	e = html.escape
	favicon = f'<link rel="icon" href="{e(p["favicon"])}">' if p["favicon"] else ""
	return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex, nofollow">
<meta name="theme-color" content="{e(p["primary"])}">
<title>{e(p["title"])}</title>
{favicon}
<link rel="stylesheet" href="/assets/web_user_portal/portal/app.css?v={e(p["version"])}">
<style>:root{{--wup-primary:{e(p["primary"])};--wup-accent:{e(p["accent"])};}}</style>
<script>try{{var t=localStorage.getItem("wup-theme");if(t==="dark"){{document.documentElement.setAttribute("data-theme","dark")}}}}catch(e){{}}</script>
</head>
<body>
<div id="wup-app"><div class="wup-boot-loader"><div class="wup-spinner"></div></div></div>
<noscript><p style="font-family:sans-serif;text-align:center;margin-top:40px">Please turn on JavaScript to use this portal.</p></noscript>
<script type="application/json" id="wup-boot">{p["boot_json"]}</script>
<script src="/assets/web_user_portal/portal/app.js?v={e(p["version"])}"></script>
</body>
</html>"""


def _log_failure():
	reference = ""
	try:
		log = frappe.log_error(title="Web User Portal: page could not open")
		reference = log.name if log else ""
		frappe.db.commit()
	except Exception:
		pass
	return reference


def _error_page(reference):
	name, email, phone = "Portal", "", ""
	try:
		values = frappe.db.sql(
			"select `field`, `value` from `tabSingles` where `doctype`='Web Portal Settings' and `field` in ('portal_name','support_email','support_phone')"
		)
		values = dict(values)
		name = values.get("portal_name") or name
		email = values.get("support_email") or ""
		phone = values.get("support_phone") or ""
	except Exception:
		pass
	e = html.escape
	contact = " · ".join(x for x in (email, phone) if x)
	return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>{e(name)}</title>
<style>
body{{margin:0;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:#f6f8fb;color:#0f172a;display:flex;min-height:100vh;align-items:center;justify-content:center}}
.c{{background:#fff;border:1px solid #e2e8f0;border-radius:16px;padding:34px 30px;max-width:440px;margin:20px;text-align:center;box-shadow:0 10px 30px rgba(15,23,42,.06)}}
h1{{font-size:20px;margin:0 0 8px}}p{{color:#64748b;line-height:1.5;margin:6px 0}}
.r{{display:inline-block;margin-top:12px;background:#f1f5f9;border-radius:8px;padding:6px 10px;font-family:ui-monospace,monospace;font-size:13px;color:#334155}}
a.b{{display:inline-block;margin-top:18px;background:#2563eb;color:#fff;text-decoration:none;padding:10px 18px;border-radius:10px;font-weight:600}}
</style></head>
<body><div class="c"><h1>{e(name)} is temporarily unavailable</h1>
<p>Something went wrong while opening the portal. Please try again in a few minutes.</p>
{f'<p>Need help? {e(contact)}</p>' if contact else ''}
{f'<div class="r">Reference: {e(reference)}</div>' if reference else ''}
<br><a class="b" href="/portal">Try again</a></div></body></html>"""
