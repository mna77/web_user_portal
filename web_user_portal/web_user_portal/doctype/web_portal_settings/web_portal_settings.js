// Web Portal Settings: document access matrix, account health, open portal
const WUP_DESK = "web_user_portal.portal.desk.";

frappe.ui.form.on("Web Portal Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Open Portal"), () => window.open("/portal", "_blank"));
		frm.add_custom_button(__("Portal Users"), () => frappe.set_route("List", "Web Portal User"));
		frm.add_custom_button(__("Account Health"), () => wup_account_health());
		frm.add_custom_button(__("Check Portal"), () => wup_check_portal());
		wup_render_matrix(frm);
	},
	open_portal() {
		window.open("/portal", "_blank");
	},
	account_health() {
		wup_account_health();
	},
});

function wup_esc(v) {
	return frappe.utils.escape_html(v === null || v === undefined ? "" : String(v));
}

function wup_render_matrix(frm) {
	const field = frm.get_field("documents_html");
	if (!field) return;
	const $w = $(field.wrapper).html('<div class="text-muted">' + __("Loading…") + "</div>");
	frappe.call({ method: WUP_DESK + "document_matrix", type: "GET" }).then((r) => {
		const d = r.message || { rows: [], missing_defaults: [] };
		const box = (row, f) => `<input type="checkbox" data-dt="${wup_esc(row.document_type)}" data-f="${f}" ${row[f] ? "checked" : ""}>`;
		let html = `<div class="wup-tools">
			<button class="btn btn-xs btn-default" data-act="new">${__("Add document type")}</button>
			${d.missing_defaults.length ? `<button class="btn btn-xs btn-primary" data-act="defaults">${__("Add recommended")} (${d.missing_defaults.length})</button>` : ""}
			<span class="text-muted small">${__("Tick to switch on or off. Open a row to choose which fields and statuses are shown.")}</span></div>`;
		if (!d.rows.length) {
			html += `<div class="text-muted">${__("No documents are shared with the portal yet.")}</div>`;
		} else {
			html += `<table class="wup-matrix"><thead><tr><th>${__("Document")}</th><th>${__("Area")}</th><th class="c">${__("On")}</th><th class="c">${__("Customers")}</th><th class="c">${__("Suppliers")}</th><th class="c">${__("Print")}</th><th class="c">${__("Messages")}</th><th class="c">${__("Fields shown")}</th><th></th></tr></thead><tbody>`;
			d.rows.forEach((row) => {
				html += `<tr><td><b>${wup_esc(row.document_type)}</b><div class="text-muted small">${wup_esc([row.menu_label_customer, row.menu_label_supplier].filter(Boolean).join(" / "))}</div></td>
					<td>${wup_esc(row.area || "")}</td>
					<td class="c">${box(row, "enabled")}</td><td class="c">${box(row, "customer_access")}</td><td class="c">${box(row, "supplier_access")}</td>
					<td class="c">${box(row, "allow_print")}</td><td class="c">${box(row, "allow_messages")}</td>
					<td class="c">${row.customer_access ? row.fields_customer : "–"} / ${row.supplier_access ? row.fields_supplier : "–"}</td>
					<td><a href="/app/web-portal-document/${encodeURIComponent(row.name)}">${__("Open")}</a></td></tr>`;
			});
			html += "</tbody></table>";
		}
		$w.html(html);
		$w.find("input[type=checkbox]").on("change", function () {
			const $c = $(this);
			frappe
				.call({ method: WUP_DESK + "set_access", args: { document_type: $c.data("dt"), field: $c.data("f"), value: $c.is(":checked") ? 1 : 0 } })
				.then(() => frappe.show_alert({ message: __("Saved"), indicator: "green" }))
				.catch(() => $c.prop("checked", !$c.is(":checked")));
		});
		$w.find('[data-act="new"]').on("click", () => frappe.new_doc("Web Portal Document"));
		$w.find('[data-act="defaults"]').on("click", () => {
			frappe.call({ method: WUP_DESK + "add_default_documents", freeze: true }).then((r2) => {
				frappe.show_alert({ message: __("Added: {0}", [(r2.message || []).join(", ") || __("nothing")]), indicator: "green" });
				wup_render_matrix(frm);
			});
		});
	});
}

function wup_account_health() {
	frappe.call({ method: WUP_DESK + "account_health", type: "GET", freeze: true }).then((r) => {
		const d = r.message || { issues: [] };
		const items = d.issues.length
			? "<ul class='wup-health'>" + d.issues.map((i) => `<li class="${wup_esc(i.level)}"><b>${wup_esc(i.user)}</b>: ${wup_esc(i.issue)}</li>`).join("") + "</ul>"
			: `<p>${__("Everything looks good.")}</p>`;
		const dialog = new frappe.ui.Dialog({
			title: __("Portal account health"),
			size: "large",
			fields: [{ fieldtype: "HTML", fieldname: "body" }],
			primary_action_label: __("Create portal users from Contacts"),
			primary_action() {
				frappe.call({ method: WUP_DESK + "sync_from_contacts", freeze: true }).then((r2) => {
					const s = r2.message || { created: [], skipped: [] };
					frappe.msgprint(__("Created {0} portal user(s). Skipped {1} (no link or more than one account).", [s.created.length, s.skipped.length]));
					dialog.hide();
				});
			},
		});
		dialog.fields_dict.body.$wrapper.html(`<p class="text-muted">${__("Portal users: {0} · Website users: {1}", [d.users, d.website_users])}</p>${items}`);
		dialog.show();
	});
}

function wup_check_portal() {
	const dialog = new frappe.ui.Dialog({
		title: __("Check Portal"),
		size: "large",
		fields: [
			{ fieldname: "user", label: __("Check as this portal user (optional)"), fieldtype: "Link", options: "User", get_query: () => ({ filters: { user_type: "Website User" } }) },
			{ fieldname: "result", fieldtype: "HTML" },
		],
		primary_action_label: __("Run check"),
		primary_action(values) {
			const $r = dialog.fields_dict.result.$wrapper.html(`<div class="text-muted">${__("Checking…")}</div>`);
			frappe.call({ method: WUP_DESK + "run_checks", args: { user: values.user || null } }).then((r) => {
				const rows = r.message || [];
				const bad = rows.filter((x) => !x.ok).length;
				$r.html(
					`<p><b>${bad ? __("{0} problem(s) found", [bad]) : __("Everything is working")}</b></p><table class="wup-matrix"><tbody>` +
						rows
							.map(
								(x) =>
									`<tr><td style="width:28px">${x.ok ? '<span class="indicator-pill green">OK</span>' : '<span class="indicator-pill red">Fix</span>'}</td><td><b>${wup_esc(x.check)}</b>${x.detail ? `<div class="text-muted small" style="white-space:pre-wrap">${wup_esc(x.detail)}</div>` : ""}${!x.ok && x.fix ? `<div class="small" style="color:var(--red-600,#dc2626)">${wup_esc(x.fix)}</div>` : ""}</td></tr>`
							)
							.join("") +
						"</tbody></table>"
				);
			});
		},
	});
	dialog.show();
}
