import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const pager = new URL("../../src/components/A2A/A2APager/A2APager.vue", import.meta.url);
const source = readFileSync(pager, "utf8");

describe("A2APager page picker", () => {
	it("renders a frappe-ui select between Previous and Next", () => {
		expect(source).toContain('type="select"');
		const previous = source.indexOf("Previous");
		const select = source.indexOf('type="select"');
		const next = source.indexOf("Next");
		expect(previous).toBeLessThan(select);
		expect(select).toBeLessThan(next);
	});

	it("lists pages 1 to the last page from total and pageLength", () => {
		expect(source).toContain("Math.ceil(props.total / props.pageLength)");
	});

	it("selects the page derived from start and pageLength", () => {
		expect(source).toContain("Math.floor(props.start / props.pageLength) + 1");
	});

	it("emits goto with the start index of the chosen page", () => {
		expect(source).toContain('"goto"');
		expect(source).toContain("(Number(page) - 1) * props.pageLength");
	});

	it("keeps the prev and next events", () => {
		expect(source).toContain("emit('prev')");
		expect(source).toContain("emit('next')");
	});
});
