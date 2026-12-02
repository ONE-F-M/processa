import { describe, expect, it } from "vitest";

import {
	CONTENT_TYPES,
	FIELD_TYPES,
	fieldPropDefs,
	previewKind,
	previewPlaceholder,
} from "../../src/utils/docuFieldDefs.js";

const NEW_TYPES = [
	"Autocomplete",
	"Barcode",
	"Button",
	"Geolocation",
	"HTML Editor",
	"Icon",
	"Image",
	"JSON",
];

const shown = (fieldtype) =>
	fieldPropDefs({ fieldtype })
		.filter((p) => p.show !== false)
		.map((p) => p.key);

describe("Docu field palette", () => {
	it.each(NEW_TYPES)("offers %s in the palette and the type dropdown", (t) => {
		expect(FIELD_TYPES).toContain(t);
		expect(CONTENT_TYPES).toContain(t);
	});
});

describe("Docu preview of the new types", () => {
	it("renders Button and Image as their own previews", () => {
		expect(previewKind("Button")).toBe("button");
		expect(previewKind("Image")).toBe("image");
	});

	it("renders HTML Editor and JSON as textareas", () => {
		expect(previewKind("HTML Editor")).toBe("textarea");
		expect(previewKind("JSON")).toBe("textarea");
	});

	it.each(["Autocomplete", "Barcode", "Geolocation", "Icon"])("renders %s as an input", (t) => {
		expect(previewKind(t)).toBe("input");
		expect(previewPlaceholder({ fieldtype: t })).not.toBe("");
	});
});

describe("Docu field panel for the new types", () => {
	it.each(["Button", "Image"])("hides value-only properties on %s", (t) => {
		const keys = shown(t);
		for (const k of ["reqd", "default", "unique", "search_index", "fetch_from", "in_list_view"]) {
			expect(keys).not.toContain(k);
		}
	});

	it("keeps the value-only properties on Autocomplete", () => {
		const keys = shown("Autocomplete");
		for (const k of ["reqd", "default", "unique", "options"]) {
			expect(keys).toContain(k);
		}
	});

	it("hints the Attach Image fieldname for Image options", () => {
		const options = fieldPropDefs({ fieldtype: "Image" }).find((p) => p.key === "options");
		expect(options.placeholder).toBe("an Attach Image fieldname");
	});
});
