import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.fn();
vi.mock("frappe-ui", async () => {
	const { h } = await import("vue");
	return {
		frappeRequest: (...args) => request(...args),
		Button: { setup: (_, { slots }) => () => h("button", null, slots.default?.()) },
	};
});
vi.mock("@iconify/vue", () => ({ Icon: { render: () => null } }));
vi.mock("@/components/Chat/AgentChatPanel/AgentChatPanel.vue", async () => {
	const { h } = await import("vue");
	return { default: {
		props: ["conversation"],
		setup(props, { attrs, slots }) {
			globalThis.__panel = { props, attrs, mounts: (globalThis.__panel?.mounts || 0) + 1 };
			return () => h("div", null, slots["header-actions"]?.());
		},
	} };
});

const { createRenderer, nextTick } = await import("vue");
const DocuThreadChat = (await import("../../src/components/Docu/DocuThreadChat/DocuThreadChat.vue")).default;

// A renderer that builds plain objects, so the component can mount without a DOM.
const { createApp } = createRenderer({
	createElement: (tag) => ({ tag, props: {}, children: [] }),
	createText: (text) => ({ text, children: [] }),
	createComment: (text) => ({ comment: text, children: [] }),
	setText: () => {},
	setElementText: () => {},
	insert: (child, parent, anchor) => {
		child.parent = parent;
		const at = anchor ? parent.children.indexOf(anchor) : -1;
		if (at < 0) parent.children.push(child);
		else parent.children.splice(at, 0, child);
	},
	remove: (child) => {
		const siblings = child.parent?.children || [];
		siblings.splice(siblings.indexOf(child), 1);
	},
	parentNode: (node) => node.parent || null,
	nextSibling: (node) => {
		const siblings = node.parent?.children || [];
		return siblings[siblings.indexOf(node) + 1] || null;
	},
	patchProp: (el, key, _, value) => {
		el.props[key] = value;
	},
});

const find = (node, test, out = []) => {
	if (test(node)) out.push(node);
	(node.children || []).forEach((child) => find(child, test, out));
	return out;
};
const flush = async () => {
	for (let i = 0; i < 5; i++) await nextTick();
};
const ROWS = [
	{ name: "T1", title: "New chat", first_message: "Add a status field", started: "2026-12-20 10:00:00", last_activity: "2026-12-21 10:00:00" },
	{ name: "T2", title: "Rename the form", first_message: "", started: "2026-12-19 10:00:00", last_activity: "2026-12-19 11:00:00" },
];

async function mount(context = { doctype: "Vehicle" }) {
	const root = { children: [] };
	createApp(DocuThreadChat, { context }).mount(root);
	await flush();
	const historyButton = () => find(root, (n) => n.props?.title === "Show past chats" || n.props?.title === "Hide past chats")[0];
	const aside = () => find(root, (n) => n.tag === "aside")[0];
	const threadButtons = () => find(root, (n) => n.tag === "button" && n.props?.type === "button");
	return { root, historyButton, aside, threadButtons };
}

describe("DocuThreadChat", () => {
	beforeEach(() => {
		vi.stubGlobal("window", {});
		request.mockReset();
		request.mockResolvedValue(ROWS);
		globalThis.__panel = undefined;
	});

	afterEach(() => vi.unstubAllGlobals());

	it("opens on an empty chat with the past chats closed and not asked for", async () => {
		const view = await mount();
		expect(view.aside()).toBeUndefined();
		expect(view.historyButton()).toBeTruthy();
		expect(request).not.toHaveBeenCalled();
		expect(globalThis.__panel.props.conversation).toBe("");
	});

	it("shows the past chats of this DocType when History is pressed, and hides them again", async () => {
		const view = await mount();
		view.historyButton().props.onClick();
		await flush();
		expect(request.mock.calls[0][0].params.doctype).toBe("Vehicle");
		expect(view.aside()).toBeTruthy();
		expect(view.threadButtons()).toHaveLength(2);

		view.historyButton().props.onClick();
		await flush();
		expect(view.aside()).toBeUndefined();
	});

	it("reopens a picked thread in the panel", async () => {
		const view = await mount();
		view.historyButton().props.onClick();
		await flush();
		view.threadButtons()[1].props.onClick();
		await flush();
		expect(globalThis.__panel.props.conversation).toBe("T2");
		expect(globalThis.__panel.mounts).toBe(2);
	});

	it("holds thread switching while Docu is answering", async () => {
		const view = await mount();
		view.historyButton().props.onClick();
		await flush();
		globalThis.__panel.attrs.onTurnSent();
		await flush();
		expect(view.threadButtons().every((b) => b.props.disabled)).toBe(true);
		view.threadButtons()[0].props.onClick();
		await flush();
		expect(globalThis.__panel.mounts).toBe(1);

		await [globalThis.__panel.attrs.onTurnComplete].flat()[0]();
		await flush();
		view.threadButtons()[0].props.onClick();
		await flush();
		expect(globalThis.__panel.props.conversation).toBe("T1");
	});

	it("keeps the panel mounted when its first turn names the new thread", async () => {
		await mount();
		globalThis.__panel.attrs.onConversation("NEW1");
		await flush();
		expect(globalThis.__panel.mounts).toBe(1);
	});

	it("offers no history for a DocType that has no name yet", async () => {
		const view = await mount({ doctype: "" });
		expect(view.historyButton()).toBeUndefined();
	});

	it("sends the canvas's turn context unchanged", async () => {
		await mount({ doctype: "Vehicle", schema: "x" });
		expect(globalThis.__panel.attrs.context).toEqual({ doctype: "Vehicle", schema: "x" });
	});
});
