// Web Portal User: link a website user to a customer and/or supplier
frappe.ui.form.on("Web Portal User", {
	setup(frm) {
		frm.set_query("user", () => ({ filters: { user_type: "Website User", enabled: 1 } }));
		frm.set_query("contact", () => {
			const links = [];
			if (frm.doc.customer) links.push(frm.doc.customer);
			if (frm.doc.supplier) links.push(frm.doc.supplier);
			return links.length ? { query: "frappe.contacts.doctype.contact.contact.contact_query", filters: { link_doctype: frm.doc.customer ? "Customer" : "Supplier", link_name: links[0] } } : {};
		});
	},
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Send password link"), () => {
			frappe.confirm(__("Email {0} a link to set a new password?", [frm.doc.user]), () => {
				frappe
					.call({ method: "web_user_portal.portal.desk.send_access_email", args: { portal_user: frm.doc.name }, freeze: true })
					.then(() => frappe.show_alert({ message: __("Email queued"), indicator: "green" }));
			});
		});
		frm.add_custom_button(__("Open Portal"), () => window.open("/portal", "_blank"));
		frm.add_custom_button(__("User"), () => frappe.set_route("Form", "User", frm.doc.user), __("View"));
		if (frm.doc.customer) frm.add_custom_button(__("Customer"), () => frappe.set_route("Form", "Customer", frm.doc.customer), __("View"));
		if (frm.doc.supplier) frm.add_custom_button(__("Supplier"), () => frappe.set_route("Form", "Supplier", frm.doc.supplier), __("View"));
	},
	user(frm) {
		if (!frm.doc.user) return;
		frappe.db.get_value("User", frm.doc.user, "full_name").then((r) => frm.set_value("full_name", (r.message && r.message.full_name) || ""));
		frappe.db.get_list("Contact", { filters: { user: frm.doc.user }, fields: ["name"], limit: 1 }).then((rows) => {
			if (rows.length && !frm.doc.contact) frm.set_value("contact", rows[0].name);
		});
	},
});
