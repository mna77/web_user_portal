// Web Portal Document: choose which fields and statuses customers / suppliers see
const WUP_DOC = "web_user_portal.portal.desk.";

frappe.ui.form.on("Web Portal Document", {
	setup(frm) {
		frm.set_query("print_format", () => ({ filters: { doc_type: frm.doc.document_type, disabled: 0 } }));
		frm.set_query("letter_head", () => ({ filters: { disabled: 0 } }));
	},
	refresh(frm) {
		wup_field_tools(frm);
		wup_status_tools(frm);
		if (!frm.is_new()) frm.add_custom_button(__("Open Portal"), () => window.open("/portal", "_blank"));
	},
	document_type(frm) {
		if (!frm.doc.document_type) return;
		frappe.call({ method: WUP_DOC + "suggest", args: { document_type: frm.doc.document_type }, type: "GET" }).then((r) => {
			const s = r.message || {};
			Object.keys(s).forEach((k) => {
				if (frm.fields_dict[k] && !frm.doc[k] && s[k] !== undefined && s[k] !== null && s[k] !== "") frm.set_value(k, s[k]);
			});
			if (!(frm.doc.fields || []).length) wup_load_fields(frm, false);
			if (!(frm.doc.statuses || []).length) wup_load_statuses(frm);
		});
	},
	customer_access(frm) {
		wup_field_tools(frm);
	},
	supplier_access(frm) {
		wup_field_tools(frm);
	},
});

function wup_load_fields(frm, keep) {
	if (!frm.doc.document_type) {
		frappe.msgprint(__("Choose the document type first."));
		return;
	}
	frappe
		.call({ method: WUP_DOC + "load_fields", args: { document_type: frm.doc.document_type, customer: frm.doc.customer_access ? 1 : 0, supplier: frm.doc.supplier_access ? 1 : 0 }, type: "GET" })
		.then((r) => {
			const old = {};
			if (keep) (frm.doc.fields || []).forEach((f) => (old[(f.table_field || "") + ":" + f.fieldname] = f));
			frm.clear_table("fields");
			(r.message || []).forEach((row) => {
				const prev = old[(row.table_field || "") + ":" + row.fieldname];
				if (prev) {
					row.show_customer = prev.show_customer;
					row.show_supplier = prev.show_supplier;
					row.in_list = prev.in_list;
					row.label = prev.label || row.label;
				}
				frm.add_child("fields", row);
			});
			frm.refresh_field("fields");
			frm.dirty();
			frappe.show_alert({ message: __("{0} fields loaded", [(r.message || []).length]), indicator: "green" });
		});
}

function wup_load_statuses(frm) {
	if (!frm.doc.document_type) return;
	frappe.call({ method: WUP_DOC + "load_statuses", args: { document_type: frm.doc.document_type }, type: "GET" }).then((r) => {
		const existing = {};
		(frm.doc.statuses || []).forEach((s) => (existing[s.internal_status] = 1));
		let added = 0;
		(r.message || []).forEach((row) => {
			if (!existing[row.internal_status]) {
				frm.add_child("statuses", row);
				added++;
			}
		});
		frm.refresh_field("statuses");
		if (added) frm.dirty();
		frappe.show_alert({ message: __("{0} statuses added", [added]), indicator: "green" });
	});
}

function wup_field_tools(frm) {
	const f = frm.get_field("fields_tools");
	if (!f) return;
	const $w = $(f.wrapper).html(`<div class="wup-tools">
		<button class="btn btn-xs btn-default" data-a="load">${__("Load / refresh fields")}</button>
		${frm.doc.customer_access ? `<button class="btn btn-xs btn-default" data-a="c1">${__("Show all to customers")}</button><button class="btn btn-xs btn-default" data-a="c0">${__("Hide all from customers")}</button>` : ""}
		${frm.doc.supplier_access ? `<button class="btn btn-xs btn-default" data-a="s1">${__("Show all to suppliers")}</button><button class="btn btn-xs btn-default" data-a="s0">${__("Hide all from suppliers")}</button>` : ""}
		<input type="search" class="form-control input-xs" placeholder="${__("Find a field…")}" data-a="find">
		<span class="text-muted small">${__("Only ticked fields are ever sent to the portal.")}</span></div>`);
	$w.find('[data-a="load"]').on("click", () => wup_load_fields(frm, true));
	const bulk = (field, value) => {
		const q = ($w.find('[data-a="find"]').val() || "").toLowerCase();
		(frm.doc.fields || []).forEach((r) => {
			if (!q || (r.label || "").toLowerCase().includes(q) || (r.fieldname || "").includes(q)) r[field] = value;
		});
		frm.refresh_field("fields");
		frm.dirty();
	};
	$w.find('[data-a="c1"]').on("click", () => bulk("show_customer", 1));
	$w.find('[data-a="c0"]').on("click", () => bulk("show_customer", 0));
	$w.find('[data-a="s1"]').on("click", () => bulk("show_supplier", 1));
	$w.find('[data-a="s0"]').on("click", () => bulk("show_supplier", 0));
	$w.find('[data-a="find"]').on(
		"input",
		frappe.utils.debounce(function () {
			const q = (this.value || "").toLowerCase();
			const grid = frm.fields_dict.fields && frm.fields_dict.fields.grid;
			if (!grid) return;
			grid.grid_rows.forEach((gr) => {
				const d = gr.doc || {};
				const hit = !q || (d.label || "").toLowerCase().includes(q) || (d.fieldname || "").includes(q) || (d.table_field || "").includes(q);
				$(gr.wrapper).toggle(hit);
			});
		}, 200)
	);
}

function wup_status_tools(frm) {
	const f = frm.get_field("status_tools");
	if (!f) return;
	const $w = $(f.wrapper).html(`<div class="wup-tools">
		<button class="btn btn-xs btn-default" data-a="st">${__("Add missing statuses")}</button>
		<span class="text-muted small">${__("Give each internal status a friendly name. Statuses with no row use a simple label (In Review / Confirmed / Cancelled).")}</span></div>`);
	$w.find('[data-a="st"]').on("click", () => wup_load_statuses(frm));
}
