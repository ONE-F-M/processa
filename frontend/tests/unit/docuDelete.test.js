import { beforeEach, describe, expect, it, vi } from "vitest";

const frappeRequest = vi.hoisted(() => vi.fn());
vi.mock("frappe-ui", () => ({ frappeRequest }));

import { referenceLines, useDocuDelete } from "../../src/composables/Docu/useDocuDelete.js";

// Node has no DOMParser; this one strips tags, which is all these cases need.
globalThis.DOMParser ??= class {
	parseFromString(html) {
		return { body: { textContent: html.replace(/<[^>]*>/g, "") } };
	}
};

const OK = { doctype: "Vehicle", deletable: true, link_fields: [], process_references: [] };
const BLOCKED = {
	doctype: "Vehicle",
	deletable: false,
	link_fields: [{ doctype: "Trip", fieldname: "vehicle", fieldtype: "Link", label: "Vehicle" }],
	process_references: [{ type: "BPMN Process", name: "Fleet", via: "BPMN Process DocType" }],
};

beforeEach(() => frappeRequest.mockReset());

describe("referenceLines", () => {
	it("names every link field and process-map reference", () => {
		expect(referenceLines(BLOCKED)).toEqual([
			"Link field “Vehicle” in Trip",
			"BPMN Process Fleet (listed through BPMN Process DocType)",
		]);
	});
});

describe("useDocuDelete", () => {
	it("previews read-only before anything is deleted", async () => {
		frappeRequest.mockResolvedValueOnce(OK);
		const d = useDocuDelete();
		await d.loadPreview("Vehicle");
		expect(frappeRequest).toHaveBeenCalledTimes(1);
		expect(frappeRequest.mock.calls[0][0].url).toMatch(/docu_preview_delete$/);
		expect(d.deletable.value).toBe(true);
	});

	it("deletes only after data loss is confirmed, then sends confirm=1", async () => {
		const onDeleted = vi.fn();
		frappeRequest.mockResolvedValueOnce(OK).mockResolvedValueOnce({ status: "deleted" });
		const d = useDocuDelete({ onDeleted });
		await d.loadPreview("Vehicle");
		expect(await d.confirmDelete("Vehicle")).toBe(false);
		expect(frappeRequest).toHaveBeenCalledTimes(1);
		d.confirmed.value = true;
		expect(await d.confirmDelete("Vehicle")).toBe(true);
		const call = frappeRequest.mock.calls[1][0];
		expect(call.url).toMatch(/docu_delete_doctype$/);
		expect(call.params).toEqual({ doctype: "Vehicle", confirm: 1 });
		expect(onDeleted).toHaveBeenCalledWith({ status: "deleted" });
	});

	it("will not delete a DocType the preview says is not deletable", async () => {
		frappeRequest.mockResolvedValueOnce(BLOCKED);
		const d = useDocuDelete();
		await d.loadPreview("Vehicle");
		d.confirmed.value = true;
		expect(d.canDelete.value).toBe(false);
		expect(await d.confirmDelete("Vehicle")).toBe(false);
		expect(frappeRequest).toHaveBeenCalledTimes(1);
	});

	it("shows the server's refusal message when the delete is refused", async () => {
		frappeRequest.mockResolvedValueOnce(OK).mockRejectedValueOnce({
			messages: ["Vehicle cannot be deleted while it is still in use by:<br>Link field “Vehicle” in Trip"],
		});
		const d = useDocuDelete();
		await d.loadPreview("Vehicle");
		d.confirmed.value = true;
		expect(await d.confirmDelete("Vehicle")).toBe(false);
		expect(d.deleteError.value).toContain("Link field “Vehicle” in Trip");
	});

	it("shows the permission refusal from the preview and disables the delete", async () => {
		frappeRequest.mockRejectedValueOnce({
			messages: ["You are not allowed to delete DocTypes through Docu."],
		});
		const d = useDocuDelete();
		await d.loadPreview("Vehicle");
		expect(d.loadError.value).toBe("You are not allowed to delete DocTypes through Docu.");
		expect(d.canDelete.value).toBe(false);
	});

	it("shows the standard-DocType refusal and disables the delete", async () => {
		frappeRequest.mockResolvedValueOnce({
			doctype: "User",
			deletable: false,
			refusal: "User is a standard DocType and cannot be deleted.",
			link_fields: [],
			process_references: [],
		});
		const d = useDocuDelete();
		await d.loadPreview("User");
		expect(d.preview.value.refusal).toContain("standard DocType");
		expect(d.deletable.value).toBe(false);
	});
});
