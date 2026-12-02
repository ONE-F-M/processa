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
const STATUS = "/api/method/docu_rename_status";
const OK_PREVIEW = {
	problems: [],
	references: [
		{ label: "Link and Table fields", count: 2 },
		{ label: "Custom Fields", count: 0 },
	],
};

// The job's state as the status script reports it, one reply per poll; the last one repeats.
function setup(exists = { exists: true, custom: 1 }, replies = ["running", "done"]) {
	let polls = 0;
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
		if (url === RENAME) return { status: "queued", name: params.new, started: "T0" };
		if (url === STATUS) {
			const reply = replies[Math.min(polls++, replies.length - 1)];
			if (reply === "done") return { status: "done", name: params.new, modified: "t1" };
			if (reply === "failed") return { status: "failed", message: "Deadlock found" };
			return { status: "running" };
		}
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

	it("queues the rename, waits for the job, then moves the canvas onto the new name", async () => {
		const { state, rename } = setup();
		await rename.openRename();
		await typeName(rename, "New Form");
		const pending = rename.confirmRename();
		await vi.advanceTimersByTimeAsync(0);
		expect(rename.renameBusy.value).toBe(true);
		expect(state.dtName.value).toBe("Old Form");
		await vi.advanceTimersByTimeAsync(10000);
		await pending;
		expect(frappeRequest).toHaveBeenCalledWith({
			url: RENAME,
			method: "POST",
			params: { old: "Old Form", new: "New Form", confirm: 1 },
		});
		expect(frappeRequest).toHaveBeenCalledWith({
			url: STATUS,
			params: { old: "Old Form", new: "New Form", since: "T0" },
		});
		expect(state.dtName.value).toBe("New Form");
		expect(state.appliedName.value).toBe("New Form");
		expect(state.baseModified.value).toBe("t1");
		expect(state.emit).toHaveBeenCalledWith("applied", "New Form");
		expect(rename.renameOpen.value).toBe(false);
		expect(rename.renameBusy.value).toBe(false);
	});

	it("keeps the old name and shows the server's message when queuing is refused", async () => {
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

	it("keeps the old name and shows the failure when the job fails", async () => {
		const { state, rename } = setup({ exists: true, custom: 1 }, ["running", "failed"]);
		await rename.openRename();
		await typeName(rename, "New Form");
		const pending = rename.confirmRename();
		await vi.advanceTimersByTimeAsync(10000);
		await pending;
		expect(rename.renameError.value).toBe("Deadlock found");
		expect(state.dtName.value).toBe("Old Form");
		expect(state.emit).not.toHaveBeenCalled();
		expect(rename.renameOpen.value).toBe(true);
		expect(rename.renameBusy.value).toBe(false);
	});

	it("stops waiting for a job that never finishes", async () => {
		const { state, rename } = setup({ exists: true, custom: 1 }, ["running"]);
		await rename.openRename();
		await typeName(rename, "New Form");
		const pending = rename.confirmRename();
		await vi.advanceTimersByTimeAsync(21 * 60 * 1000);
		await pending;
		expect(rename.renameError.value).toMatch(/still running/);
		expect(state.dtName.value).toBe("Old Form");
		expect(rename.renameBusy.value).toBe(false);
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
