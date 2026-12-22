import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const read = (path) => readFileSync(`src/components/${path}`, "utf8");

describe("opening a child DocType from Docu", () => {
	it("shows the child over the form without writing its name onto the step", () => {
		const panel = read("Editor/BpmnDocuPanel/BpmnDocuPanel.vue");
		const child = panel.slice(panel.lastIndexOf("<DocuCanvas"), panel.indexOf("</template>"));
		expect(child).toContain(':doctype="childDoctype"');
		expect(child).not.toContain("@applied");
	});
});
