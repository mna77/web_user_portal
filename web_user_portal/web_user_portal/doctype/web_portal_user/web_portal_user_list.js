frappe.listview_settings["Web Portal User"] = {
	add_fields: ["enabled", "customer", "supplier"],
	get_indicator(doc) {
		return doc.enabled ? [__("Active"), "green", "enabled,=,1"] : [__("Disabled"), "gray", "enabled,=,0"];
	},
	onload(listview) {
		listview.page.add_inner_button(__("Create from Contacts"), () => {
			frappe.confirm(__("Create portal access for website users whose Contact is linked to exactly one Customer and/or Supplier?"), () => {
				frappe.call({ method: "web_user_portal.portal.desk.sync_from_contacts", freeze: true }).then((r) => {
					const s = r.message || { created: [], skipped: [] };
					frappe.msgprint(__("Created {0}. Skipped {1}.", [s.created.length, s.skipped.length]));
					listview.refresh();
				});
			});
		});
		listview.page.add_inner_button(__("Portal Settings"), () => frappe.set_route("Form", "Web Portal Settings"));
	},
};
