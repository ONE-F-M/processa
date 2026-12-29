import { beforeEach, describe, expect, it, vi } from "vitest";

const frappeRequest = vi.hoisted(() => {
	globalThis.window ??= {};
	return vi.fn();
});
vi.mock("frappe-ui", () => ({ frappeRequest, createResource: vi.fn() }));
vi.mock("vue-router", () => ({ useRouter: () => ({ replace: vi.fn() }), useRoute: () => ({}) }));
vi.mock("@/composables/useWindowSize", () => ({ useWindowSize: () => ({ isMobile: false }) }));

import { createProcessContext } from "@/composables/Process/useProcessState.js";
import { useProcessConfig } from "@/composables/Process/useProcessConfig.js";
import { useProcessDeploy } from "@/composables/Process/useProcessDeploy.js";

const XML = '<bpmn:process id="P1" isExecutable="true" />';
const file = { name: "PIFSS Lifecycle.bpmn", text: XML };
const chosen = { target: { files: [file] } };
const saved = {
	name: "PIFSS",
	model_name: "PIFSS Lifecycle",
	process_id: "P1",
	action: "updated",
};

globalThis.FileReader = class {
	readAsText(source) {
		this.onload({ target: { result: source.text } });
	}
};

function processPage() {
	vi.spyOn(console, "warn").mockImplementation(() => {});
	const pc = createProcessContext({ process: "PIFSS" });
	Object.assign(pc, {
		showNotification: vi.fn(),
		loadProcess: vi.fn(),
		loadDiagramContent: vi.fn(),
		extractIsExecutable: (xml) => xml.includes('isExecutable="true"'),
	});
	useProcessDeploy(pc);
	useProcessConfig(pc);
	pc.runReadinessCheck = vi.fn();
	pc.activeDiagramName.value = "Open map";
	return pc;
}

const titles = (pc) => pc.showNotification.mock.calls.map(([title]) => title);

beforeEach(() => {
	frappeRequest.mockReset();
	vi.spyOn(console, "error").mockImplementation(() => {});
});

describe("the message after an import", () => {
	it("says the import succeeded when the map was deployed", async () => {
		frappeRequest.mockResolvedValueOnce({ ...saved, compiled: true, compile_error: null });
		const pc = processPage();
		await pc.handleImportFile(chosen);
		expect(titles(pc)).toEqual(["Import Successful"]);
		expect(pc.activeDiagramName.value).toBe("PIFSS");
	});

	it("says the map is not deployed, with the reason, and keeps the message on screen", async () => {
		const reason = "Script task 'Notify' has no script";
		frappeRequest.mockResolvedValueOnce({ ...saved, compiled: false, compile_error: reason });
		const pc = processPage();
		await pc.handleImportFile(chosen);
		expect(pc.showNotification.mock.calls).toEqual([
			["Imported, not deployed", reason, "yellow", true],
		]);
		expect(pc.runReadinessCheck).not.toHaveBeenCalled();
	});

	it("keeps the success message for a map that is not marked executable", async () => {
		frappeRequest.mockResolvedValueOnce({ ...saved, compiled: false, compile_error: "no" });
		const pc = processPage();
		const drawing = { name: "a.bpmn", text: XML.replace("true", "false") };
		await pc.handleImportFile({ target: { files: [drawing] } });
		expect(titles(pc)).toEqual(["Import Successful"]);
	});

	it("shows the server's reason when the import fails, and keeps the open map", async () => {
		const reason =
			"Could not import 'PIFSS Lifecycle': the map was changed by another process";
		frappeRequest.mockRejectedValueOnce(
			Object.assign(new Error("ValidationError"), { messages: [reason, "Try again."] }),
		);
		const pc = processPage();
		pc.diagramDataCache.value = { PIFSS: "old" };
		await pc.handleImportFile(chosen);
		expect(pc.showNotification.mock.calls).toEqual([
			["Import Failed", `${reason}\nTry again.`, "red", true],
		]);
		expect(pc.diagramDataCache.value).toEqual({ PIFSS: "old" });
		expect(pc.activeDiagramName.value).toBe("Open map");
		expect(pc.importing.value).toBe(false);
	});
});

describe("one import, deploy or disable at a time", () => {
	it.each(["importing", "deploying", "disabling"])("sends nothing while %s", async (flag) => {
		const pc = processPage();
		pc[flag].value = true;
		expect(pc.mapBusy.value).toBe(true);
		await pc.handleImportFile(chosen);
		await pc.executeDeployment();
		await pc.executeDisable();
		expect(frappeRequest).not.toHaveBeenCalled();
	});

	it("is busy until the import request ends", async () => {
		let finish;
		frappeRequest.mockReturnValueOnce(new Promise((resolve) => (finish = resolve)));
		const pc = processPage();
		const running = pc.handleImportFile(chosen);
		await vi.waitFor(() => expect(frappeRequest).toHaveBeenCalledTimes(1));
		await pc.executeDeployment();
		expect(pc.mapBusy.value).toBe(true);
		expect(frappeRequest).toHaveBeenCalledTimes(1);
		finish({ ...saved, compiled: true });
		await running;
		expect(pc.mapBusy.value).toBe(false);
	});
});
