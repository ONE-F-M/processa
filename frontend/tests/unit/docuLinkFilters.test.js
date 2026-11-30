import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("frappe-ui", () => ({ frappeRequest: vi.fn() }));

const { frappeRequest } = await import("frappe-ui");
const {
	checkLinkFilters,
	mergeLinkFilters,
	parseLinkFilters,
	saveLinkFilters,
	stringifyLinkFilters,
} = await import("../../src/utils/docuLinkFilters.js");

const ACTIVE = '[["Employee","status","=","Active"]]';
const link = (extra = {}) => ({
	fieldtype: "Link",
	fieldname: "owner_employee",
	options: "Employee",
	...extra,
});

describe("docuLinkFilters", () => {
	beforeEach(() => {
		frappeRequest.mockReset();
	});

	it("round-trips the filters through text", () => {
		const rows = [["Employee", "status", "=", "Active"]];
		expect(parseLinkFilters(stringifyLinkFilters(rows))).toEqual(rows);
		expect(stringifyLinkFilters([])).toBe("");
		expect(parseLinkFilters("")).toEqual([]);
		expect(parseLinkFilters("{nope")).toEqual([]);
	});

	it("puts the saved filters on the Link fields of a DocType read back", async () => {
		frappeRequest.mockResolvedValue({ filters: { owner_employee: ACTIVE } });
		const ir = {
			fields: [link(), link({ fieldname: "other" }), { fieldtype: "Data", fieldname: "x" }],
		};
		await mergeLinkFilters("Vehicle", ir);
		expect(ir.fields[0].link_filters).toBe(ACTIVE);
		expect(ir.fields[1].link_filters).toBe("");
		expect(ir.fields[2]).not.toHaveProperty("link_filters");
		expect(frappeRequest.mock.calls[0][0].params).toEqual({ doctype: "Vehicle" });
	});

	it("sends only Link fields that carry link_filters, on every save", async () => {
		frappeRequest.mockResolvedValue({ modified: "t1" });
		const fields = [
			link({ link_filters: ACTIVE }),
			link({ fieldname: "kept" }),
			{ fieldtype: "Data" },
		];
		expect(await saveLinkFilters("Vehicle", fields)).toBe("t1");
		const sent = frappeRequest.mock.calls[0][0].params;
		expect(sent.confirm).toBe(1);
		expect(JSON.parse(sent.changes)).toEqual([
			{ fieldname: "owner_employee", options: "Employee", link_filters: ACTIVE },
		]);
	});

	it("clears a filter by sending empty text", async () => {
		frappeRequest.mockResolvedValue({ modified: "t2" });
		await saveLinkFilters("Vehicle", [link({ link_filters: "" })]);
		expect(JSON.parse(frappeRequest.mock.calls[0][0].params.changes)[0].link_filters).toBe("");
	});

	it("skips the server when no Link field carries link_filters", async () => {
		await checkLinkFilters("Vehicle", [link(), { fieldtype: "Data" }]);
		expect(await saveLinkFilters("Vehicle", [{ fieldtype: "Data" }])).toBe("");
		expect(frappeRequest).not.toHaveBeenCalled();
	});

	it("checks without confirming, and lets the server's refusal through", async () => {
		frappeRequest.mockRejectedValue(new Error("Employee has no field 'nope'."));
		await expect(
			checkLinkFilters("Vehicle", [link({ link_filters: '[["Employee","nope","=","x"]]' })]),
		).rejects.toThrow("no field 'nope'");
		expect(frappeRequest.mock.calls[0][0].params).not.toHaveProperty("confirm");
	});
});
