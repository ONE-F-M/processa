import { describe, expect, it, vi } from "vitest";

vi.mock("frappe-ui", async () => {
	const { h } = await import("vue");
	return {
		Badge: {
			props: ["label", "theme"],
			setup: (props) => () => h("span", `${props.label}|${props.theme}`),
		},
	};
});
vi.mock("@iconify/vue", () => ({ Icon: { render: () => null } }));
vi.mock("@/composables/useOrchestratorProgress", async () => {
	const { ref } = await import("vue");
	return {
		useOrchestratorProgress: () => ({
			progress: ref(globalThis.__orchestratorProgress),
			loadProgress: vi.fn(),
		}),
	};
});

const { createSSRApp } = await import("vue");
const { renderToString } = await import("vue/server-renderer");
const OrchestratorProgress = (
	await import("../../src/components/Instances/OrchestratorProgress/OrchestratorProgress.vue")
).default;

async function render(progress) {
	globalThis.__orchestratorProgress = progress;
	return renderToString(createSSRApp(OrchestratorProgress, { instanceName: "inst1" }));
}

describe("the Orchestrator progress banner", () => {
	it("says the run ended, with its status and the last agent, once the instance is not Active", async () => {
		const html = await render({
			instance_status: "Completed",
			agent: "Dev Agent",
			state: "completed",
		});
		expect(html).toContain("Run ended (Completed). Last delegated to Dev Agent");
		expect(html).toContain("completed|gray");
	});

	it("still says Delegated to while the instance is Active", async () => {
		const html = await render({
			instance_status: "Active",
			agent: "Dev Agent",
			state: "working",
		});
		expect(html).toContain("Delegated to Dev Agent");
		expect(html).not.toContain("Run ended");
		expect(html).toContain("working|blue");
	});
});
