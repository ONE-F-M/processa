import { test } from "vitest";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = readFileSync(new URL("../../../processa/public/js/one_ai_loader.js", import.meta.url), "utf8");

// Frappe's own rule for a path's type (frappe/public/js/frappe/assets.js, extn): it reads what follows the last "?".
const frappeExtn = (src) => {
	if (src.indexOf("?") != -1) src = src.split("?").slice(-1)[0];
	return src.split(".").slice(-1)[0];
};

function desk({ version = "1765300000" } = {}) {
	const added = [];
	const alerts = [];
	const window = {};
	const document = {
		createElement: (tag) => ({ tag }),
		head: { append: (...els) => added.push(...els) },
	};
	const frappe = {
		boot: { one_ai_asset_version: version },
		msgprint: (text) => alerts.push(text),
		require: () => {
			throw new Error("the loader must not use frappe.require");
		},
	};
	new Function("window", "document", "frappe", "__", source)(window, document, frappe, (s) => s);
	return { window, added, alerts };
}

const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

test("the first call adds the stylesheet and the script, both versioned", () => {
	const { window, added } = desk();
	window.oneAI.openAgentChat({});

	const [css, script] = added;
	assert.equal(css.rel, "stylesheet");
	assert.equal(css.href, "/assets/processa/one_ai/one-ai.css?v=1765300000");
	assert.equal(script.src, "/assets/processa/one_ai/one-ai.iife.js?v=1765300000");
});

test("the loader does not go through frappe.require, which cannot evaluate a versioned path", () => {
	assert.equal(frappeExtn("/assets/processa/one_ai/one-ai.iife.js?v=1765300000"), "v=1765300000", "frappe's rule changed: recheck the loader's comment");
	assert.doesNotThrow(() => desk().window.oneAI.openAgentChat({}));
});

test("a second click while the bundle loads does not add it again", () => {
	const { window, added } = desk();
	window.oneAI.openAgentChat({});
	window.oneAI.openAgentChat({});
	assert.equal(added.length, 2);
});

test("when the script has loaded, the real implementation is called with the same options", async () => {
	const { window, added } = desk();
	const opts = { agent: "TA Chat Allowed" };
	window.oneAI.openAgentChat(opts);
	const calls = [];
	window.oneAI.openAgentChat = (o) => calls.push(o); // what the bundle does: it replaces the stub
	added[1].onload();
	await tick();

	assert.deepEqual(calls, [opts]);
});

test("a script that fails to load says so, and the next click tries again", async () => {
	const { window, added, alerts } = desk();
	window.oneAI.openAgentChat({});
	added[1].onerror();
	await tick();
	assert.equal(alerts.length, 1);

	window.oneAI.openAgentChat({});
	assert.equal(added.length, 4, "the retry did not add the files again");
});

test("with no version the paths carry no query", () => {
	const { window, added } = desk({ version: "" });
	window.oneAI.openAgentChat({});
	assert.equal(added[1].src, "/assets/processa/one_ai/one-ai.iife.js");
});

test("a loader that already has openAgentChat is left alone", () => {
	const window = { oneAI: { openAgentChat: () => "real" } };
	new Function("window", "document", "frappe", "__", source)(window, {}, {}, (s) => s);
	assert.equal(window.oneAI.openAgentChat(), "real");
});
