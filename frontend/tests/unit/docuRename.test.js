import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { nextTick, ref } from "vue";

vi.mock("frappe-ui", () => ({ frappeRequest: vi.fn() }));
vi.mock("../../src/utils/serverMessage.js", () => ({
	serverMessage: (e) => (e.messages || [e.message]).join(" "),
}));

const { frappeRequest } = await import("frappe-ui");
const { useDocuRename } = await import("../../src/composables/Docu/useDocuRename.js");

const PREVIEW = "/api/method/docu_preview_rename";
const RENAME = "/api/method/docu_rename_doctype";
const OK_PREVIEW = {
	problems: [],
	references: [
		{ label: "Link and Table fields", count: 2 },
		{ label: "Custom Fields", count: 0 },
	],
};

function setup(exists = { exists: true, custom: 1 }) {
	const state = {
		dtName: ref("Old Form"),
		appliedName: ref("Old Form"),
		baseModified: ref("t0"),
		flushAutosave: vi.fn(async () => {}),
		emit: vi.fn(),
	};
	frappeRequest.mockImplementation(async ({ url, params }) => {
		if (url.endsWith("check_doctype_exists")) return exists;
		if (url === PREVIEW)
			return params.new === "Taken"
				? { problems: ["already exists"], references: [] }
				: OK_PREVIEW;
		if (url === RENAME) return { name: params.new, modified: "t1" };
		throw new Error("unexpected " + url);
	});
	return { state, rename: useDocuRename(state) };
}

async function typeName(rename, name) {
	rename.newName.value = name;
	await nextTick();
	await vi.advanceTimersByTimeAsync(500);
}

describe("DocuRename", () => {
	beforeEach(() => {
		vi.useFakeTimers();
		frappeRequest.mockReset();
	});
	afterEach(() => vi.useRealTimers());

	it("saves the form first, then checks it can be renamed", async () => {
		const { state, rename } = setup();
		await rename.openRename();
		expect(state.flushAutosave).toHaveBeenCalled();
		expect(rename.renameOpen.value).toBe(true);
		expect(rename.blocked.value).toBe("");
	});

	it("blocks a standard DocType and a form that is not saved yet", async () => {
		const standard = setup({ exists: true, custom: 0 });
		await standard.rename.openRename();
		expect(standard.rename.blocked.value).toMatch(/standard/);
		const unsaved = setup({ exists: false, custom: 0 });
		await unsaved.rename.openRename();
		expect(unsaved.rename.blocked.value).toMatch(/Save this form first/);
	});

	it("previews once the person pauses, and lists only what the rename changes", async () => {
		const { rename } = setup();
		await rename.openRename();
		await typeName(rename, "New Form");
		expect(frappeRequest).toHaveBeenCalledWith({
			url: PREVIEW,
			params: { old: "Old Form", new: "New Form" },
		});
		expect(rename.usedIn.value).toEqual([{ label: "Link and Table fields", count: 2 }]);
		expect(rename.canConfirm.value).toBe(true);
	});

	it("will not confirm a name the server refused, or one not previewed yet", async () => {
		const { rename } = setup();
		await rename.openRename();
		await typeName(rename, "Taken");
		expect(rename.problems.value).toEqual(["already exists"]);
		expect(rename.canConfirm.value).toBe(false);
		rename.newName.value = "Another";
		await nextTick();
		expect(rename.canConfirm.value).toBe(false);
	});

	it("renames, then moves the canvas onto the new name and tells the process map", async () => {
		const { state, rename } = setup();
		await rename.openRename();
		await typeName(rename, "New Form");
		await rename.confirmRename();
		expect(frappeRequest).toHaveBeenCalledWith({
			url: RENAME,
			method: "POST",
			params: { old: "Old Form", new: "New Form", confirm: 1 },
		});
		expect(state.dtName.value).toBe("New Form");
		expect(state.appliedName.value).toBe("New Form");
		expect(state.baseModified.value).toBe("t1");
		expect(state.emit).toHaveBeenCalledWith("applied", "New Form");
		expect(rename.renameOpen.value).toBe(false);
	});

	it("keeps the old name and shows the server's message when the rename fails", async () => {
		const { state, rename } = setup();
		await rename.openRename();
		await typeName(rename, "New Form");
		frappeRequest.mockImplementationOnce(async () => {
			throw { messages: ["Not allowed"] };
		});
		await rename.confirmRename();
		expect(rename.renameError.value).toBe("Not allowed");
		expect(state.dtName.value).toBe("Old Form");
		expect(state.emit).not.toHaveBeenCalled();
		expect(rename.renameOpen.value).toBe(true);
	});

	it("lifts frappe-ui dialogs above the canvas overlay while the canvas is open", async () => {
		const { readFileSync } = await import("node:fs");
		const sfc = readFileSync("src/components/Docu/DocuCanvas/DocuCanvas.vue", "utf8");
		const css = readFileSync("src/components/Docu/DocuCanvas/DocuCanvas.css", "utf8");
		const canvas = Number(css.match(/z-index:\s*(\d+)/)[1]);
		const rule = sfc.match(
			/body\.docu-open \.dialog-overlay\s*{[^}]*z-index:\s*(\d+) !important/,
		);
		expect(rule).not.toBeNull();
		expect(Number(rule[1])).toBeGreaterThan(canvas);
	});
});
