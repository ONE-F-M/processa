import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";

vi.mock("frappe-ui", () => ({ frappeRequest: vi.fn() }));

const { frappeRequest } = await import("frappe-ui");
const { useDocuAutosave } = await import("../../src/composables/Docu/useDocuAutosave.js");
const {
	emptyLink,
	filledLinks,
	mergeDocumentLinks,
	normalizeLink,
	previewDocumentLinks,
	saveDocumentLinks,
} = await import("../../src/utils/docuDocumentLinks.js");

const CONTRACTS = { link_doctype: "Contract", link_fieldname: "employee", group: "Contracts" };

describe("docuDocumentLinks autosave", () => {
	const LINKS_URL = "/api/method/docu_document_links";
	const APPLY_URL = "/api/method/processa.api.docu.apply_doctype";

	function autosaveWith(links) {
		const autosave = useDocuAutosave({
			dtName: ref("Employee"),
			contentCount: ref(1),
			currentIr: () => ({ doctype_name: "Employee", fields: [], links }),
			appliedName: ref(""),
			baseModified: ref(""),
			loadIr: vi.fn(),
			isRestoring: () => false,
			getProcessContext: () => null,
			emit: vi.fn(),
		});
		autosave.canChange.value = true;
		return autosave;
	}

	beforeEach(() => {
		vi.useFakeTimers();
		vi.stubGlobal("localStorage", { setItem: vi.fn(), removeItem: vi.fn(), getItem: vi.fn() });
		vi.stubGlobal(
			"DOMParser",
			class {
				parseFromString(text) {
					return { body: { textContent: text } };
				}
			},
		);
		frappeRequest.mockReset();
		frappeRequest.mockResolvedValue({ name: "Employee" });
	});

	afterEach(() => {
		vi.useRealTimers();
		vi.unstubAllGlobals();
	});

	it("checks the connections before the form is saved and saves them after it", async () => {
		autosaveWith([CONTRACTS]).scheduleAutosave();
		await vi.advanceTimersByTimeAsync(1500);
		const urls = frappeRequest.mock.calls.map(([request]) => request.url);
		expect(urls[0]).toBe(LINKS_URL);
		expect(urls[1]).toBe(APPLY_URL);
		expect(urls.at(-1)).toBe(LINKS_URL);
		expect(frappeRequest.mock.calls.at(-1)[0].params.confirm).toBe(1);
	});

	it("does not save the form when the server refuses a connection", async () => {
		frappeRequest.mockImplementation(async ({ url }) => {
			if (url === LINKS_URL) throw new Error("not a Link field");
			return { name: "Employee" };
		});
		const autosave = autosaveWith([CONTRACTS]);
		autosave.scheduleAutosave();
		await vi.advanceTimersByTimeAsync(1500);
		expect(frappeRequest.mock.calls.some(([request]) => request.url === APPLY_URL)).toBe(
			false,
		);
		expect(autosave.saveState.value).toBe("error");
	});
});

describe("docuDocumentLinks", () => {
	beforeEach(() => {
		frappeRequest.mockReset();
	});

	it("fills every key of a row and trims what it holds", () => {
		expect(normalizeLink({ link_doctype: " Contract ", extra: "x" })).toEqual({
			...emptyLink(),
			link_doctype: "Contract",
		});
	});

	it("drops a row left blank and keeps the others", () => {
		expect(
			filledLinks([emptyLink(), CONTRACTS, { ...emptyLink(), link_fieldname: "x" }]),
		).toEqual([normalizeLink(CONTRACTS), normalizeLink({ link_fieldname: "x" })]);
	});

	it("puts the saved connections on an IR read from the server", async () => {
		frappeRequest.mockResolvedValue({ links: [CONTRACTS] });
		const ir = { fields: [] };
		await mergeDocumentLinks("Employee", ir);
		expect(ir.links).toEqual([CONTRACTS]);
		expect(frappeRequest.mock.calls[0][0].params).toEqual({ doctype: "Employee" });
	});

	it("previews without confirming and returns the lines the server gives", async () => {
		frappeRequest.mockResolvedValue({ preview: ["Connections: 1 new, 0 already there."] });
		const lines = await previewDocumentLinks("Employee", [CONTRACTS]);
		const { params, method } = frappeRequest.mock.calls[0][0];
		expect(method).toBe("POST");
		expect(params.confirm).toBeUndefined();
		expect(JSON.parse(params.links)).toEqual([normalizeLink(CONTRACTS)]);
		expect(lines).toEqual(["Connections: 1 new, 0 already there."]);
	});

	it("lets the server's refusal reach the caller", async () => {
		frappeRequest.mockRejectedValue(new Error("no DocType named 'Nope'"));
		await expect(previewDocumentLinks("Employee", [CONTRACTS])).rejects.toThrow("Nope");
	});

	it("saves with confirm and returns the modified stamp", async () => {
		frappeRequest.mockResolvedValue({ modified: "2026-11-30 12:00:00" });
		expect(await saveDocumentLinks("Employee", [CONTRACTS])).toBe("2026-11-30 12:00:00");
		expect(frappeRequest.mock.calls[0][0].params.confirm).toBe(1);
	});
});
