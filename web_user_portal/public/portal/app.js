/* Web User Portal: customer & supplier single-page app (no external libraries) */
(function () {
	"use strict";

	var BOOT = {};
	try {
		BOOT = JSON.parse(document.getElementById("wup-boot").textContent || "{}");
	} catch (e) {
		BOOT = {};
	}
	var B = BOOT.branding || {};
	var API = "/api/method/web_user_portal.portal.api.";
	var BASE = "/portal";
	var root = document.getElementById("wup-app");
	var S = { mode: null, modeInfo: null, counters: { notifications: 0, messages: 0 }, renderToken: 0, pollTimer: null };

	// ================================================================== utils
	function esc(v) {
		return String(v === null || v === undefined ? "" : v).replace(/[&<>"']/g, function (c) {
			return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
		});
	}
	function $(sel, el) { return (el || document).querySelector(sel); }
	function $$(sel, el) { return Array.prototype.slice.call((el || document).querySelectorAll(sel)); }
	function qs(obj) {
		var p = new URLSearchParams();
		Object.keys(obj || {}).forEach(function (k) {
			var v = obj[k];
			if (v !== undefined && v !== null && v !== "") p.append(k, typeof v === "object" ? JSON.stringify(v) : v);
		});
		return p.toString();
	}
	function debounce(fn, ms) {
		var t;
		return function () {
			var a = arguments, self = this;
			clearTimeout(t);
			t = setTimeout(function () { fn.apply(self, a); }, ms);
		};
	}
	function initials(s) {
		s = String(s || "").trim();
		if (!s) return "?";
		var parts = s.split(/\s+/);
		return ((parts[0] || "")[0] + ((parts[1] || "")[0] || "")).toUpperCase();
	}
	function todayISO(offsetDays) {
		var d = new Date();
		if (offsetDays) d.setDate(d.getDate() + offsetDays);
		return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
	}
	function compact(n) {
		try {
			return new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 }).format(n || 0);
		} catch (e) {
			return String(Math.round(n || 0));
		}
	}
	function money(value, currency) {
		try {
			if (currency) return new Intl.NumberFormat(undefined, { style: "currency", currency: currency, maximumFractionDigits: 2 }).format(value || 0);
		} catch (e) { /* unknown currency code */ }
		return (currency ? currency + " " : "") + (Math.round((value || 0) * 100) / 100).toLocaleString();
	}
	function userKey(k) { return "wup-" + k + ":" + ((BOOT.user && BOOT.user.name) || "guest"); }
	var store = {
		get: function (k, d) {
			try {
				var v = localStorage.getItem(userKey(k));
				return v === null ? d : JSON.parse(v);
			} catch (e) { return d; }
		},
		set: function (k, v) {
			try { localStorage.setItem(userKey(k), JSON.stringify(v)); } catch (e) { /* private mode */ }
		},
	};

	// ================================================================== icons (simple line icons)
	var P = {
		home: '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
		grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
		cart: '<circle cx="9" cy="20" r="1.4"/><circle cx="18" cy="20" r="1.4"/><path d="M2.5 3.5h2.6l2.4 11.2a1.5 1.5 0 0 0 1.5 1.2h8.6a1.5 1.5 0 0 0 1.5-1.1L21 7.5H6"/>',
		file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
		truck: '<path d="M2.5 6.5h11v9h-11zM13.5 9.5h4l3 3v3h-7z"/><circle cx="6.5" cy="17.5" r="1.8"/><circle cx="17" cy="17.5" r="1.8"/>',
		receipt: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6M9 16h3"/>',
		wallet: '<path d="M3.5 7.5A2.5 2.5 0 0 1 6 5h12v3"/><rect x="3.5" y="7.5" width="17" height="12" rx="2"/><path d="M16 13.5h2"/>',
		box: '<path d="M3.5 7.5 12 3l8.5 4.5v9L12 21l-8.5-4.5z"/><path d="m3.5 7.5 8.5 4.5 8.5-4.5M12 12v9"/>',
		clipboard: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4.5V3h6v1.5M9 10h6M9 14h6"/>',
		book: '<path d="M4 5a2 2 0 0 1 2-2h13v15H6a2 2 0 0 0-2 2z"/><path d="M4 20a2 2 0 0 0 2 1h13v-3M8 7h7"/>',
		chat: '<path d="M4 5h16v11H9l-5 4z"/><path d="M8 9.5h8M8 12.5h5"/>',
		bell: '<path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
		user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
		search: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
		logout: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h10"/>',
		menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
		x: '<path d="m6 6 12 12M18 6 6 18"/>',
		left: '<path d="m15 18-6-6 6-6"/>',
		right: '<path d="m9 18 6-6-6-6"/>',
		download: '<path d="M12 4v11m0 0 4.5-4.5M12 15l-4.5-4.5M4.5 19.5h15"/>',
		printer: '<path d="M7 8V3.5h10V8"/><rect x="3.5" y="8" width="17" height="8" rx="2"/><path d="M7 13.5h10V21H7z"/>',
		clip: '<path d="m20 11-7.6 7.6a5 5 0 0 1-7.1-7.1l8-8a3.3 3.3 0 0 1 4.7 4.7l-8 8a1.7 1.7 0 0 1-2.4-2.4l7.3-7.3"/>',
		send: '<path d="M21 3 10.5 13.5M21 3l-6.5 18-4-7.5L3 9.5z"/>',
		check: '<path d="m4.5 12.5 5 5 10-11"/>',
		clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
		alert: '<path d="M12 3.5 2.5 20h19z"/><path d="M12 10v4.5M12 17.5v.5"/>',
		shield: '<path d="M12 3 4.5 6v5.5c0 4.5 3.2 8.2 7.5 9.5 4.3-1.3 7.5-5 7.5-9.5V6z"/>',
		star: '<path d="m12 3.5 2.6 5.4 5.9.8-4.3 4.1 1 5.9L12 16.9l-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z"/>',
		plus: '<path d="M12 5v14M5 12h14"/>',
		trash: '<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13"/>',
		sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.2 5.2l1.4 1.4M17.4 17.4l1.4 1.4M5.2 18.8l1.4-1.4M17.4 6.6l1.4-1.4"/>',
		moon: '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/>',
		eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
		mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3.5 6.5 8.5 6.5 8.5-6.5"/>',
		phone: '<path d="M5 3.5h4l1.5 4.5-2.5 1.5a11 11 0 0 0 5.5 5.5l1.5-2.5 4.5 1.5v4a2 2 0 0 1-2 2A16.5 16.5 0 0 1 3 5.5a2 2 0 0 1 2-2z"/>',
		lock: '<rect x="4.5" y="10.5" width="15" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
		external: '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
		pin: '<path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
		team: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c1-3.5 3.5-5.5 6.5-5.5s5.5 2 6.5 5.5M16 4.8a3.5 3.5 0 0 1 0 6.4M17.5 14.7c2 .7 3.3 2.5 4 5.3"/>',
	};
	function icon(name, cls) {
		return '<span class="wup-icon ' + (cls || "") + '" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' + (P[name] || P.file) + "</svg></span>";
	}

	// ================================================================== API
	function PortalError(message, status) {
		this.message = message;
		this.status = status;
	}
	function serverMessage(data) {
		var out = [];
		try {
			if (data && data._server_messages) {
				JSON.parse(data._server_messages).forEach(function (m) {
					try {
						var o = JSON.parse(m);
						out.push(o.message || o);
					} catch (e) {
						out.push(m);
					}
				});
			}
		} catch (e) { /* ignore */ }
		var text = out.join(" ").replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
		if (!text && data && typeof data.exception === "string") {
			text = data.exception.split(":").slice(1).join(":").trim();
		}
		return text;
	}
	function api(method, args, opts) {
		opts = opts || {};
		var url = method.indexOf("/") === 0 ? method : API + method;
		var init = { method: opts.post ? "POST" : "GET", credentials: "same-origin", headers: { Accept: "application/json", "X-Requested-With": "XMLHttpRequest" } };
		if (opts.post) {
			if (BOOT.csrf_token) init.headers["X-Frappe-CSRF-Token"] = BOOT.csrf_token;
			if (opts.form) {
				init.body = opts.form;
			} else {
				init.headers["Content-Type"] = "application/json";
				init.body = JSON.stringify(args || {});
			}
		} else {
			var q = qs(args);
			if (q) url += "?" + q;
		}
		return fetch(url, init)
			.catch(function () {
				throw new PortalError("Network problem. Please check your connection and try again.", 0);
			})
			.then(function (res) {
				return res.json().catch(function () { return {}; }).then(function (data) {
					if (!res.ok || data.exc_type) {
						var msg = serverMessage(data);
						var expired = res.status === 401 || data.exc_type === "SessionExpired" || data.exc_type === "AuthenticationError" || data.exc_type === "CSRFTokenError";
						if (expired && !opts.guest) {
							toast("Your session has ended. Please sign in again.", "error");
							setTimeout(function () { location.href = BASE; }, 1400);
						}
						throw new PortalError(msg || (res.status === 403 ? "This page is not available." : "Something went wrong. Please try again."), res.status);
					}
					return data.message;
				});
			});
	}
	function asParty(extra) {
		var o = { as_party: S.mode };
		Object.keys(extra || {}).forEach(function (k) { o[k] = extra[k]; });
		return o;
	}
	function fileUrl(method, args) {
		return API + method + "?" + qs(args);
	}

	// ================================================================== toast / modal / tooltip
	function toast(msg, type) {
		var box = $(".wup-toasts");
		if (!box) {
			box = document.createElement("div");
			box.className = "wup-toasts";
			document.body.appendChild(box);
		}
		var t = document.createElement("div");
		t.className = "wup-toast " + (type || "");
		t.setAttribute("role", "status");
		t.innerHTML = icon(type === "error" ? "alert" : "check") + "<div>" + esc(msg) + "</div>";
		box.appendChild(t);
		setTimeout(function () { t.remove(); }, type === "error" ? 6000 : 3500);
	}
	function showError(e) {
		toast((e && e.message) || "Something went wrong.", "error");
	}
	function modal(opts) {
		var back = document.createElement("div");
		back.className = "wup-modal-back";
		back.innerHTML =
			'<div class="wup-modal" role="dialog" aria-modal="true"><div class="wup-modal-head"><h3>' + esc(opts.title) +
			'</h3><button class="wup-btn ghost icon-only" data-close aria-label="Close">' + icon("x") + '</button></div><div class="wup-modal-body">' +
			(opts.body || "") + '</div><div class="wup-modal-foot"></div></div>';
		var foot = $(".wup-modal-foot", back);
		function close() { back.remove(); document.removeEventListener("keydown", onKey); }
		function onKey(e) { if (e.key === "Escape") close(); }
		(opts.actions || [{ label: "Close" }]).forEach(function (a) {
			var b = document.createElement("button");
			b.className = "wup-btn " + (a.primary ? "primary" : "") + (a.danger ? " danger solid" : "");
			b.textContent = a.label;
			b.addEventListener("click", function () {
				if (!a.onClick) return close();
				var r = a.onClick(back, close, b);
				if (r === true) close();
			});
			foot.appendChild(b);
		});
		back.addEventListener("click", function (e) { if (e.target === back || e.target.closest("[data-close]")) close(); });
		document.addEventListener("keydown", onKey);
		document.body.appendChild(back);
		var first = $("input,select,textarea", back);
		if (first) setTimeout(function () { first.focus(); }, 30);
		if (opts.onOpen) opts.onOpen(back, close);
		return { el: back, close: close };
	}
	function busy(btn, on) {
		if (!btn) return;
		if (on) {
			btn.dataset.label = btn.innerHTML;
			btn.disabled = true;
			btn.innerHTML = '<span class="wup-spinner sm"></span>';
		} else {
			btn.disabled = false;
			if (btn.dataset.label) btn.innerHTML = btn.dataset.label;
		}
	}
	var tip;
	document.addEventListener("mousemove", function (e) {
		var t = e.target.closest && e.target.closest("[data-tip]");
		if (!t) { if (tip) tip.style.display = "none"; return; }
		if (!tip) { tip = document.createElement("div"); tip.className = "wup-tip"; document.body.appendChild(tip); }
		tip.textContent = t.getAttribute("data-tip");
		tip.style.display = "block";
		tip.style.left = e.clientX + 12 + "px";
		tip.style.top = e.clientY - 30 + "px";
	});

	// ================================================================== small components
	function badge(status) {
		if (!status || !status.label) return "";
		return '<span class="wup-badge ' + esc(status.color || "gray") + '">' + esc(status.label) + "</span>";
	}
	function skeleton(kind) {
		if (kind === "cards") return '<div class="wup-kpis">' + new Array(4).join('<div class="wup-skel wup-skel-card"></div>') + '<div class="wup-skel wup-skel-card"></div></div>' + skeleton();
		return '<div class="wup-card wup-card-pad">' + new Array(7).join('<div class="wup-skel wup-skel-line"></div>') + "</div>";
	}
	function empty(text, ico) {
		return '<div class="wup-empty">' + icon(ico || "file") + "<div>" + esc(text) + "</div></div>";
	}
	function pageHead(title, crumbs, actions) {
		var c = (crumbs || []).map(function (x) {
			return x.href ? '<a href="' + esc(x.href) + '">' + esc(x.label) + "</a>" : "<span>" + esc(x.label) + "</span>";
		}).join(icon("right", "wup-small"));
		return '<div class="wup-page-head"><div>' + (c ? '<div class="wup-crumbs">' + c + "</div>" : "") + "<h1>" + esc(title) + '</h1></div><div class="wup-row">' + (actions || "") + "</div></div>";
	}
	function link(path) { return BASE + (path ? "/" + path : ""); }
	function docLink(slug, name) { return link("doc/" + slug + "/" + encodeURIComponent(name)); }
	function navItem(key) {
		var nav = (S.modeInfo && S.modeInfo.nav) || [];
		for (var i = 0; i < nav.length; i++) if (nav[i].key === key) return nav[i];
		return null;
	}
	function hasNav(key) { return !!navItem(key); }
	function feature(name) { return BOOT.account && BOOT.account.features && BOOT.account.features[name]; }
	function cap(name) { return BOOT.account && BOOT.account.caps && BOOT.account.caps[name]; }

	// ================================================================== charts (SVG)
	var PALETTE = ["var(--wup-primary)", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#0ea5e9", "#64748b", "#ec4899"];
	function barChart(c) {
		var vals = c.values || [], labels = c.labels || [];
		var W = 600, H = 220, pl = 44, pr = 8, pt = 10, pb = 26;
		var max = Math.max.apply(null, vals.concat([0])) || 1;
		var step = (W - pl - pr) / Math.max(vals.length, 1);
		var bw = Math.max(6, Math.min(36, step * 0.62));
		var s = "";
		for (var g = 0; g <= 4; g++) {
			var y = pt + ((H - pt - pb) * g) / 4;
			s += '<line class="grid" x1="' + pl + '" x2="' + (W - pr) + '" y1="' + y + '" y2="' + y + '"/>';
			s += '<text x="' + (pl - 6) + '" y="' + (y + 3) + '" text-anchor="end">' + esc(compact(max * (1 - g / 4))) + "</text>";
		}
		var every = Math.ceil(labels.length / 12);
		vals.forEach(function (v, i) {
			var h = ((H - pt - pb) * (v || 0)) / max;
			var x = pl + step * i + (step - bw) / 2;
			var tipText = labels[i] + ": " + (c.currency ? money(v, c.currency) : (v || 0).toLocaleString());
			s += '<rect class="bar" rx="4" x="' + x + '" y="' + (H - pb - h) + '" width="' + bw + '" height="' + Math.max(h, 0) + '" data-tip="' + esc(tipText) + '"/>';
			if (i % every === 0) s += '<text x="' + (x + bw / 2) + '" y="' + (H - 8) + '" text-anchor="middle">' + esc(labels[i]) + "</text>";
		});
		return '<div class="wup-chart"><svg viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="none">' + s + "</svg></div>";
	}
	function lineChart(c) {
		var vals = c.values || [], labels = c.labels || [];
		var W = 600, H = 220, pl = 44, pr = 12, pt = 12, pb = 26;
		var max = Math.max.apply(null, vals.concat([0])) || 1;
		var n = Math.max(vals.length - 1, 1);
		function X(i) { return pl + ((W - pl - pr) * i) / n; }
		function Y(v) { return H - pb - ((H - pt - pb) * (v || 0)) / max; }
		var s = "";
		for (var g = 0; g <= 4; g++) {
			var y = pt + ((H - pt - pb) * g) / 4;
			s += '<line class="grid" x1="' + pl + '" x2="' + (W - pr) + '" y1="' + y + '" y2="' + y + '"/>';
			s += '<text x="' + (pl - 6) + '" y="' + (y + 3) + '" text-anchor="end">' + esc(compact(max * (1 - g / 4))) + "</text>";
		}
		var pts = vals.map(function (v, i) { return X(i) + "," + Y(v); });
		if (pts.length) {
			s += '<path class="area" d="M' + X(0) + "," + (H - pb) + " L" + pts.join(" L") + " L" + X(vals.length - 1) + "," + (H - pb) + ' Z"/>';
			s += '<path class="line" d="M' + pts.join(" L") + '"/>';
		}
		var every = Math.ceil(labels.length / 12);
		vals.forEach(function (v, i) {
			s += '<circle class="dot" r="3.5" cx="' + X(i) + '" cy="' + Y(v) + '" data-tip="' + esc(labels[i] + ": " + (c.currency ? money(v, c.currency) : (v || 0).toLocaleString())) + '"/>';
			if (i % every === 0) s += '<text x="' + X(i) + '" y="' + (H - 8) + '" text-anchor="middle">' + esc(labels[i]) + "</text>";
		});
		return '<div class="wup-chart"><svg viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="none">' + s + "</svg></div>";
	}
	function donutChart(c) {
		var vals = c.values || [], labels = c.labels || [];
		var total = vals.reduce(function (a, b) { return a + (b || 0); }, 0) || 1;
		var r = 60, cx = 80, cy = 80, sw = 22, circ = 2 * Math.PI * r, off = 0, s = "";
		vals.forEach(function (v, i) {
			var len = (circ * (v || 0)) / total;
			s += '<circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="none" stroke="' + PALETTE[i % PALETTE.length] + '" stroke-width="' + sw + '" stroke-dasharray="' + len + " " + (circ - len) + '" stroke-dashoffset="' + -off + '" transform="rotate(-90 80 80)" data-tip="' + esc(labels[i] + ": " + (c.currency ? money(v, c.currency) : v)) + '"/>';
			off += len;
		});
		var center = c.currency ? compact(total) : total;
		s += '<text x="80" y="78" text-anchor="middle" style="font-size:20px;font-weight:800;fill:var(--wup-text)">' + esc(center) + '</text><text x="80" y="96" text-anchor="middle">total</text>';
		var legend = labels.map(function (l, i) {
			return '<div><i style="background:' + PALETTE[i % PALETTE.length] + '"></i>' + esc(l) + "<b>" + esc(c.currency ? money(vals[i], c.currency) : vals[i]) + "</b></div>";
		}).join("");
		return '<div class="wup-donut"><svg viewBox="0 0 160 160">' + s + '</svg><div class="wup-legend">' + legend + "</div></div>";
	}
	function chartCard(c) {
		var body = c.type === "donut" ? donutChart(c) : c.type === "line" ? lineChart(c) : barChart(c);
		var allZero = !(c.values || []).some(function (v) { return v; });
		return '<div class="wup-card"><div class="wup-card-head"><h3>' + esc(c.title) + '</h3></div><div class="wup-card-body">' + (allZero ? empty("No data yet", "grid") : body) + "</div></div>";
	}

	// ================================================================== router
	function currentPath() {
		var p = location.pathname;
		if (p.indexOf(BASE) === 0) p = p.slice(BASE.length);
		return p.replace(/^\/+|\/+$/g, "");
	}
	function params() { return new URLSearchParams(location.search); }
	function go(to, replace) {
		var url = to.indexOf("/") === 0 ? to : link(to);
		history[replace ? "replaceState" : "pushState"]({}, "", url);
		render();
		window.scrollTo(0, 0);
	}
	window.addEventListener("popstate", function () { render(); });
	document.addEventListener("click", function (e) {
		var a = e.target.closest && e.target.closest("a[href]");
		if (!a || e.defaultPrevented || e.button !== 0) return;
		var href = a.getAttribute("href");
		if (a.target === "_blank" || a.hasAttribute("download") || e.ctrlKey || e.metaKey || e.shiftKey) return;
		if (href.indexOf(BASE) === 0 && href.indexOf("/api/") !== 0) {
			e.preventDefault();
			closeNav();
			go(href);
		}
	});

	var ROUTES = [
		[/^$/, viewDashboard, "dashboard"],
		[/^catalog$/, viewCatalog, "catalog"],
		[/^cart$/, viewCart, "catalog"],
		[/^list\/([^/]+)$/, viewList, null],
		[/^doc\/([^/]+)\/(.+)$/, viewDoc, null],
		[/^ledger$/, viewLedger, "ledger"],
		[/^messages(?:\/(.+))?$/, viewMessages, "messages"],
		[/^notifications$/, viewNotifications, "notifications"],
		[/^profile$/, viewProfile, "profile"],
		[/^search$/, viewSearch, null],
	];

	function render() {
		if (BOOT.guest) return viewLogin();
		if (BOOT.system_user) return viewMessage("This portal is for customers and suppliers", "You are signed in as a staff member. Open your workspace instead.", '<a class="wup-btn primary" href="/app">Open workspace</a> <button class="wup-btn" data-logout>Sign out</button>');
		if (BOOT.unlinked) return viewMessage("Your portal access is not ready yet", "Your account is not linked to a customer or supplier account yet. Please contact us and we will set it up." + supportLine(), '<button class="wup-btn" data-logout>Sign out</button>');
		ensureShell();
		var path = currentPath();
		var token = ++S.renderToken;
		var view = $("#wup-view");
		for (var i = 0; i < ROUTES.length; i++) {
			var m = path.match(ROUTES[i][0]);
			if (m) {
				var key = ROUTES[i][2];
				if (!key && /^list\/|^doc\//.test(path)) key = "list:" + m[1];
				setActiveNav(key);
				var args = [view, token].concat(m.slice(1).map(function (x) { return x === undefined ? x : decodeURIComponent(x); }));
				try {
					var r = ROUTES[i][1].apply(null, args);
					if (r && r.catch) r.catch(function (e) { if (token === S.renderToken) view.innerHTML = errorBox(e); });
				} catch (e) {
					view.innerHTML = errorBox(e);
				}
				return;
			}
		}
		setActiveNav(null);
		view.innerHTML = errorBox({ message: "This page does not exist." });
	}
	function stale(token) { return token !== S.renderToken; }
	function errorBox(e) {
		return '<div class="wup-card wup-center-card">' + icon("alert") + "<h2 style=\"margin:10px 0 6px\">" + esc(e && e.status === 403 ? "Not available" : "Something went wrong") + '</h2><p class="wup-muted">' + esc((e && e.message) || "") + '</p><a class="wup-btn" href="' + link("") + '">Back to dashboard</a></div>';
	}
	function supportLine() {
		var bits = [];
		if (B.support_email) bits.push(B.support_email);
		if (B.support_phone) bits.push(B.support_phone);
		return bits.length ? " " + bits.join(" · ") : "";
	}

	// ================================================================== guest + simple pages
	function viewMessage(title, text, actions) {
		root.innerHTML = '<div class="wup-card wup-center-card"><div class="wup-brand" style="justify-content:center">' + brandMark() + "<span>" + esc(B.portal_name) + '</span></div><h2 style="margin:14px 0 8px">' + esc(title) + '</h2><p class="wup-muted">' + esc(text) + '</p><div class="wup-row" style="justify-content:center;margin-top:18px">' + actions + "</div></div>";
	}
	function brandMark() {
		return B.logo ? '<img src="' + esc(B.logo) + '" alt="">' : '<span class="wup-brand-mark">' + esc(initials(B.portal_name)) + "</span>";
	}

	function viewLogin() {
		document.title = B.portal_name || "Sign in";
		var remembered = "";
		try { remembered = localStorage.getItem("wup-last-email") || ""; } catch (e) { /* ignore */ }
		root.innerHTML =
			'<div class="wup-login"><div class="wup-login-brand"><div style="position:relative;z-index:1">' +
			(B.logo ? '<img class="wup-login-logo" src="' + esc(B.logo) + '" alt="">' : '<span class="wup-brand-mark" style="width:46px;height:46px;font-size:18px;background:rgba(255,255,255,.2)">' + esc(initials(B.portal_name)) + "</span>") +
			"<h1>" + esc(B.portal_name) + "</h1><p>" + esc(B.welcome_message || "") + '</p><ul class="wup-login-points"><li>' + icon("truck") + "Track orders and deliveries in real time</li><li>" + icon("receipt") + "Download invoices and your account statement</li><li>" + icon("chat") + "Message our team about any document</li></ul></div>" +
			'<div style="position:relative;z-index:1;opacity:.85;font-size:13px">' + esc([B.support_email, B.support_phone].filter(Boolean).join(" · ")) + "</div></div>" +
			'<div class="wup-login-form-wrap"><div class="wup-login-card" id="wup-login-card"></div></div></div>';
		showLoginForm(remembered);
	}
	function showLoginForm(email) {
		var card = $("#wup-login-card");
		card.innerHTML =
			'<div class="wup-brand" style="padding-left:0">' + brandMark() + "<span>" + esc(B.portal_name) + "</span></div>" +
			"<h2>" + esc(B.welcome_title || "Welcome back") + '</h2><p class="wup-sub">Sign in to your account</p><div id="wup-login-msg"></div>' +
			'<form id="wup-login-form" novalidate><div class="wup-field"><label class="wup-label" for="wup-email">Email</label><input class="wup-input" id="wup-email" type="email" autocomplete="username" required value="' + esc(email || "") + '"></div>' +
			'<div class="wup-field"><label class="wup-label" for="wup-pass">Password</label><div class="wup-pass"><input class="wup-input" id="wup-pass" type="password" autocomplete="current-password" required><button type="button" class="wup-btn ghost icon-only" id="wup-show-pass" aria-label="Show password">' + icon("eye") + "</button></div></div>" +
			'<div class="wup-between" style="margin-bottom:18px"><label class="wup-row wup-small"><input type="checkbox" id="wup-remember" ' + (email ? "checked" : "") + "> Remember my email</label>" +
			(B.allow_password_reset ? '<a href="#" id="wup-forgot" class="wup-small">Forgot password?</a>' : "") + "</div>" +
			'<button class="wup-btn primary" style="width:100%;padding:11px" type="submit" id="wup-login-btn">Sign in</button></form>' +
			(B.support_email || B.support_phone ? '<p class="wup-muted wup-small" style="margin-top:22px;text-align:center">Need help? ' + esc([B.support_email, B.support_phone].filter(Boolean).join(" · ")) + "</p>" : "");
		$("#wup-show-pass").addEventListener("click", function () {
			var p = $("#wup-pass");
			p.type = p.type === "password" ? "text" : "password";
		});
		var f = $("#wup-forgot");
		if (f) f.addEventListener("click", function (e) { e.preventDefault(); showForgotForm($("#wup-email").value); });
		$("#wup-login-form").addEventListener("submit", function (e) {
			e.preventDefault();
			var btn = $("#wup-login-btn"), msg = $("#wup-login-msg");
			var usr = $("#wup-email").value.trim(), pwd = $("#wup-pass").value;
			if (!usr || !pwd) { msg.innerHTML = '<div class="wup-alert">Enter your email and password.</div>'; return; }
			busy(btn, true);
			api("/api/method/login", { usr: usr, pwd: pwd }, { post: true, guest: true })
				.then(function () {
					try {
						if ($("#wup-remember").checked) localStorage.setItem("wup-last-email", usr);
						else localStorage.removeItem("wup-last-email");
					} catch (err) { /* ignore */ }
					location.href = BASE + (location.pathname.indexOf(BASE + "/") === 0 ? location.pathname.slice(BASE.length) : "");
				})
				.catch(function (err) {
					busy(btn, false);
					msg.innerHTML = '<div class="wup-alert">' + esc(err.status === 401 || /invalid|incorrect/i.test(err.message) ? "The email or password is not correct." : err.message) + "</div>";
				});
		});
	}
	function showForgotForm(email) {
		var card = $("#wup-login-card");
		card.innerHTML =
			'<a href="#" id="wup-back-login" class="wup-small">' + icon("left") + ' Back to sign in</a><h2 style="margin-top:14px">Reset your password</h2><p class="wup-sub">We will email you a link to choose a new password.</p><div id="wup-forgot-msg"></div>' +
			'<form id="wup-forgot-form"><div class="wup-field"><label class="wup-label" for="wup-femail">Email</label><input class="wup-input" id="wup-femail" type="email" required value="' + esc(email || "") + '"></div><button class="wup-btn primary" style="width:100%;padding:11px" id="wup-forgot-btn">Send reset link</button></form>';
		$("#wup-back-login").addEventListener("click", function (e) { e.preventDefault(); showLoginForm($("#wup-femail").value); });
		$("#wup-forgot-form").addEventListener("submit", function (e) {
			e.preventDefault();
			var btn = $("#wup-forgot-btn");
			busy(btn, true);
			api("forgot_password", { email: $("#wup-femail").value.trim() }, { post: true, guest: true })
				.then(function (r) {
					busy(btn, false);
					$("#wup-forgot-msg").innerHTML = '<div class="wup-alert ok">' + esc((r && r.message) || "Check your email.") + "</div>";
				})
				.catch(function (err) {
					busy(btn, false);
					$("#wup-forgot-msg").innerHTML = '<div class="wup-alert">' + esc(err.message) + "</div>";
				});
		});
	}

	function logout() {
		api("/api/method/logout", {}, { post: true, guest: true }).catch(function () {}).then(function () { location.href = BASE; });
	}
	document.addEventListener("click", function (e) {
		if (e.target.closest && e.target.closest("[data-logout]")) { e.preventDefault(); logout(); }
	});

	// ================================================================== shell
	function setMode(mode) {
		var modes = BOOT.account.modes;
		var info = modes.filter(function (m) { return m.mode === mode; })[0] || modes[0];
		S.mode = info.mode;
		S.modeInfo = info;
		store.set("mode", S.mode);
	}
	function ensureShell() {
		if (!S.mode) setMode(store.get("mode", null) || params().get("as") || BOOT.account.modes[0].mode);
		if ($(".wup-shell")) return;
		var u = BOOT.user || {};
		var modes = BOOT.account.modes;
		var switcher = modes.length > 1
			? '<div class="wup-mode-switch" role="tablist">' + modes.map(function (m) {
				return '<button data-mode="' + esc(m.mode) + '" class="' + (m.mode === S.mode ? "active" : "") + '">' + esc(m.label) + "</button>";
			}).join("") + "</div>"
			: "";
		root.innerHTML =
			'<div class="wup-shell"><aside class="wup-sidebar" aria-label="Main menu"><a class="wup-brand" href="' + link("") + '" style="color:inherit;text-decoration:none">' + brandMark() + "<span>" + esc(B.portal_name) + "</span></a>" +
			'<div class="wup-account-chip"><span class="wup-muted wup-small" id="wup-mode-label"></span><b id="wup-party-name"></b></div>' + switcher +
			'<nav class="wup-nav" id="wup-nav"></nav><div class="wup-sidebar-foot">' + (B.support_email || B.support_phone ? "<div><b>Need help?</b></div>" : "") +
			(B.support_email ? '<div><a href="mailto:' + esc(B.support_email) + '">' + esc(B.support_email) + "</a></div>" : "") + (B.support_phone ? "<div>" + esc(B.support_phone) + "</div>" : "") + "</div></aside>" +
			'<div class="wup-backdrop" id="wup-backdrop"></div><div class="wup-main"><header class="wup-topbar">' +
			'<button class="wup-btn ghost icon-only wup-menu-btn" id="wup-menu" aria-label="Menu">' + icon("menu") + "</button>" +
			'<div class="wup-search" id="wup-search">' + icon("search") + '<input class="wup-input" id="wup-search-input" type="search" placeholder="Search orders, invoices, deliveries…" autocomplete="off" aria-label="Search"><div class="wup-search-results wup-hidden" id="wup-search-results"></div></div>' +
			'<div class="wup-top-actions"><button class="wup-btn ghost icon-only" id="wup-search-toggle" aria-label="Search" style="display:none">' + icon("search") + "</button>" +
			'<a class="wup-btn ghost icon-only wup-bell wup-hidden" id="wup-cart-btn" href="' + link("cart") + '" aria-label="Cart">' + icon("cart") + '<span class="wup-count wup-hidden" id="wup-cart-count"></span></a>' +
			'<a class="wup-btn ghost icon-only wup-bell" href="' + link("notifications") + '" aria-label="Notifications">' + icon("bell") + '<span class="wup-count wup-hidden" id="wup-bell-count"></span></a>' +
			'<button class="wup-btn ghost icon-only" id="wup-theme" aria-label="Light or dark">' + icon(document.documentElement.getAttribute("data-theme") === "dark" ? "sun" : "moon") + "</button>" +
			'<div class="wup-dropdown"><button class="wup-btn ghost" id="wup-user-btn" style="padding:3px 6px" aria-haspopup="true"><span class="wup-avatar">' + esc(initials(u.full_name)) + "</span></button>" +
			'<div class="wup-dropdown-menu wup-hidden" id="wup-user-menu"><div class="wup-dropdown-head"><b>' + esc(u.full_name) + '</b><div class="wup-muted wup-small">' + esc(u.email) + '</div><div class="wup-small" style="margin-top:4px">' + esc(BOOT.account.role) + "</div></div>" +
			'<a href="' + link("profile") + '">' + icon("user") + "My account</a><a href=\"" + link("notifications") + '">' + icon("bell") + "Notifications</a><button data-logout>" + icon("logout") + "Sign out</button></div></div></div>" +
			'</header><main class="wup-content" id="wup-view" tabindex="-1"></main></div></div>';
		renderNav();
		$("#wup-menu").addEventListener("click", function () { $(".wup-shell").classList.toggle("nav-open"); });
		$("#wup-backdrop").addEventListener("click", closeNav);
		$("#wup-theme").addEventListener("click", function () {
			var dark = document.documentElement.getAttribute("data-theme") !== "dark";
			if (dark) document.documentElement.setAttribute("data-theme", "dark");
			else document.documentElement.removeAttribute("data-theme");
			try { localStorage.setItem("wup-theme", dark ? "dark" : "light"); } catch (e) { /* ignore */ }
			this.innerHTML = icon(dark ? "sun" : "moon");
		});
		$("#wup-user-btn").addEventListener("click", function (e) {
			e.stopPropagation();
			$("#wup-user-menu").classList.toggle("wup-hidden");
		});
		document.addEventListener("click", function (e) {
			if (!e.target.closest(".wup-dropdown")) { var m = $("#wup-user-menu"); if (m) m.classList.add("wup-hidden"); }
			if (!e.target.closest("#wup-search")) { var r = $("#wup-search-results"); if (r) r.classList.add("wup-hidden"); }
		});
		$$("[data-mode]").forEach(function (b) {
			b.addEventListener("click", function () {
				setMode(this.getAttribute("data-mode"));
				$$("[data-mode]").forEach(function (x) { x.classList.toggle("active", x.getAttribute("data-mode") === S.mode); });
				renderNav();
				refreshCounters();
				go("", false);
			});
		});
		setupSearch();
		refreshCounters();
		clearInterval(S.pollTimer);
		S.pollTimer = setInterval(refreshCounters, 60000);
		var mq = window.matchMedia("(max-width: 640px)");
		function syncSearch() { $("#wup-search-toggle").style.display = mq.matches ? "inline-flex" : "none"; }
		if (mq.addEventListener) mq.addEventListener("change", syncSearch);
		syncSearch();
		$("#wup-search-toggle").addEventListener("click", function () {
			$("#wup-search").classList.toggle("mobile-open");
			$("#wup-search-input").focus();
		});
	}
	function renderNav() {
		$("#wup-mode-label").textContent = S.modeInfo.label + " account";
		$("#wup-party-name").textContent = S.modeInfo.party_name;
		$("#wup-nav").innerHTML = S.modeInfo.nav.map(function (n) {
			var count = n.key === "messages" ? '<span class="wup-count wup-hidden" data-count="messages"></span>' : n.key === "notifications" ? '<span class="wup-count wup-hidden" data-count="notifications"></span>' : "";
			return '<a href="' + link(n.path) + '" data-nav="' + esc(n.key) + '">' + icon(n.icon) + "<span>" + esc(n.label) + "</span>" + count + "</a>";
		}).join("");
		updateCartBadge();
		paintCounters();
	}
	function setActiveNav(key) {
		$$("#wup-nav a").forEach(function (a) { a.classList.toggle("active", a.getAttribute("data-nav") === key); });
		var item = key ? navItem(key) : null;
		document.title = (item ? item.label + " · " : "") + (B.portal_name || "");
	}
	function closeNav() { var s = $(".wup-shell"); if (s) s.classList.remove("nav-open"); }
	function refreshCounters() {
		if (!S.mode) return;
		api("counters", asParty()).then(function (c) { S.counters = c || S.counters; paintCounters(); }).catch(function () {});
	}
	function paintCounters() {
		var c = S.counters || {};
		var bell = $("#wup-bell-count");
		if (bell) { bell.textContent = c.notifications > 99 ? "99+" : c.notifications; bell.classList.toggle("wup-hidden", !c.notifications); }
		$$("[data-count]").forEach(function (el) {
			var v = c[el.getAttribute("data-count")] || 0;
			el.textContent = v > 99 ? "99+" : v;
			el.classList.toggle("wup-hidden", !v);
		});
	}

	// ---------------------------------------------------------------- global search
	function setupSearch() {
		var input = $("#wup-search-input"), box = $("#wup-search-results"), active = -1, results = [];
		var run = debounce(function () {
			var q = input.value.trim();
			if (q.length < 2) { box.classList.add("wup-hidden"); return; }
			api("search", asParty({ q: q })).then(function (rows) {
				if (input.value.trim() !== q) return;
				results = rows || [];
				active = -1;
				box.innerHTML = results.length
					? results.map(function (r, i) { return resultLink(r, i); }).join("") + '<a href="' + link("search") + "?q=" + encodeURIComponent(q) + '" class="wup-small">' + icon("search") + "See all results</a>"
					: '<div class="wup-empty" style="padding:16px">No matches</div>';
				box.classList.remove("wup-hidden");
			}).catch(function () {});
		}, 280);
		input.addEventListener("input", run);
		input.addEventListener("focus", function () { if (box.innerHTML && input.value.trim().length > 1) box.classList.remove("wup-hidden"); });
		input.addEventListener("keydown", function (e) {
			var links = $$("a", box);
			if (e.key === "ArrowDown" || e.key === "ArrowUp") {
				e.preventDefault();
				active = Math.max(0, Math.min(links.length - 1, active + (e.key === "ArrowDown" ? 1 : -1)));
				links.forEach(function (l, i) { l.classList.toggle("active", i === active); });
			} else if (e.key === "Enter") {
				e.preventDefault();
				if (active >= 0 && links[active]) links[active].click();
				else if (input.value.trim()) go("search?q=" + encodeURIComponent(input.value.trim()));
				box.classList.add("wup-hidden");
			} else if (e.key === "Escape") {
				box.classList.add("wup-hidden");
			}
		});
		box.addEventListener("click", function () { box.classList.add("wup-hidden"); $("#wup-search").classList.remove("mobile-open"); });
	}
	function resultHref(r) {
		if (r.doctype === "Message") return link("messages/" + encodeURIComponent(r.thread));
		return docLink(r.slug, r.name);
	}
	function resultLink(r) {
		return '<a href="' + esc(resultHref(r)) + '">' + icon(r.doctype === "Message" ? "chat" : "file") + '<div class="wup-grow"><div><b>' + esc(r.name) + "</b> " + (r.title ? '<span class="wup-muted">' + esc(r.title) + "</span>" : "") + '</div><div class="wup-small wup-muted">' + esc(r.label) + (r.date ? " · " + esc(r.date) : "") + "</div></div></a>";
	}

	// ================================================================== dashboard
	function greeting() {
		var h = new Date().getHours();
		return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
	}
	function viewDashboard(el, token) {
		el.innerHTML = skeleton("cards");
		return api("get_dashboard", asParty()).then(function (d) {
			if (stale(token)) return;
			var first = String((BOOT.user && BOOT.user.full_name) || "").split(" ")[0];
			var actions = [];
			if (S.mode === "Customer" && hasNav("catalog")) actions.push('<a class="wup-btn" href="' + link("catalog") + '">' + icon("cart") + "New order</a>");
			if (S.mode === "Supplier") {
				var po = S.modeInfo.nav.filter(function (n) { return n.doctype === "Purchase Order"; })[0];
				if (po) actions.push('<a class="wup-btn" href="' + link(po.path) + '">' + icon("cart") + "Purchase orders</a>");
			}
			if (hasNav("ledger")) actions.push('<a class="wup-btn" href="' + link("ledger") + '">' + icon("book") + "Account statement</a>");
			if (hasNav("messages")) actions.push('<a class="wup-btn" href="' + link("messages") + '">' + icon("chat") + "Message us" + (d.unread_messages ? " (" + d.unread_messages + ")" : "") + "</a>");
			var html =
				'<div class="wup-welcome"><h1>' + esc(greeting()) + (first ? ", " + esc(first) : "") + "</h1><p>" + esc(d.party_name) + '</p><div class="wup-row">' + actions.join("") + "</div></div>";
			if (d.kpis && d.kpis.length) {
				html += '<div class="wup-kpis">' + d.kpis.map(function (k) {
					var tag = k.link ? "a" : "div";
					return "<" + tag + ' class="wup-kpi tone-' + esc(k.tone || "slate") + '"' + (k.link ? ' href="' + link(k.link) + '"' : "") + '><div class="wup-kpi-top"><span class="wup-kpi-label">' + esc(k.label) + '</span><span class="wup-kpi-ico">' + icon(k.icon || "file") + '</span></div><div class="wup-kpi-value" title="' + esc(k.value) + '">' + esc(k.value) + "</div>" + (k.sub ? '<div class="wup-kpi-sub">' + esc(k.sub) + "</div>" : "") + "</" + tag + ">";
				}).join("") + "</div>";
			}
			if (d.charts && d.charts.length) html += '<div class="wup-grid wup-grid-2" style="margin-bottom:16px">' + d.charts.map(chartCard).join("") + "</div>";
			if (d.sections && d.sections.length) {
				html += '<div class="wup-grid wup-grid-2">' + d.sections.map(function (s) {
					var rows = (s.rows || []).length
						? '<div class="wup-mini-list">' + s.rows.map(function (r) {
							return '<a href="' + docLink(r.slug, r.name) + '"><div class="wup-grow"><div class="wup-doc-no">' + esc(r.name) + '</div><div class="wup-small wup-muted">' + esc(r.date) + "</div></div>" + (r.amount ? '<div class="wup-num"><b>' + esc(r.amount) + "</b></div>" : "") + badge(r.status) + "</a>";
						}).join("") + "</div>"
						: empty("Nothing here yet");
					return '<div class="wup-card"><div class="wup-card-head"><h3>' + esc(s.title) + "</h3>" + (s.link ? '<a class="wup-small" href="' + link(s.link) + '">View all</a>' : "") + "</div>" + rows + "</div>";
				}).join("") + "</div>";
			}
			if (!d.kpis.length && !d.sections.length) html += '<div class="wup-card">' + empty("Your documents will appear here.", "file") + "</div>";
			el.innerHTML = html;
		});
	}

	// ================================================================== lists
	function viewList(el, token, slug) {
		var nav = navItem("list:" + slug);
		if (!nav) { el.innerHTML = errorBox({ message: "This page is not available.", status: 403 }); return; }
		var p = params();
		var st = { search: p.get("q") || "", status: p.get("status") || "", from_date: p.get("from") || "", to_date: p.get("to") || "", start: parseInt(p.get("start") || "0", 10) || 0, sort: p.get("sort") || "desc", page_length: 20 };
		el.innerHTML =
			pageHead(nav.label, [{ label: "Dashboard", href: link("") }, { label: nav.label }], '<a class="wup-btn wup-hidden" id="wup-export">' + icon("download") + "Excel</a>") +
			'<div class="wup-card"><div class="wup-toolbar"><div class="wup-search-box">' + icon("search") + '<input class="wup-input" id="f-q" type="search" placeholder="Search number or reference" value="' + esc(st.search) + '"></div>' +
			'<select class="wup-select" id="f-status" aria-label="Status"><option value="">All statuses</option></select>' +
			'<input class="wup-input" type="date" id="f-from" value="' + esc(st.from_date) + '" aria-label="From date" title="From date">' +
			'<input class="wup-input" type="date" id="f-to" value="' + esc(st.to_date) + '" aria-label="To date" title="To date">' +
			'<button class="wup-btn sm" id="f-sort" title="Sort by date">' + (st.sort === "asc" ? "Oldest first" : "Newest first") + "</button>" +
			'<button class="wup-btn sm ghost" id="f-clear">Clear</button></div><div id="wup-list-body">' + skeleton() + '</div><div class="wup-pager" id="wup-pager"></div></div>';

		function syncUrl() {
			var q = qs({ q: st.search, status: st.status, from: st.from_date, to: st.to_date, start: st.start || "", sort: st.sort === "asc" ? "asc" : "" });
			history.replaceState({}, "", link("list/" + slug) + (q ? "?" + q : ""));
		}
		function load() {
			syncUrl();
			api("doc_list", asParty({ doctype: slug, search: st.search, status: st.status, from_date: st.from_date, to_date: st.to_date, start: st.start, page_length: st.page_length, sort: st.sort }))
				.then(function (d) {
					if (stale(token)) return;
					var sel = $("#f-status");
					if (sel.options.length === 1) {
						d.status_options.forEach(function (s) { sel.insertAdjacentHTML("beforeend", '<option value="' + esc(s) + '">' + esc(s) + "</option>"); });
						sel.value = st.status;
					}
					var exp = $("#wup-export");
					if (d.can_export) {
						exp.classList.remove("wup-hidden");
						exp.href = fileUrl("export_list", asParty({ doctype: slug, search: st.search, status: st.status, from_date: st.from_date, to_date: st.to_date }));
					}
					if (!d.rows.length) {
						$("#wup-list-body").innerHTML = empty(st.search || st.status || st.from_date || st.to_date ? "No documents match these filters." : "No documents yet.", nav.icon);
						$("#wup-pager").innerHTML = "";
						return;
					}
					var head = "<tr><th>Number</th><th>Date</th><th>Status</th>" + d.columns.map(function (c) { return '<th class="' + (c.numeric ? "num" : "") + '">' + esc(c.label) + "</th>"; }).join("") + "</tr>";
					var body = d.rows.map(function (r) {
						return '<tr class="clickable" data-href="' + esc(docLink(slug, r.name)) + '"><td data-label="Number"><a class="wup-doc-no" href="' + esc(docLink(slug, r.name)) + '">' + esc(r.name) + "</a>" + (r.title && r.title !== r.name ? '<div class="wup-small wup-muted">' + esc(r.title) + "</div>" : "") +
							'</td><td data-label="Date" class="wup-nowrap">' + esc(r.date) + '</td><td data-label="Status">' + badge(r.status) + "</td>" +
							r.cols.map(function (v, i) { return '<td data-label="' + esc(d.columns[i].label) + '" class="' + (d.columns[i].numeric ? "num" : "") + '">' + esc(v) + "</td>"; }).join("") + "</tr>";
					}).join("");
					$("#wup-list-body").innerHTML = '<div class="wup-table-wrap"><table class="wup-table responsive"><thead>' + head + "</thead><tbody>" + body + "</tbody></table></div>";
					$$("#wup-list-body tr[data-href]").forEach(function (tr) {
						tr.addEventListener("click", function (e) { if (!e.target.closest("a")) go(tr.getAttribute("data-href")); });
					});
					var to = Math.min(d.start + d.rows.length, d.total);
					$("#wup-pager").innerHTML = "<span>" + (d.start + 1) + "–" + to + " of " + d.total + '</span><div class="wup-row"><button class="wup-btn sm" id="p-prev" ' + (d.start <= 0 ? "disabled" : "") + ">" + icon("left") + 'Previous</button><button class="wup-btn sm" id="p-next" ' + (to >= d.total ? "disabled" : "") + ">Next" + icon("right") + "</button></div>";
					$("#p-prev").addEventListener("click", function () { st.start = Math.max(0, st.start - st.page_length); load(); window.scrollTo(0, 0); });
					$("#p-next").addEventListener("click", function () { st.start += st.page_length; load(); window.scrollTo(0, 0); });
				})
				.catch(function (e) { if (!stale(token)) $("#wup-list-body").innerHTML = errorBox(e); });
		}
		$("#f-q").addEventListener("input", debounce(function () { st.search = this.value.trim(); st.start = 0; load(); }, 350));
		$("#f-status").addEventListener("change", function () { st.status = this.value; st.start = 0; load(); });
		$("#f-from").addEventListener("change", function () { st.from_date = this.value; st.start = 0; load(); });
		$("#f-to").addEventListener("change", function () { st.to_date = this.value; st.start = 0; load(); });
		$("#f-sort").addEventListener("click", function () { st.sort = st.sort === "asc" ? "desc" : "asc"; this.textContent = st.sort === "asc" ? "Oldest first" : "Newest first"; st.start = 0; load(); });
		$("#f-clear").addEventListener("click", function () {
			st.search = st.status = st.from_date = st.to_date = ""; st.start = 0;
			$("#f-q").value = ""; $("#f-status").value = ""; $("#f-from").value = ""; $("#f-to").value = "";
			load();
		});
		load();
	}

	// ================================================================== document view
	function viewDoc(el, token, slug, name) {
		el.innerHTML = skeleton();
		return api("get_doc", asParty({ doctype: slug, name: name })).then(function (d) {
			if (stale(token)) return;
			var pdf = function (dl) { return fileUrl("doc_pdf", asParty({ doctype: slug, name: d.name, download: dl ? 1 : "" })); };
			var actions = "";
			if (d.actions.print) actions += '<a class="wup-btn" href="' + esc(pdf(false)) + '" target="_blank" rel="noopener">' + icon("printer") + 'Print</a><a class="wup-btn" href="' + esc(pdf(true)) + '">' + icon("download") + "PDF</a>";
			if (d.actions.messages) actions += '<button class="wup-btn primary" id="wup-goto-msg">' + icon("chat") + "Message us</button>";
			var listNav = navItem("list:" + slug);
			var html =
				'<div class="wup-crumbs"><a href="' + link("") + '">Dashboard</a>' + icon("right") + (listNav ? '<a href="' + link(listNav.path) + '">' + esc(listNav.label) + "</a>" : "<span>" + esc(d.label) + "</span>") + icon("right") + "<span>" + esc(d.name) + "</span></div>" +
				'<div class="wup-doc-head"><div><div class="wup-doc-title"><h1>' + esc(d.name) + "</h1>" + badge(d.status) + '</div><div class="wup-doc-meta"><span>' + icon("clock", "wup-small") + " " + esc(d.date) + "</span>" + (d.title && d.title !== d.name ? "<span>" + esc(d.title) + "</span>" : "") + (d.status.description ? "<span>" + esc(d.status.description) + "</span>" : "") + "</div></div>" +
				'<div class="wup-row">' + (d.amount ? '<div class="wup-doc-amount">' + esc(d.amount) + "</div>" : "") + "</div></div>" +
				'<div class="wup-row" style="margin:-6px 0 18px">' + actions + "</div>";

			if (d.po) html += poPanel(d);
			if (d.rfq && (d.rfq.can_quote || d.rfq.quotations.length)) html += rfqPanel(d);
			if (d.tracker && d.tracker.steps && d.tracker.steps.length) html += '<div class="wup-card" style="margin-bottom:18px">' + trackerHtml(d.tracker) + "</div>";

			var left = "";
			if (d.fields.length) {
				left += '<div class="wup-card" style="margin-bottom:18px"><div class="wup-card-head"><h3>Details</h3></div><div class="wup-card-body"><div class="wup-fields">' +
					d.fields.filter(function (f) { return f.value !== ""; }).map(function (f) {
						return '<div class="' + (f.long ? "long" : "") + '"><div class="k">' + esc(f.label) + '</div><div class="v ' + (f.long ? "wup-pre" : "") + '">' + esc(f.value) + "</div></div>";
					}).join("") + "</div></div></div>";
			}
			d.tables.forEach(function (t) {
				if (!t.rows.length) return;
				left += '<div class="wup-card" style="margin-bottom:18px"><div class="wup-card-head"><h3>' + esc(t.label) + '</h3><span class="wup-muted wup-small">' + t.rows.length + ' rows</span></div><div class="wup-table-wrap"><table class="wup-table responsive"><thead><tr><th>#</th>' +
					t.columns.map(function (c) { return '<th class="' + (c.numeric ? "num" : "") + '">' + esc(c.label) + "</th>"; }).join("") + "</tr></thead><tbody>" +
					t.rows.map(function (r, i) {
						return '<tr><td data-label="#">' + (i + 1) + "</td>" + r.map(function (v, j) { return '<td data-label="' + esc(t.columns[j].label) + '" class="' + (t.columns[j].numeric ? "num" : "") + '">' + esc(v) + "</td>"; }).join("") + "</tr>";
					}).join("") + "</tbody></table></div></div>";
			});
			if (!left) left = '<div class="wup-card">' + empty("No details to show.") + "</div>";

			var right = "";
			if (d.related.length) {
				right += '<div class="wup-card" style="margin-bottom:18px"><div class="wup-card-head"><h3>Related documents</h3></div><div class="wup-related">' +
					d.related.map(function (r) {
						return '<a href="' + docLink(r.slug, r.name) + '">' + icon("file") + '<div class="wup-grow"><div class="wup-doc-no">' + esc(r.name) + '</div><div class="wup-small wup-muted">' + esc(r.label) + " · " + esc(r.date) + "</div></div>" + badge(r.status) + "</a>";
					}).join("") + "</div></div>";
			}
			if (d.actions.attachments && d.attachments.length) {
				right += '<div class="wup-card" style="margin-bottom:18px"><div class="wup-card-head"><h3>Files</h3></div>' + d.attachments.map(fileRow).join("") + "</div>";
			}
			if (d.actions.messages) {
				right += '<div class="wup-card" id="wup-doc-thread"><div class="wup-card-head"><h3>Messages</h3></div><div id="wup-doc-thread-body">' + skeleton() + "</div></div>";
			}
			html += '<div class="wup-doc-layout"><div>' + left + "</div><div>" + right + "</div></div>";
			el.innerHTML = html;

			var gm = $("#wup-goto-msg");
			if (gm) gm.addEventListener("click", function () {
				var t = $("#wup-doc-thread");
				t.scrollIntoView({ behavior: "smooth", block: "start" });
				var ta = $("textarea", t);
				if (ta) setTimeout(function () { ta.focus(); }, 350);
			});
			if (d.actions.messages) renderThread($("#wup-doc-thread-body"), d.slug + "~" + d.name, { compact: true, token: token });
			if (d.po) bindPo(d, slug);
			if (d.rfq && d.rfq.can_quote) bindRfq(d);
		});
	}
	function fileRow(f) {
		return '<div class="wup-file">' + icon("clip") + '<div class="wup-grow"><div>' + esc(f.file_name) + '</div><div class="wup-small wup-muted">' + esc(f.date || "") + (f.size ? " · " + Math.max(1, Math.round(f.size / 1024)) + " KB" : "") + "</div></div>" +
			(cap("can_download") ? '<a class="wup-btn sm" href="' + esc(fileUrl("download_file", { file_id: f.id })) + '">' + icon("download") + "</a>" : "") + "</div>";
	}
	function trackerHtml(t) {
		return '<div class="wup-tracker ' + (t.cancelled ? "cancelled" : "") + '">' + t.steps.map(function (s, i) {
			var cls = s.done ? "done" : s.current ? "current" : "";
			return '<div class="wup-step ' + cls + '"><div class="wup-step-dot">' + (s.done ? icon("check") : i + 1) + '</div><div class="wup-step-label">' + esc(s.label) + '</div><div class="wup-step-note">' + esc(s.note || s.when || "") + "</div></div>";
		}).join("") + "</div>";
	}

	// ---------------------------------------------------------------- supplier: purchase order response
	function poPanel(d) {
		var po = d.po, latest = po.latest;
		var head = latest
			? "<h3>Your response: " + esc(latest.action) + "</h3><div class=\"wup-muted\">" + esc(latest.when) + (latest.expected ? " · expected delivery " + esc(latest.expected) : "") + "</div>"
			: po.open ? "<h3>Please confirm this purchase order</h3><div class=\"wup-muted\">" + (po.required_by ? "Required by " + esc(po.required_by) + ". " : "") + "Let us know if you can supply it, or request changes.</div>" : "<h3>This purchase order is closed</h3>";
		var btns = (po.actions || []).map(function (a) {
			var label = { Accepted: "Accept order", Rejected: "Reject", "Modification Requested": "Request changes", "Delivery Date Updated": "Update delivery date" }[a] || a;
			var cls = a === "Accepted" ? "primary" : a === "Rejected" ? "danger" : "";
			return '<button class="wup-btn ' + cls + '" data-po-action="' + esc(a) + '">' + esc(label) + "</button>";
		}).join("");
		var hist = po.history && po.history.length > 1
			? '<details style="margin-top:10px"><summary class="wup-small">Response history (' + po.history.length + ")</summary>" + po.history.map(function (h) {
				return '<div class="wup-small" style="padding:6px 0;border-bottom:1px solid var(--wup-border)"><b>' + esc(h.action) + "</b> · " + esc(h.when) + " · " + esc(h.by) + (h.expected ? " · " + esc(h.expected) : "") + (h.reason ? '<div class="wup-muted">' + esc(h.reason) + "</div>" : "") + "</div>";
			}).join("") + "</details>"
			: "";
		return '<div class="wup-callout ' + (!latest && po.open ? "warn" : "") + '"><div class="wup-between"><div>' + head + '</div><div class="wup-row">' + btns + "</div></div>" + hist + "</div>";
	}
	function bindPo(d, slug) {
		$$("[data-po-action]").forEach(function (b) {
			b.addEventListener("click", function () {
				var action = this.getAttribute("data-po-action");
				var needDate = action === "Accepted" || action === "Delivery Date Updated";
				var needReason = action === "Rejected" || action === "Modification Requested";
				var body =
					(needDate ? '<div class="wup-field"><label class="wup-label">Expected delivery date' + (action === "Delivery Date Updated" ? " *" : "") + '</label><input class="wup-input" type="date" id="po-date" min="' + todayISO() + '"></div>' : "") +
					(needReason ? '<div class="wup-field"><label class="wup-label">' + (action === "Rejected" ? "Reason for rejecting *" : "What should change? *") + '</label><textarea class="wup-textarea" id="po-reason"></textarea></div>' : "") +
					'<div class="wup-field"><label class="wup-label">Remarks (optional)</label><textarea class="wup-textarea" id="po-remarks" style="min-height:60px"></textarea></div>';
				modal({
					title: { Accepted: "Accept purchase order", Rejected: "Reject purchase order", "Modification Requested": "Request changes", "Delivery Date Updated": "Update delivery date" }[action] + " " + d.name,
					body: body,
					actions: [
						{ label: "Cancel" },
						{
							label: action === "Rejected" ? "Reject order" : "Send",
							primary: action !== "Rejected",
							danger: action === "Rejected",
							onClick: function (m, close, btn) {
								var args = { name: d.name, action: action, expected_delivery_date: needDate ? $("#po-date", m).value : "", reason: needReason ? $("#po-reason", m).value.trim() : "", remarks: $("#po-remarks", m).value.trim() };
								if (needReason && !args.reason) { toast("Please fill in the reason.", "error"); return; }
								if (action === "Delivery Date Updated" && !args.expected_delivery_date) { toast("Please choose the date.", "error"); return; }
								busy(btn, true);
								api("respond_po", args, { post: true }).then(function () {
									close();
									toast("Thank you, your response was sent.", "ok");
									render();
								}).catch(function (e) { busy(btn, false); showError(e); });
							},
						},
					],
				});
			});
		});
	}

	// ---------------------------------------------------------------- supplier: quotation against RFQ
	function rfqPanel(d) {
		var r = d.rfq;
		var sent = r.quotations.length
			? '<div class="wup-small" style="margin-top:8px">Your quotations: ' + r.quotations.map(function (q) { return '<a href="' + docLink("supplier-quotation", q.name) + '">' + esc(q.name) + "</a>" + (q.draft ? " (under review)" : ""); }).join(", ") + "</div>"
			: "";
		if (!r.can_quote) return '<div class="wup-callout"><h3>Quotation</h3>' + sent + "</div>";
		var rows = r.items.map(function (it) {
			return '<tr><td data-label="Item"><b>' + esc(it.item_name) + '</b><div class="wup-small wup-muted">' + esc(it.item_code) + (it.description && it.description !== it.item_name ? " · " + esc(it.description) : "") + '</div></td><td data-label="Qty" class="num">' + esc(it.qty) + " " + esc(it.uom || "") + '</td><td data-label="Needed by">' + esc(it.schedule_date || "") + '</td><td data-label="Your rate" class="num"><input class="wup-input" style="max-width:140px;text-align:right" type="number" min="0" step="any" data-rate="' + esc(it.row) + '" placeholder="0.00"></td></tr>';
		}).join("");
		return '<div class="wup-callout"><div class="wup-between"><div><h3>Send your quotation</h3><div class="wup-muted">Enter your rate per unit. Leave empty for items you cannot supply.</div>' + sent + "</div></div>" +
			'<div class="wup-card" style="margin-top:12px"><div class="wup-table-wrap"><table class="wup-table responsive"><thead><tr><th>Item</th><th class="num">Quantity</th><th>Needed by</th><th class="num">Your rate</th></tr></thead><tbody>' + rows + "</tbody></table></div>" +
			'<div class="wup-card-body"><div class="wup-form-grid"><div class="wup-field"><label class="wup-label">Valid till</label><input class="wup-input" type="date" id="rfq-valid" min="' + todayISO() + '"></div><div class="wup-field"><label class="wup-label">Remarks / terms</label><input class="wup-input" id="rfq-remarks"></div></div>' +
			'<button class="wup-btn primary" id="rfq-send">' + icon("send") + "Send quotation</button></div></div></div>";
	}
	function bindRfq(d) {
		$("#rfq-send").addEventListener("click", function () {
			var rates = {}, n = 0;
			$$("[data-rate]").forEach(function (i) { var v = parseFloat(i.value); if (v > 0) { rates[i.getAttribute("data-rate")] = v; n++; } });
			if (!n) { toast("Enter a rate for at least one item.", "error"); return; }
			var btn = this;
			busy(btn, true);
			api("submit_quotation", { rfq: d.name, rates: rates, valid_till: $("#rfq-valid").value, remarks: $("#rfq-remarks").value.trim() }, { post: true })
				.then(function (r) { toast("Quotation " + r.name + " sent. Thank you!", "ok"); render(); })
				.catch(function (e) { busy(btn, false); showError(e); });
		});
	}

	// ================================================================== messages
	function viewMessages(el, token, thread) {
		el.innerHTML = pageHead("Messages", [{ label: "Dashboard", href: link("") }, { label: "Messages" }]) + '<div class="wup-card wup-msg-layout ' + (thread ? "has-thread" : "") + '" id="wup-msg"><div class="wup-threads" id="wup-threads">' + skeleton() + '</div><div class="wup-thread" id="wup-thread"></div></div>';
		return api("get_threads", asParty()).then(function (rows) {
			if (stale(token)) return;
			var current = thread || (rows[0] && window.innerWidth > 860 ? rows[0].thread : "");
			$("#wup-threads").innerHTML = rows.map(function (t) {
				return '<a href="' + link("messages/" + encodeURIComponent(t.thread)) + '" class="' + (t.thread === current ? "active" : "") + '"><div class="t">' + icon(t.doctype ? "file" : "chat") + '<span class="wup-grow">' + esc(t.title) + "</span>" + (t.unread ? '<span class="wup-count">' + t.unread + "</span>" : "") + '</div><div class="p">' + esc(t.last_from ? t.last_from + ": " : "") + esc(t.last_message || "Start a conversation") + '</div><div class="wup-small wup-muted">' + esc(t.when) + "</div></a>";
			}).join("");
			if (current) {
				$("#wup-thread").innerHTML = (thread ? '<div style="padding:10px 12px;border-bottom:1px solid var(--wup-border)"><a class="wup-btn sm ghost" href="' + link("messages") + '">' + icon("left") + "All conversations</a></div>" : "") + '<div id="wup-thread-body" style="display:flex;flex-direction:column;flex:1"></div>';
				renderThread($("#wup-thread-body"), current, { token: token });
			} else {
				$("#wup-thread").innerHTML = empty("Choose a conversation", "chat");
			}
		});
	}
	function renderThread(box, thread, opts) {
		opts = opts || {};
		return api("get_thread", asParty({ thread: thread })).then(function (t) {
			if (opts.token && stale(opts.token)) return;
			var head = opts.compact ? "" : '<div class="wup-card-head"><h3>' + esc(t.title) + "</h3>" + (t.doctype ? '<a class="wup-small" href="' + docLink(t.slug, t.name) + '">Open document</a>' : "") + "</div>";
			var bubbles = t.messages.length
				? t.messages.map(function (m) {
					return '<div class="wup-bubble ' + (m.mine ? "mine" : "") + '">' + (m.mine ? "" : '<div class="who">' + esc(m.sender) + "</div>") + '<div class="wup-pre">' + esc(m.text) + "</div>" +
						m.files.map(function (f) { return '<a class="f" href="' + esc(fileUrl("download_file", { file_id: f.id })) + '">' + icon("clip") + esc(f.file_name) + "</a>"; }).join("") +
						'<div class="meta"><span>' + esc(m.when) + "</span>" + (m.mine ? "<span>" + (m.seen ? "Read" : "Sent") + "</span>" : m.private ? "<span>Only to you</span>" : "") + "</div></div>";
				}).join("")
				: '<div class="wup-empty" style="padding:24px">No messages yet. Write to us below.</div>';
			var composer = t.can_post
				? '<form class="wup-composer"><textarea class="wup-textarea" rows="1" placeholder="Write a message…" aria-label="Message"></textarea>' +
				(t.can_upload ? '<input type="file" class="wup-hidden" data-file><button type="button" class="wup-btn ghost icon-only" data-attach aria-label="Attach file">' + icon("clip") + "</button>" : "") +
				'<button class="wup-btn primary icon-only" type="submit" aria-label="Send">' + icon("send") + '</button></form><div class="wup-small wup-muted" data-attach-name style="padding:0 14px 10px"></div>'
				: "";
			box.innerHTML = head + '<div class="wup-bubbles">' + bubbles + "</div>" + composer;
			var list = $(".wup-bubbles", box);
			list.scrollTop = list.scrollHeight;
			refreshCounters();
			var form = $("form", box);
			if (!form) return;
			var ta = $("textarea", form), fileInput = $("[data-file]", form), attachName = $("[data-attach-name]", box);
			ta.addEventListener("input", function () { ta.style.height = "auto"; ta.style.height = Math.min(ta.scrollHeight, 160) + "px"; });
			ta.addEventListener("keydown", function (e) { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); form.requestSubmit ? form.requestSubmit() : form.dispatchEvent(new Event("submit")); } });
			if (fileInput) {
				$("[data-attach]", form).addEventListener("click", function () { fileInput.click(); });
				fileInput.addEventListener("change", function () {
					var f = fileInput.files[0];
					var max = (feature("max_file_mb") || 5) * 1024 * 1024;
					if (f && f.size > max) { toast("The file is larger than " + (feature("max_file_mb") || 5) + " MB.", "error"); fileInput.value = ""; attachName.innerHTML = ""; return; }
					attachName.innerHTML = f ? '<span class="wup-attach-chip">' + icon("clip") + " " + esc(f.name) + "</span>" : "";
				});
			}
			form.addEventListener("submit", function (e) {
				e.preventDefault();
				var text = ta.value.trim(), file = fileInput && fileInput.files[0];
				if (!text && !file) return;
				var fd = new FormData();
				fd.append("thread", thread);
				fd.append("message", text);
				fd.append("as_party", S.mode);
				if (file) fd.append("file", file, file.name);
				var btn = $("button[type=submit]", form);
				busy(btn, true);
				api("post_message", null, { post: true, form: fd })
					.then(function () { renderThread(box, thread, opts); })
					.catch(function (err) { busy(btn, false); showError(err); });
			});
		}).catch(function (e) { box.innerHTML = errorBox(e); });
	}

	// ================================================================== catalogue + cart
	function cartGet() { return store.get("cart", {}) || {}; }
	function cartSet(c) { store.set("cart", c); updateCartBadge(); }
	function cartCount() { return Object.keys(cartGet()).length; }
	function updateCartBadge() {
		var btn = $("#wup-cart-btn"), c = $("#wup-cart-count");
		if (!btn) return;
		var show = S.mode === "Customer" && hasNav("catalog");
		btn.classList.toggle("wup-hidden", !show);
		var n = cartCount();
		c.textContent = n;
		c.classList.toggle("wup-hidden", !n);
	}
	function addToCart(item, qty) {
		var c = cartGet();
		var cur = c[item.item_code];
		c[item.item_code] = {
			qty: (cur ? cur.qty : 0) + qty,
			item_name: item.item_name, price: item.price, price_text: item.price_text, currency: item.currency, uom: item.uom, image: item.image,
		};
		cartSet(c);
		toast(item.item_name + " added to cart", "ok");
	}
	function productCard(it, favs) {
		var fav = favs.indexOf(it.item_code) >= 0;
		var stock = it.in_stock === undefined ? "" : it.in_stock ? '<span class="wup-badge green">' + (it.stock_qty !== undefined ? esc(it.stock_qty) + " in stock" : "In stock") + "</span>" : '<span class="wup-badge orange">On order</span>';
		return '<div class="wup-card wup-product" data-code="' + esc(it.item_code) + '"><div class="wup-product-img">' + (it.image ? '<img loading="lazy" src="' + esc(it.image) + '" alt="">' : '<span class="ph">' + esc(initials(it.item_name)) + "</span>") +
			'<button class="wup-fav ' + (fav ? "on" : "") + '" data-fav aria-label="Favourite">' + icon("star") + '</button></div><div class="wup-product-body"><div class="wup-product-name">' + esc(it.item_name) + '</div><div class="wup-product-code">' + esc(it.item_code) + (it.uom ? " · " + esc(it.uom) : "") + "</div>" +
			(it.description && it.description !== it.item_name ? '<div class="wup-product-desc">' + esc(it.description) + "</div>" : "") +
			(it.price_text !== undefined ? '<div class="wup-price">' + esc(it.price_text) + "</div>" : "") + '<div class="wup-row">' + stock + "</div>" +
			'<div class="wup-product-foot"><div class="wup-qty"><button type="button" data-dec aria-label="Less">−</button><input type="number" min="0" step="any" value="' + esc(it.min_qty || 1) + '" aria-label="Quantity"><button type="button" data-inc aria-label="More">+</button></div><button class="wup-btn primary sm wup-grow" data-add>' + icon("plus") + "Add</button></div></div></div>";
	}
	function bindProducts(container, items) {
		var byCode = {};
		items.forEach(function (i) { byCode[i.item_code] = i; });
		$$(".wup-product", container).forEach(function (card) {
			var code = card.getAttribute("data-code"), input = $("input", card);
			$("[data-dec]", card).addEventListener("click", function () { input.value = Math.max(0, (parseFloat(input.value) || 0) - 1); });
			$("[data-inc]", card).addEventListener("click", function () { input.value = (parseFloat(input.value) || 0) + 1; });
			$("[data-add]", card).addEventListener("click", function () {
				var q = parseFloat(input.value);
				if (!(q > 0)) { toast("Enter a quantity.", "error"); return; }
				addToCart(byCode[code], q);
			});
			$("[data-fav]", card).addEventListener("click", function () {
				var favs = store.get("fav", []);
				var i = favs.indexOf(code);
				if (i >= 0) favs.splice(i, 1); else favs.push(code);
				store.set("fav", favs);
				this.classList.toggle("on", i < 0);
			});
		});
	}
	function viewCatalog(el, token) {
		if (!hasNav("catalog")) { el.innerHTML = errorBox({ message: "Online ordering is not available.", status: 403 }); return; }
		var st = { tab: params().get("tab") || "all", search: params().get("q") || "", group: params().get("group") || "", start: 0, items: [] };
		el.innerHTML = pageHead("Products", [{ label: "Dashboard", href: link("") }, { label: "Products" }], '<a class="wup-btn primary" href="' + link("cart") + '">' + icon("cart") + 'Cart (<span id="cat-cart-n">' + cartCount() + "</span>)</a>") +
			'<div class="wup-tabs"><button data-tab="all">All products</button><button data-tab="fav">' + icon("star") + ' Favourites</button><button data-tab="recent">Ordered before</button></div>' +
			'<div class="wup-toolbar wup-card" style="margin-bottom:16px;border-bottom:1px solid var(--wup-border)"><div class="wup-search-box">' + icon("search") + '<input class="wup-input" id="cat-q" type="search" placeholder="Search by name or code" value="' + esc(st.search) + '"></div><select class="wup-select" id="cat-group"><option value="">All categories</option></select></div>' +
			'<div id="cat-grid">' + skeleton() + '</div><div style="text-align:center;margin-top:18px"><button class="wup-btn wup-hidden" id="cat-more">Show more</button></div>';
		$$("[data-tab]", el).forEach(function (b) {
			b.classList.toggle("active", b.getAttribute("data-tab") === st.tab);
			b.addEventListener("click", function () {
				st.tab = this.getAttribute("data-tab");
				$$("[data-tab]", el).forEach(function (x) { x.classList.toggle("active", x === b); });
				history.replaceState({}, "", link("catalog") + "?tab=" + st.tab);
				load(true);
			});
		});
		api("catalog_groups").then(function (groups) {
			var sel = $("#cat-group");
			if (!sel) return;
			groups.forEach(function (g) { sel.insertAdjacentHTML("beforeend", '<option value="' + esc(g) + '">' + esc(g) + "</option>"); });
			sel.value = st.group;
		}).catch(function () {});
		function paint(more) {
			var favs = store.get("fav", []);
			var grid = $("#cat-grid");
			if (!st.items.length) { grid.innerHTML = '<div class="wup-card">' + empty(st.tab === "fav" ? "Tap the star on a product to save it here." : "No products found.", "box") + "</div>"; return; }
			grid.innerHTML = '<div class="wup-products">' + st.items.map(function (i) { return productCard(i, favs); }).join("") + "</div>";
			bindProducts(grid, st.items);
			$("#cat-more").classList.toggle("wup-hidden", !more);
		}
		function load(reset) {
			if (reset) { st.start = 0; st.items = []; $("#cat-grid").innerHTML = skeleton(); }
			var req;
			if (st.tab === "recent") req = api("recent_items").then(function (items) { return { items: items, total: items.length }; });
			else if (st.tab === "fav") {
				var favs = store.get("fav", []);
				req = favs.length ? api("cart_items", { codes: favs }).then(function (items) { return { items: items, total: items.length }; }) : Promise.resolve({ items: [], total: 0 });
			} else req = api("get_catalog", { search: st.search, item_group: st.group, start: st.start, page_length: 24 });
			req.then(function (d) {
				if (stale(token)) return;
				st.items = st.items.concat(d.items);
				st.start = st.items.length;
				paint(st.tab === "all" && st.items.length < d.total);
			}).catch(function (e) { if (!stale(token)) $("#cat-grid").innerHTML = errorBox(e); });
		}
		$("#cat-q").addEventListener("input", debounce(function () { st.search = this.value.trim(); st.tab = "all"; $$("[data-tab]", el).forEach(function (x) { x.classList.toggle("active", x.getAttribute("data-tab") === "all"); }); load(true); }, 350));
		$("#cat-group").addEventListener("change", function () { st.group = this.value; st.tab = "all"; load(true); });
		$("#cat-more").addEventListener("click", function () { load(false); });
		load(true);
		var n = $("#cat-cart-n");
		var obs = setInterval(function () { if (!document.body.contains(n)) return clearInterval(obs); n.textContent = cartCount(); }, 800);
	}

	function viewCart(el, token) {
		if (!hasNav("catalog")) { el.innerHTML = errorBox({ message: "Online ordering is not available.", status: 403 }); return; }
		var cart = cartGet();
		var codes = Object.keys(cart);
		el.innerHTML = pageHead("Your cart", [{ label: "Products", href: link("catalog") }, { label: "Cart" }]) + '<div id="cart-body">' + skeleton() + "</div>";
		if (!codes.length) {
			$("#cart-body").innerHTML = '<div class="wup-card">' + empty("Your cart is empty.", "cart") + '<div style="text-align:center;padding-bottom:24px"><a class="wup-btn primary" href="' + link("catalog") + '">Browse products</a></div></div>';
			return;
		}
		return Promise.all([api("cart_items", { codes: codes }), api("checkout_info")]).then(function (res) {
			if (stale(token)) return;
			var fresh = {}, items = res[0], info = res[1];
			items.forEach(function (i) { fresh[i.item_code] = i; });
			// keep only items still available, with today's prices
			var c = cartGet(), removed = [];
			Object.keys(c).forEach(function (code) {
				if (!fresh[code]) { removed.push(c[code].item_name || code); delete c[code]; return; }
				var f = fresh[code];
				c[code].price = f.price; c[code].price_text = f.price_text; c[code].currency = f.currency; c[code].item_name = f.item_name; c[code].image = f.image; c[code].uom = f.uom;
			});
			cartSet(c);
			if (removed.length) toast("No longer available and removed: " + removed.join(", "), "error");
			paintCart(info);
		});
		function paintCart(info) {
			var c = cartGet(), codes2 = Object.keys(c);
			if (!codes2.length) { render(); return; }
			var currencies = {}, total = 0, allPriced = true;
			codes2.forEach(function (k) { var l = c[k]; if (l.price === null || l.price === undefined) allPriced = false; else { total += l.price * l.qty; currencies[l.currency || ""] = 1; } });
			var cur = Object.keys(currencies);
			var showTotal = info.show_prices && allPriced && cur.length === 1;
			var lines = codes2.map(function (k) {
				var l = c[k];
				return '<div class="wup-cart-line" data-code="' + esc(k) + '"><div class="wup-thumb">' + (l.image ? '<img src="' + esc(l.image) + '" alt="">' : esc(initials(l.item_name))) + '</div><div><b>' + esc(l.item_name) + '</b><div class="wup-small wup-muted">' + esc(k) + (info.show_prices ? " · " + esc(l.price_text || "") : "") + "</div></div>" +
					'<div class="wup-qty"><button type="button" data-dec>−</button><input type="number" min="0" step="any" value="' + esc(l.qty) + '"><button type="button" data-inc>+</button></div>' +
					'<div class="amt wup-num"><b>' + (info.show_prices && l.price !== null && l.price !== undefined ? esc(money(l.price * l.qty, l.currency)) : "") + "</b></div>" +
					'<button class="wup-btn ghost icon-only" data-remove aria-label="Remove">' + icon("trash") + "</button></div>";
			}).join("");
			var addr = info.addresses.length
				? info.addresses.map(function (a, i) {
					return '<label class="wup-address ' + (i === 0 ? "active" : "") + '"><input type="radio" name="addr" value="' + esc(a.name) + '" ' + (i === 0 ? "checked" : "") + "><b>" + esc(a.title) + "</b> " + (a.type ? '<span class="wup-muted wup-small">' + esc(a.type) + "</span>" : "") + '<div class="wup-small wup-muted wup-pre">' + esc(a.text) + "</div></label>";
				}).join("")
				: '<div class="wup-muted wup-small">We will deliver to your usual address.</div>';
			$("#cart-body").innerHTML =
				'<div class="wup-doc-layout"><div class="wup-card"><div class="wup-card-head"><h3>' + codes2.length + " item" + (codes2.length > 1 ? "s" : "") + '</h3><a class="wup-small" href="' + link("catalog") + '">Continue shopping</a></div>' + lines +
				(showTotal ? '<div class="wup-between" style="padding:14px 18px"><span class="wup-muted">Estimated total (before tax)</span><b style="font-size:18px">' + esc(money(total, cur[0])) + "</b></div>" : "") +
				'<div class="wup-small wup-muted" style="padding:0 18px 14px">Final prices, discounts and taxes are confirmed by our team when your order is reviewed.</div></div>' +
				'<div class="wup-card"><div class="wup-card-head"><h3>Delivery</h3></div><div class="wup-card-body"><div class="wup-field"><label class="wup-label">Deliver to</label>' + addr + "</div>" +
				'<div class="wup-field"><label class="wup-label">Required by' + (info.require_delivery_date ? " *" : "") + '</label><input class="wup-input" type="date" id="co-date" min="' + esc(info.min_delivery_date) + '" value="' + esc(info.min_delivery_date) + '"></div>' +
				'<div class="wup-field"><label class="wup-label">Your order reference (optional)</label><input class="wup-input" id="co-po" maxlength="140"></div>' +
				(info.allow_remarks ? '<div class="wup-field"><label class="wup-label">Remarks / delivery instructions</label><textarea class="wup-textarea" id="co-remarks" maxlength="2000"></textarea></div>' : "") +
				'<button class="wup-btn primary" style="width:100%;padding:11px" id="co-place">' + icon("check") + "Place order</button></div></div></div>";
			$$(".wup-cart-line").forEach(function (line) {
				var code = line.getAttribute("data-code"), input = $("input", line);
				function setQty(q) {
					var cc = cartGet();
					if (q <= 0) delete cc[code]; else cc[code].qty = q;
					cartSet(cc);
					paintCart(info);
				}
				$("[data-dec]", line).addEventListener("click", function () { setQty((parseFloat(input.value) || 0) - 1); });
				$("[data-inc]", line).addEventListener("click", function () { setQty((parseFloat(input.value) || 0) + 1); });
				input.addEventListener("change", function () { setQty(parseFloat(input.value) || 0); });
				$("[data-remove]", line).addEventListener("click", function () { setQty(0); });
			});
			$$(".wup-address input").forEach(function (r) {
				r.addEventListener("change", function () { $$(".wup-address").forEach(function (l) { l.classList.toggle("active", $("input", l).checked); }); });
			});
			$("#co-place").addEventListener("click", function () {
				var btn = this, cc = cartGet();
				var items2 = Object.keys(cc).map(function (k) { return { item_code: k, qty: cc[k].qty }; });
				var date = $("#co-date").value;
				if (info.require_delivery_date && !date) { toast("Please choose the required delivery date.", "error"); return; }
				var addrEl = $(".wup-address input:checked");
				busy(btn, true);
				api("place_order", { items: items2, delivery_date: date, address: addrEl ? addrEl.value : "", po_no: $("#co-po").value.trim(), remarks: $("#co-remarks") ? $("#co-remarks").value.trim() : "" }, { post: true })
					.then(function (r) {
						cartSet({});
						el.innerHTML = '<div class="wup-card wup-success"><div class="wup-success-ico">' + icon("check") + '</div><h1 style="font-size:24px">Thank you! Your order has been received.</h1><p class="wup-muted">Order number <b>' + esc(r.name) + "</b>" + (r.grand_total ? " · " + esc(r.grand_total) : "") + '</p><p class="wup-muted">Our team will review it and confirm shortly. You will get a notification when it is approved.</p><div class="wup-row" style="justify-content:center;margin-top:18px"><a class="wup-btn primary" href="' + docLink(r.slug, r.name) + '">View order</a><a class="wup-btn" href="' + link("catalog") + '">Continue shopping</a></div></div>';
						refreshCounters();
					})
					.catch(function (e) { busy(btn, false); showError(e); });
			});
		}
	}

	// ================================================================== ledger
	function viewLedger(el, token) {
		if (!hasNav("ledger")) { el.innerHTML = errorBox({ message: "The account statement is not available.", status: 403 }); return; }
		var p = params();
		var st = { company: p.get("company") || "", from_date: p.get("from") || "", to_date: p.get("to") || "", voucher_type: p.get("type") || "", search: "" };
		el.innerHTML = pageHead("Account statement", [{ label: "Dashboard", href: link("") }, { label: "Account statement" }], '<span id="led-dl"></span>') + '<div id="led-body">' + skeleton("cards") + "</div>";
		function load() {
			api("get_ledger", asParty(st)).then(function (d) {
				if (stale(token)) return;
				st.company = d.company; st.from_date = d.from_date; st.to_date = d.to_date;
				history.replaceState({}, "", link("ledger") + "?" + qs({ company: d.companies.length > 1 ? d.company : "", from: d.from_date, to: d.to_date, type: st.voucher_type }));
				$("#led-dl").innerHTML = d.can_download
					? '<a class="wup-btn" href="' + esc(fileUrl("statement", asParty({ company: d.company, from_date: d.from_date, to_date: d.to_date, file_format: "PDF" }))) + '">' + icon("download") + 'PDF</a><a class="wup-btn" href="' + esc(fileUrl("statement", asParty({ company: d.company, from_date: d.from_date, to_date: d.to_date, file_format: "Excel" }))) + '">' + icon("download") + "Excel</a>"
					: "";
				var rows = d.rows.map(function (r) {
					var no = r.slug ? '<a href="' + docLink(r.slug, r.voucher_no) + '">' + esc(r.voucher_no) + "</a>" : esc(r.voucher_no);
					return '<tr><td data-label="Date" class="wup-nowrap">' + esc(r.date) + '</td><td data-label="Type">' + esc(r.voucher_type) + '</td><td data-label="Number">' + no + (r.remarks ? '<div class="wup-small wup-muted">' + esc(r.remarks) + "</div>" : "") + '</td><td data-label="Debit" class="num">' + esc(r.debit) + '</td><td data-label="Credit" class="num">' + esc(r.credit) + '</td><td data-label="Balance" class="num"><b>' + esc(r.balance) + "</b></td></tr>";
				}).join("");
				$("#led-body").innerHTML =
					'<div class="wup-card" style="margin-bottom:16px"><div class="wup-toolbar" style="border-bottom:0">' +
					(d.companies.length > 1 ? '<select class="wup-select" id="led-company">' + d.companies.map(function (c) { return '<option ' + (c === d.company ? "selected" : "") + ">" + esc(c) + "</option>"; }).join("") + "</select>" : "") +
					'<label class="wup-row wup-small">From <input class="wup-input" type="date" id="led-from" value="' + esc(d.from_date) + '"></label><label class="wup-row wup-small">To <input class="wup-input" type="date" id="led-to" value="' + esc(d.to_date) + '"></label>' +
					'<select class="wup-select" id="led-type"><option value="">All transactions</option>' + d.voucher_types.map(function (v) { return '<option value="' + esc(v.value) + '" ' + (v.value === st.voucher_type ? "selected" : "") + ">" + esc(v.label) + "</option>"; }).join("") + "</select>" +
					'<div class="wup-search-box">' + icon("search") + '<input class="wup-input" id="led-q" type="search" placeholder="Voucher number" value="' + esc(st.search) + '"></div>' +
					'<div class="wup-row"><button class="wup-btn sm" data-range="month">This month</button><button class="wup-btn sm" data-range="quarter">3 months</button><button class="wup-btn sm" data-range="year">12 months</button></div></div></div>' +
					'<div class="wup-ledger-sum"><div><span class="wup-muted wup-small">Opening balance</span><b>' + esc(d.opening) + '</b></div><div><span class="wup-muted wup-small">Total debit</span><b>' + esc(d.total_debit) + '</b></div><div><span class="wup-muted wup-small">Total credit</span><b>' + esc(d.total_credit) + '</b></div><div><span class="wup-muted wup-small">Closing balance</span><b>' + esc(d.closing) + "</b></div></div>" +
					'<div class="wup-card"><div class="wup-table-wrap"><table class="wup-table responsive"><thead><tr><th>Date</th><th>Type</th><th>Number</th><th class="num">Debit</th><th class="num">Credit</th><th class="num">Balance</th></tr></thead><tbody>' +
					'<tr class="opening"><td colspan="5">Opening balance</td><td class="num">' + esc(d.opening) + "</td></tr>" + (rows || '<tr><td colspan="6">' + empty("No transactions in this period.", "book") + "</td></tr>") +
					'<tr class="closing"><td colspan="3">Closing balance</td><td class="num">' + esc(d.total_debit) + '</td><td class="num">' + esc(d.total_credit) + '</td><td class="num">' + esc(d.closing) + "</td></tr></tbody></table></div></div>" +
					'<p class="wup-muted wup-small" style="margin-top:10px">Dr = amount you owe us · Cr = amount in your favour. Amounts in ' + esc(d.currency) + ".</p>";
				var co = $("#led-company");
				if (co) co.addEventListener("change", function () { st.company = this.value; load(); });
				$("#led-from").addEventListener("change", function () { st.from_date = this.value; load(); });
				$("#led-to").addEventListener("change", function () { st.to_date = this.value; load(); });
				$("#led-type").addEventListener("change", function () { st.voucher_type = this.value; load(); });
				$("#led-q").addEventListener("input", debounce(function () { st.search = this.value.trim(); load(); }, 400));
				$$("[data-range]").forEach(function (b) {
					b.addEventListener("click", function () {
						var r = this.getAttribute("data-range"), d2 = new Date();
						st.to_date = todayISO();
						if (r === "month") st.from_date = d2.getFullYear() + "-" + String(d2.getMonth() + 1).padStart(2, "0") + "-01";
						else st.from_date = todayISO(r === "quarter" ? -90 : -365);
						load();
					});
				});
			}).catch(function (e) { if (!stale(token)) $("#led-body").innerHTML = errorBox(e); });
		}
		load();
	}

	// ================================================================== notifications
	function viewNotifications(el, token) {
		el.innerHTML = pageHead("Notifications", [{ label: "Dashboard", href: link("") }, { label: "Notifications" }], '<button class="wup-btn" id="n-all">' + icon("check") + "Mark all as read</button>") + '<div class="wup-card" id="n-body">' + skeleton() + "</div>";
		function load() {
			api("get_notifications").then(function (d) {
				if (stale(token)) return;
				S.counters.notifications = d.unread;
				paintCounters();
				$("#n-body").innerHTML = d.rows.length
					? '<div class="wup-notes">' + d.rows.map(function (n) {
						return '<a href="' + esc(n.link) + '" data-id="' + esc(n.id) + '" class="' + (n.read ? "" : "unread") + '"><span class="dot"></span><div class="wup-grow"><div><b>' + esc(n.subject) + "</b></div>" + (n.message ? '<div class="wup-muted wup-small wup-pre">' + esc(n.message) + "</div>" : "") + '</div><div class="wup-small wup-muted wup-nowrap">' + esc(n.when) + "</div></a>";
					}).join("") + "</div>"
					: empty("You are all caught up.", "bell");
				$$("#n-body a[data-id]").forEach(function (a) {
					a.addEventListener("click", function () {
						if (a.classList.contains("unread")) api("mark_notifications", { names: [a.getAttribute("data-id")] }, { post: true }).then(refreshCounters).catch(function () {});
					});
				});
			});
		}
		$("#n-all").addEventListener("click", function () {
			api("mark_notifications", { all: 1 }, { post: true }).then(function () { load(); refreshCounters(); }).catch(showError);
		});
		load();
	}

	// ================================================================== profile
	function viewProfile(el, token) {
		el.innerHTML = skeleton();
		return api("get_profile", asParty()).then(function (d) {
			if (stale(token)) return;
			var a = d.account, me = d.me, c = me.contact || {};
			var accRows = [["Account name", a.name], ["Account code", a.code], ["Group", a.group], ["Tax ID", a.tax_id], ["Email", a.email], ["Mobile", a.mobile], ["Status", a.status]].filter(function (r) { return r[1]; });
			el.innerHTML = pageHead("My account", [{ label: "Dashboard", href: link("") }, { label: "My account" }]) +
				'<div class="wup-grid wup-grid-2">' +
				'<div class="wup-card"><div class="wup-card-head"><h3>' + esc(d.mode === "Customer" ? "Customer account" : "Supplier account") + '</h3><span class="wup-badge green">' + esc(a.status) + '</span></div><div class="wup-card-body"><div class="wup-fields">' +
				accRows.map(function (r) { return '<div><div class="k">' + esc(r[0]) + '</div><div class="v">' + esc(r[1]) + "</div></div>"; }).join("") + '</div><p class="wup-muted wup-small" style="margin-top:14px">To change account details, please send us a message.</p></div></div>' +
				'<div class="wup-card"><div class="wup-card-head"><h3>My details</h3><span class="wup-muted wup-small">' + esc(me.role) + '</span></div><div class="wup-card-body">' +
				(me.can_edit_contact
					? '<form id="pf-contact"><div class="wup-form-grid"><div class="wup-field"><label class="wup-label">First name</label><input class="wup-input" name="first_name" value="' + esc(c.first_name) + '"></div><div class="wup-field"><label class="wup-label">Last name</label><input class="wup-input" name="last_name" value="' + esc(c.last_name) + '"></div><div class="wup-field"><label class="wup-label">Mobile</label><input class="wup-input" name="mobile_no" value="' + esc(c.mobile_no) + '"></div><div class="wup-field"><label class="wup-label">Phone</label><input class="wup-input" name="phone" value="' + esc(c.phone) + '"></div></div><div class="wup-between"><span class="wup-muted wup-small">' + icon("mail", "wup-small") + " " + esc(me.email) + '</span><button class="wup-btn primary" type="submit">Save</button></div></form>'
					: '<div class="wup-fields"><div><div class="k">Name</div><div class="v">' + esc(me.full_name) + '</div></div><div><div class="k">Email</div><div class="v">' + esc(me.email) + "</div></div></div>") +
				"</div></div>" +
				'<div class="wup-card"><div class="wup-card-head"><h3>Change password</h3>' + icon("lock") + '</div><div class="wup-card-body"><form id="pf-pass"><div class="wup-field"><label class="wup-label">Current password</label><input class="wup-input" type="password" name="old" autocomplete="current-password" required></div><div class="wup-form-grid"><div class="wup-field"><label class="wup-label">New password</label><input class="wup-input" type="password" name="new1" autocomplete="new-password" minlength="8" required></div><div class="wup-field"><label class="wup-label">Repeat new password</label><input class="wup-input" type="password" name="new2" autocomplete="new-password" required></div></div><button class="wup-btn primary" type="submit">Update password</button></form></div></div>' +
				'<div class="wup-card"><div class="wup-card-head"><h3>People with access</h3>' + icon("team") + "</div>" +
				(d.team.length ? '<div class="wup-mini-list">' + d.team.map(function (t) { return '<div style="display:flex;gap:10px;align-items:center;padding:11px 20px;border-bottom:1px solid var(--wup-border)"><span class="wup-avatar">' + esc(initials(t.name)) + '</span><div class="wup-grow"><b>' + esc(t.name) + (t.you ? ' <span class="wup-muted">(you)</span>' : "") + '</b><div class="wup-small wup-muted">' + esc(t.email) + '</div></div><span class="wup-badge plain">' + esc(t.role) + "</span></div>"; }).join("") + "</div>" : empty("Only you")) +
				'<p class="wup-muted wup-small" style="padding:0 20px 14px">To add or remove people, please send us a message.</p></div>' +
				'<div class="wup-card"><div class="wup-card-head"><h3>Addresses</h3>' + icon("pin") + "</div>" +
				(d.addresses.length ? d.addresses.map(function (ad) { return '<div style="padding:12px 20px;border-bottom:1px solid var(--wup-border)"><b>' + esc(ad.title) + "</b> " + (ad.type ? '<span class="wup-badge plain">' + esc(ad.type) + "</span>" : "") + '<div class="wup-muted wup-small wup-pre">' + esc(ad.text) + "</div></div>"; }).join("") : empty("No addresses on file", "pin")) + "</div>" +
				'<div class="wup-card wup-card-pad"><h3 style="margin-bottom:8px">Help & support</h3><p class="wup-muted">Questions about an order, invoice or delivery? Send us a message from the document, or contact us:</p><div class="wup-row">' +
				(d.support.email ? '<a class="wup-btn" href="mailto:' + esc(d.support.email) + '">' + icon("mail") + esc(d.support.email) + "</a>" : "") +
				(d.support.phone ? '<a class="wup-btn" href="tel:' + esc(d.support.phone) + '">' + icon("phone") + esc(d.support.phone) + "</a>" : "") +
				(hasNav("messages") ? '<a class="wup-btn primary" href="' + link("messages/general") + '">' + icon("chat") + "Message us</a>" : "") + "</div></div></div>";
			var cf = $("#pf-contact");
			if (cf) cf.addEventListener("submit", function (e) {
				e.preventDefault();
				var fd = new FormData(cf), btn = $("button[type=submit]", cf);
				busy(btn, true);
				api("update_contact", { first_name: fd.get("first_name"), last_name: fd.get("last_name"), mobile_no: fd.get("mobile_no"), phone: fd.get("phone") }, { post: true })
					.then(function () { busy(btn, false); toast("Your details were saved.", "ok"); })
					.catch(function (err) { busy(btn, false); showError(err); });
			});
			$("#pf-pass").addEventListener("submit", function (e) {
				e.preventDefault();
				var f = this, fd = new FormData(f), btn = $("button[type=submit]", f);
				if (fd.get("new1") !== fd.get("new2")) { toast("The new passwords do not match.", "error"); return; }
				busy(btn, true);
				api("change_password", { old_password: fd.get("old"), new_password: fd.get("new1") }, { post: true })
					.then(function () { busy(btn, false); f.reset(); toast("Your password was changed.", "ok"); })
					.catch(function (err) { busy(btn, false); showError(err); });
			});
		});
	}

	// ================================================================== search page
	function viewSearch(el, token) {
		var q = params().get("q") || "";
		el.innerHTML = pageHead('Search results for "' + q + '"', [{ label: "Dashboard", href: link("") }, { label: "Search" }]) + '<div class="wup-card" id="s-body">' + skeleton() + "</div>";
		if (q.length < 2) { $("#s-body").innerHTML = empty("Type at least 2 characters.", "search"); return; }
		return api("search", asParty({ q: q })).then(function (rows) {
			if (stale(token)) return;
			$("#s-body").innerHTML = rows.length ? '<div class="wup-search-results" style="position:static;box-shadow:none;border:0;max-height:none">' + rows.map(resultLink).join("") + "</div>" : empty("Nothing found.", "search");
		});
	}

	// ================================================================== start
	if (B.favicon) {
		var l = document.querySelector("link[rel=icon]");
		if (!l) { l = document.createElement("link"); l.rel = "icon"; document.head.appendChild(l); l.href = B.favicon; }
	}
	render();
})();
