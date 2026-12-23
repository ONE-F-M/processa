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
vi.mock("@/utils/cardRegistry", () => ({ prosAllyCardRegistry: {} }));
vi.mock("@/composables/ProsAlly/useProsAllyCards", () => ({
	CARD_HOST: Symbol("host"),
	useProsAllyCards: () => ({ host: {}, onCardAction: () => {} }),
}));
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
const ProsAllyPanel = (await import("../../src/components/ProsAlly/ProsAllyPanel/ProsAllyPanel.vue")).default;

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
	{ name: "T1", title: "New chat", first_message: "Draw the onboarding steps", started: "2026-12-20 10:00:00", last_activity: "2026-12-21 10:00:00" },
	{ name: "T2", title: "Add an approval step", first_message: "", started: "2026-12-19 10:00:00", last_activity: "2026-12-19 11:00:00" },
];
const LIST = "/api/method/processa.api.prosally_chat.list_threads";
const RESUME = "/api/method/processa.api.prosally_chat.resume_conversation";

async function mount(props = { processName: "Onboarding", diagramName: "Onboarding - v1" }) {
	const root = { children: [] };
	createApp(ProsAllyPanel, props).mount(root);
	await flush();
	const historyButton = () => find(root, (n) => n.props?.title === "Show past chats" || n.props?.title === "Hide past chats")[0];
	const closeButton = () => find(root, (n) => n.props?.class === "pa-close")[0];
	const aside = () => find(root, (n) => n.tag === "aside")[0];
	const threadButtons = () => find(root, (n) => n.tag === "button" && n.props?.type === "button");
	const listCalls = () => request.mock.calls.filter(([call]) => call.url === LIST);
	return { root, historyButton, closeButton, aside, threadButtons, listCalls };
}

describe("ProsAllyPanel past chats", () => {
	beforeEach(() => {
		vi.stubGlobal("window", {});
		request.mockReset();
		request.mockImplementation(async ({ url }) => (url === RESUME ? { conversation: "T1" } : ROWS));
		globalThis.__panel = undefined;
	});

	afterEach(() => vi.unstubAllGlobals());

	it("reopens the newest thread as before, with the past chats closed and not asked for", async () => {
		const view = await mount();
		expect(globalThis.__panel.props.conversation).toBe("T1");
		expect(view.aside()).toBeUndefined();
		expect(view.historyButton()).toBeTruthy();
		expect(view.closeButton()).toBeTruthy();
		expect(view.listCalls()).toHaveLength(0);
	});

	it("shows the past chats of this diagram when History is pressed, and hides them again", async () => {
		const view = await mount();
		view.historyButton().props.onClick();
		await flush();
		expect(view.listCalls()[0][0].params).toMatchObject({ process: "Onboarding", diagram: "Onboarding - v1" });
		expect(view.aside()).toBeTruthy();
		expect(view.threadButtons()).toHaveLength(2);

		view.historyButton().props.onClick();
		await flush();
		expect(view.aside()).toBeUndefined();
	});

	it("reopens a picked thread and starts a new one from the pen", async () => {
		const view = await mount();
		view.historyButton().props.onClick();
		await flush();
		view.threadButtons()[1].props.onClick();
		await flush();
		expect(globalThis.__panel.props.conversation).toBe("T2");
		expect(globalThis.__panel.mounts).toBe(2);

		find(view.root, (n) => n.props?.title === "New chat")[0].props.onClick();
		await flush();
		expect(globalThis.__panel.props.conversation).toBe("");
		expect(globalThis.__panel.mounts).toBe(3);
	});

	it("holds thread switching while ProsAlly is answering", async () => {
		const view = await mount();
		view.historyButton().props.onClick();
		await flush();
		globalThis.__panel.attrs.onTurnSent();
		await flush();
		expect(view.threadButtons().every((b) => b.props.disabled)).toBe(true);
		view.threadButtons()[1].props.onClick();
		await flush();
		expect(globalThis.__panel.mounts).toBe(1);

		globalThis.__panel.attrs.onTurnComplete();
		await flush();
		view.threadButtons()[1].props.onClick();
		await flush();
		expect(globalThis.__panel.props.conversation).toBe("T2");
	});

	it("keeps the panel mounted when its first turn names the new thread", async () => {
		request.mockImplementation(async ({ url }) => (url === RESUME ? { conversation: "" } : []));
		await mount();
		expect(globalThis.__panel.props.conversation).toBe("");
		globalThis.__panel.attrs.onConversation("NEW1");
		await flush();
		expect(globalThis.__panel.mounts).toBe(1);
		expect(globalThis.__panel.props.conversation).toBe("NEW1");
	});

	it("offers no history without a diagram, and opens on an empty chat", async () => {
		const view = await mount({ processName: "Onboarding", diagramName: "" });
		expect(view.historyButton()).toBeUndefined();
		expect(globalThis.__panel.props.conversation).toBe("");
	});

	it("still sends the diagram and the confirmed action with each turn", async () => {
		await mount();
		expect(globalThis.__panel.attrs.context).toEqual({
			process_name: "Onboarding",
			diagram_name: "Onboarding - v1",
			confirmed_action: "",
		});
	});
});
