// Copyright (c) 2026, one-fm and contributors
// Lazy loader for the one-ai bundle (WI-001678). Desk-wide but tiny: defines
// window.oneAI.openAgentChat so surfaces like the AI Agent Configuration
// form's Chat button (WI-001996) can open the shared panel on demand; the
// heavy bundle loads only on first use.
(function () {
	window.oneAI = window.oneAI || {};
	if (window.oneAI.openAgentChat) return;

	// The bundle is added as a plain <link> and <script>, not through frappe.require. frappe.require
	// reads a path's type from what follows the last "?" (assets.js extn), so a versioned path
	// "…one-ai.iife.js?v=123" has no handler: the desk throws and stays frozen, and the chat never opens.
	function load() {
		// Versioned exactly as the standalone page versions it. Without this the
		// desk requests the bundle by a bare path, the 12h Cache-Control on
		// /assets applies, and a browser that has ever opened the chat keeps
		// running the old build — the failure mode the page's own
		// _asset_version() docstring was written for.
		const v = (frappe.boot && frappe.boot.one_ai_asset_version) || "";
		const q = v ? "?v=" + encodeURIComponent(v) : "";
		const base = "/assets/processa/one_ai/";
		const css = document.createElement("link");
		css.rel = "stylesheet";
		css.href = base + "one-ai.css" + q;
		const script = document.createElement("script");
		script.src = base + "one-ai.iife.js" + q;
		return new Promise((resolve, reject) => {
			script.onload = resolve;
			script.onerror = () => reject(new Error("one-ai.iife.js did not load"));
			document.head.append(css, script);
		});
	}

	let loading = null;
	window.oneAI.openAgentChat = function (opts) {
		// a second click while the bundle loads waits on the same load, so the bundle is added once
		loading = loading || load();
		loading.then(
			() => {
				// the bundle replaces this stub with the real implementation
				if (window.oneAI.openAgentChat && !window.oneAI.openAgentChat.__stub) {
					window.oneAI.openAgentChat(opts);
				}
			},
			() => {
				loading = null;
				frappe.msgprint(__("The chat could not be loaded. Reload the page and try again."));
			}
		);
	};
	window.oneAI.openAgentChat.__stub = true;
})();
