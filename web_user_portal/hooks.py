app_name = "web_user_portal"
app_title = "Web User Portal"
app_publisher = "Fibersoft"
app_description = "Secure, branded self-service portal for customers and suppliers"
app_email = "info@fibersoft.online"
app_license = "mit"

required_apps = ["frappe", "erpnext"]

# ------------------------------------------------------------------
# Desk (staff) assets: portal panel on documents, settings tools
# ------------------------------------------------------------------
app_include_js = ["/assets/web_user_portal/js/web_user_portal_desk.js"]
app_include_css = ["/assets/web_user_portal/css/web_user_portal_desk.css"]

# ------------------------------------------------------------------
# Install / migrate
# ------------------------------------------------------------------
before_install = "web_user_portal.install.before_install"
after_install = "web_user_portal.install.after_install"
after_migrate = "web_user_portal.install.after_migrate"

extend_bootinfo = "web_user_portal.portal.desk.extend_bootinfo"

# ------------------------------------------------------------------
# Portal: /portal and every page below it is one branded page
# ------------------------------------------------------------------
website_route_rules = [
	{"from_route": "/portal/<path:app_path>", "to_route": "portal"},
]

# /portal is served by its own handler, so themes, web pages or other apps can't break it
page_renderer = ["web_user_portal.portal.page.PortalPage"]

# customers and suppliers land on the portal after login
get_website_user_home_page = "web_user_portal.install.website_user_home_page"

# the old built-in customer pages are replaced by the portal
website_redirects = [
	# the old built-in website portal pages: send everyone to the new portal
	{"source": r"/(me|orders|invoices|quotations|purchase-orders|purchase-invoices|supplier-quotations|rfq|request-for-quotation|bills|addresses|address|projects|issues|timesheets|shipments|update-profile|newsletters)(/.*)?", "target": "/portal"},
]

on_session_creation = ["web_user_portal.portal.audit.on_session_creation"]

# ------------------------------------------------------------------
# Notifications to customers / suppliers when documents are submitted or cancelled
# (only for document types enabled in the portal; never blocks the submit)
# ------------------------------------------------------------------
doc_events = {
	"*": {
		"on_submit": "web_user_portal.portal.notify.on_submit",
		"on_cancel": "web_user_portal.portal.notify.on_cancel",
	}
}
