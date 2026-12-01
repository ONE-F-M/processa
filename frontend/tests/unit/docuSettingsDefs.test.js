import { describe, expect, it } from "vitest";
import { buildSettingsSections } from "../../src/utils/docuSettingsDefs.js";

const keys = (section) => section.columns.map((col) => col.map((f) => f.key));
const byKey = (sections, key) => sections.find((s) => s.key === key);

describe("buildSettingsSections", () => {
	it("orders sections the way Frappe's DocType Settings tab does", () => {
		expect(buildSettingsSections(false).map((s) => s.key)).toEqual([
			"general",
			"naming",
			"form",
			"view",
		]);
	});

	it("splits every section into two columns, with the tracking flags in the second", () => {
		const sections = buildSettingsSections(false);
		for (const s of sections) expect(s.columns, s.key).toHaveLength(2);
		const [left, right] = keys(byKey(sections, "general"));
		expect(left).toEqual(["is_submittable", "issingle", "is_tree", "quick_entry"]);
		expect(right).toEqual(["track_changes", "track_seen", "track_views", "beta"]);
	});

	it("puts Allow Rename under Naming beside Description", () => {
		const [left, right] = keys(byKey(buildSettingsSections(false), "naming"));
		expect(left).toEqual(["allow_rename"]);
		expect(right).toEqual(["description"]);
	});

	it("collapses only Form Settings and View Settings", () => {
		const collapsible = buildSettingsSections(false)
			.filter((s) => s.collapsible)
			.map((s) => s.key);
		expect(collapsible).toEqual(["form", "view"]);
	});

	it("pairs a checkbox with a checkbox and an input with an input in Form and View Settings", () => {
		const sections = buildSettingsSections(false);
		for (const key of ["form", "view"]) {
			const [left, right] = byKey(sections, key).columns;
			left.forEach((f, i) => {
				if (right[i]) expect(f.type === "check", `${key} row ${i}`).toBe(right[i].type === "check");
			});
		}
	});

	it("keeps only Editable Grid, Naming and Description for a child table", () => {
		const sections = buildSettingsSections(true);
		expect(sections.map((s) => s.key)).toEqual(["general", "naming"]);
		expect(keys(byKey(sections, "general"))).toEqual([["editable_grid"], []]);
		expect(keys(byKey(sections, "naming"))).toEqual([[], ["description"]]);
	});
});
