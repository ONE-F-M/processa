import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("frappe-ui", () => ({ frappeRequest: vi.fn(), Button: { render: () => null } }));
vi.mock("@iconify/vue", () => ({ Icon: { render: () => null } }));
vi.mock("@/components/Chat/AgentChatPanel/AgentChatPanel.vue", () => ({
	default: {
		setup(_, { attrs }) {
			globalThis.__chatAttrs = attrs;
			return () => null;
		},
	},
}));
vi.mock("@/utils/cardRegistry", () => ({ cardRegistry: {} }));
vi.mock("@/components/Docu/DocuFormCanvas/DocuFormCanvas.vue", () => ({
	default: { render: () => null },
}));
vi.mock("@/components/Docu/DocuSettingsView/DocuSettingsView.vue", () => ({
	default: { render: () => null },
}));
vi.mock("@/components/Docu/DocuPropertiesPanel/DocuPropertiesPanel.vue", () => ({
	default: { render: () => null },
}));
vi.mock("@/components/Docu/DocuChangesPreview/DocuChangesPreview.vue", () => ({
	default: { render: () => null },
}));
vi.mock("@/components/Docu/DocuRename/DocuRename.vue", () => ({
	default: { render: () => null },
}));
vi.mock("@/components/Docu/DocuApplyBar/DocuApplyBar.vue", async () => {
	const { useDocu } = await import("@/composables/Docu/useDocu");
	return {
		default: {
			setup() {
				globalThis.__docuState = useDocu();
				return () => null;
			},
		},
	};
});

const { createRenderer, h, ref } = await import("vue");
const { frappeRequest } = await import("frappe-ui");
const DocuCanvas = (await import("../../src/components/Docu/DocuCanvas/DocuCanvas.vue")).default;

// A renderer that builds plain objects, so the real shell can mount without a DOM.
const { createApp } = createRenderer({
	createElement: (tag) => ({
		tag,
		style: {},
		children: [],
		value: "",
		addEventListener: () => {},
		removeEventListener: () => {},
	}),
	createText: (text) => ({ text }),
	createComment: (text) => ({ comment: text }),
	setText: () => {},
	setElementText: () => {},
	insert: (child, parent) => {
		child.parent = parent;
	},
	remove: () => {},
	parentNode: (node) => node.parent || null,
	nextSibling: () => null,
	querySelector: () => ({ tag: "body", style: {}, children: [] }),
	patchProp: () => {},
});

const API = "/api/method/processa.api.docu.";
const saves = () => frappeRequest.mock.calls.filter(([r]) => r.url === `${API}apply_doctype`);
const flush = async () => {
	for (let i = 0; i < 5; i++) await vi.advanceTimersByTimeAsync(0);
};
const PLATE = [{ fieldtype: "Data", label: "Plate", fieldname: "plate" }];

let listeners;

async function mountCanvas() {
	const app = createApp(DocuCanvas, { doctype: "", open: true });
	app.mount({});
	await flush();
	return { app, state: globalThis.__docuState };
}

beforeEach(() => {
	vi.useFakeTimers();
	listeners = [];
	vi.stubGlobal("window", {
		addEventListener: vi.fn((...args) => listeners.push(["add", ...args])),
		removeEventListener: vi.fn((...args) => listeners.push(["remove", ...args])),
	});
	vi.stubGlobal("document", { body: { classList: { add: vi.fn(), remove: vi.fn() } } });
	frappeRequest.mockReset();
	frappeRequest.mockImplementation(async ({ url }) => {
		if (url.endsWith("can_change_forms")) return true;
		if (url.endsWith("apply_doctype")) return { name: "Vehicle" };
		return [];
	});
});

afterEach(() => {
	vi.useRealTimers();
	vi.unstubAllGlobals();
	globalThis.__docuState = undefined;
	globalThis.__chatAttrs = undefined;
});

describe("DocuCanvas lifecycle", () => {
	it("saves an edit made while the canvas is open", async () => {
		const { state } = await mountCanvas();
		state.dtName.value = "Vehicle";
		state.buildTree(PLATE);
		await flush();
		await vi.advanceTimersByTimeAsync(1500);
		expect(saves()).toHaveLength(1);
	});

	it("saves nothing once the canvas is unmounted", async () => {
		const { app, state } = await mountCanvas();
		app.unmount();
		state.dtName.value = "Vehicle";
		state.buildTree(PLATE);
		await flush();
		await vi.advanceTimersByTimeAsync(5000);
		expect(saves()).toHaveLength(0);
	});

	it("does not save the form it reloaded after a turn, so the save cannot collide with the next request", async () => {
		frappeRequest.mockImplementation(async ({ url }) => {
			if (url.endsWith("can_change_forms")) return true;
			if (url.endsWith("apply_doctype")) return { name: "Vehicle", modified: "t1" };
			if (url.endsWith("get_doctype_schema"))
				return {
					exists: true,
					modified: "t2",
					doctype_ir: { doctype_name: "Vehicle", fields: PLATE },
				};
			return [];
		});
		const { state } = await mountCanvas();
		state.dtName.value = "Vehicle";
		state.buildTree(PLATE);
		await flush();
		await vi.advanceTimersByTimeAsync(1500);
		expect(saves()).toHaveLength(1);

		// DocuThreadChat adds its own listener, so Vue hands the panel both handlers.
		await Promise.all(
			[globalThis.__chatAttrs.onTurnComplete].flat().map((handler) => handler()),
		);
		await flush();
		await vi.advanceTimersByTimeAsync(5000);
		expect(state.baseModified.value).toBe("t2");
		expect(saves()).toHaveLength(1);
	});

	it("takes its shortcuts and page class away when it unmounts", async () => {
		const { app } = await mountCanvas();
		expect(document.body.classList.add).toHaveBeenCalledWith("docu-open");
		app.unmount();
		expect(document.body.classList.remove).toHaveBeenCalledWith("docu-open");
		const keydown = listeners.filter(([, name]) => name === "keydown");
		expect(keydown.map(([kind]) => kind)).toEqual(["add", "remove"]);
	});

	it("saves a child view's pending edit when it closes, and leaves the page class to the form", async () => {
		const app = createApp(DocuCanvas, { doctype: "", open: true, nested: true });
		app.mount({});
		await flush();
		const state = globalThis.__docuState;
		state.dtName.value = "Vehicle Item";
		state.buildTree(PLATE);
		await flush();
		app.unmount();
		expect(document.body.classList.remove).not.toHaveBeenCalled();
	});

	it("re-reads the form after a child view, so old child columns are not saved back", async () => {
		frappeRequest.mockImplementation(async ({ url }) => {
			if (url.endsWith("can_change_forms")) return true;
			if (url.endsWith("apply_doctype")) return { name: "Vehicle", modified: "t1" };
			if (url.endsWith("get_doctype_schema"))
				return {
					exists: true,
					modified: "t1",
					doctype_ir: { doctype_name: "Vehicle", fields: PLATE },
				};
			return [];
		});
		const open = ref(true);
		const opened = vi.fn();
		const app = createApp({
			setup: () => () =>
				h(DocuCanvas, { doctype: "", open: open.value, onOpenDoctype: opened }),
		});
		app.mount({});
		await flush();
		const state = globalThis.__docuState;
		state.dtName.value = "Vehicle";
		state.buildTree([{ ...PLATE[0], child_fields: [{ label: "Old" }] }]);
		await flush();

		await state.openDoctype("Vehicle Item");
		expect(saves()).toHaveLength(1);
		expect(opened).toHaveBeenCalledWith("Vehicle Item");

		open.value = false;
		await flush();
		open.value = true;
		await flush();
		await vi.advanceTimersByTimeAsync(5000);
		expect(saves()).toHaveLength(1);
		expect(JSON.stringify(state.currentIr())).not.toContain("child_fields");
	});
});
