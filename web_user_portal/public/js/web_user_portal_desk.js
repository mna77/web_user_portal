// Web User Portal: staff-side panel on documents shared with the portal
(function () {
	const M = "web_user_portal.portal.desk.";

	function portalDoctypes() {
		return (frappe.boot.web_user_portal && frappe.boot.web_user_portal.doctypes) || [];
	}
	function esc(v) {
		return frappe.utils.escape_html(v === null || v === undefined ? "" : String(v));
	}

	function renderPanel(frm) {
		const $side = frm.page && frm.page.sidebar;
		if (!$side || !$side.length) return;
		$side.find(".wup-desk-panel").remove();
		if (frm.is_new()) return;
		const $panel = $('<div class="wup-desk-panel sidebar-section"><div class="wup-desk-head">Portal</div><div class="wup-desk-body text-muted small">…</div></div>');
		const $anchor = $side.find(".form-sidebar-stats, .sidebar-menu").first();
		if ($anchor.length) $panel.insertBefore($anchor);
		else $side.append($panel);

		frappe
			.call({ method: M + "doc_portal_info", args: { doctype: frm.doctype, name: frm.doc.name }, type: "GET" })
			.then((r) => {
				const d = r.message || {};
				const $b = $panel.find(".wup-desk-body");
				if (!d.enabled) {
					$panel.remove();
					return;
				}
				let html = "";
				if (d.po_response) {
					const p = d.po_response;
					const tone = p.action === "Accepted" ? "green" : p.action === "Rejected" ? "red" : "orange";
					html += `<div class="wup-desk-po ${tone}"><b>Supplier: ${esc(p.action)}</b><div>${esc(p.by)} · ${esc(p.when)}</div>${p.expected ? `<div>Expected delivery: ${esc(frappe.datetime.str_to_user(p.expected))}</div>` : ""}${p.reason ? `<div>${esc(p.reason)}</div>` : ""}${p.remarks ? `<div class="text-muted">${esc(p.remarks)}</div>` : ""}</div>`;
				}
				if (!d.parties.length) {
					html += `<div class="text-muted">No customer or supplier on this document.</div>`;
				}
				d.parties.forEach((p) => {
					const users = p.users.length
						? p.users.map((u) => `<div class="wup-desk-user">${esc(u.full_name || u.user)}</div>`).join("")
						: `<div class="text-muted">No portal users</div>`;
					html += `<div class="wup-desk-party"><div><b>${esc(p.party)}</b> <span class="text-muted">(${esc(p.mode)})</span></div><div>${p.hidden ? '<span class="indicator-pill gray">Hidden in portal</span>' : `<span class="indicator-pill blue">Shown as: ${esc(p.status)}</span>`}</div>${users}</div>`;
				});
				if (d.can_message) {
					const msgs = d.messages.length
						? d.messages
							.slice(-6)
							.map(
								(m) =>
									`<div class="wup-desk-msg ${m.staff ? "staff" : ""}"><div class="who">${esc(m.from)}${m.to ? " → " + esc(m.to) : ""} · ${esc(m.when)}${m.staff ? (m.seen ? " · read" : " · sent") : ""}</div><div>${esc(m.text)}</div></div>`
							)
							.join("")
						: `<div class="text-muted">No portal messages yet.</div>`;
					html += `<div class="wup-desk-msgs">${msgs}</div>`;
					if (d.parties.length) html += `<button class="btn btn-xs btn-default wup-desk-reply">Message the ${d.parties[0].mode === "Supplier" ? "supplier" : "customer"}</button>`;
				}
				$b.removeClass("text-muted small").html(html);
				$b.find(".wup-desk-reply").on("click", () => openReply(frm, d));
			})
			.catch(() => $panel.remove());
	}

	function openReply(frm, d) {
		const users = [];
		d.parties.forEach((p) => p.users.forEach((u) => users.push(u.user)));
		const dialog = new frappe.ui.Dialog({
			title: __("Message in portal"),
			fields: [
				{
					fieldname: "party",
					label: __("Account"),
					fieldtype: "Select",
					options: d.parties.map((p) => p.party).join("\n"),
					default: d.parties[0].party,
					hidden: d.parties.length < 2,
				},
				{
					fieldname: "to_user",
					label: __("Only to this person (optional)"),
					fieldtype: "Select",
					options: [""].concat(users).join("\n"),
					description: __("Leave empty so everyone with access to this account can see it."),
				},
				{ fieldname: "message", label: __("Message"), fieldtype: "Small Text", reqd: 1 },
			],
			primary_action_label: __("Send"),
			primary_action(values) {
				frappe
					.call({ method: M + "staff_post", args: { doctype: frm.doctype, name: frm.doc.name, message: values.message, to_user: values.to_user || null, party: values.party }, freeze: true })
					.then(() => {
						dialog.hide();
						frappe.show_alert({ message: __("Message sent"), indicator: "green" });
						renderPanel(frm);
					});
			},
		});
		dialog.show();
	}

	$(document).on("form-refresh", function (e, frm) {
		if (!frm || !frm.doctype) return;
		if (portalDoctypes().indexOf(frm.doctype) === -1) {
			if (frm.page && frm.page.sidebar) frm.page.sidebar.find(".wup-desk-panel").remove();
			return;
		}
		renderPanel(frm);
	});
})();
