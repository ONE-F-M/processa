import { expect, it, vi } from "vitest";
import { createSSRApp, h, provide, ref } from "vue";
import { renderToString } from "vue/server-renderer";

vi.mock("frappe-ui", () => ({ frappeRequest: vi.fn(), createResource: vi.fn() }));
vi.mock("@iconify/vue", () => ({
	Icon: { props: ["icon"], render: (icon) => h("i", { class: icon.icon }) },
}));

import ProcessActions from "@/components/Editor/ProcessActions/ProcessActions.vue";
import { PROCESS_KEY } from "@/composables/Process/useProcessState.js";

function openMenus({ isMobile, isActiveModel, busy }) {
	const flags = { isMobile, isActiveModel, mapBusy: busy, importing: busy };
	const pc = {
		activeDiagramName: ref("PIFSS"),
		showFileMenu: ref(true),
		showActionsMenu: ref(true),
		showMobileMoreMenu: ref(true),
		...Object.fromEntries(Object.entries(flags).map(([name, value]) => [name, ref(value)])),
	};
	const app = createSSRApp({
		setup: () => provide(PROCESS_KEY, pc),
		render: () => h(ProcessActions),
	});
	app.directive("click-outside", { getSSRProps: () => ({}) });
	return renderToString(app);
}

const disabledButtons = (html) =>
	[...html.matchAll(/<button([^>]*)>(.*?)<\/button>/gs)]
		.filter(([, attributes]) => /\sdisabled(\s|=|$)/.test(attributes))
		.map(([, , body]) => body.replace(/<[^>]*>/g, "").trim());

it.each([
	["desktop", false],
	["mobile", true],
])("%s: Import BPMN, Deploy and Disable are off while the map is busy", async (_, isMobile) => {
	const deploy = await openMenus({ isMobile, isActiveModel: false, busy: true });
	expect(disabledButtons(deploy).sort()).toEqual(["Deploy", "Import BPMN"]);
	const disable = await openMenus({ isMobile, isActiveModel: true, busy: true });
	expect(disabledButtons(disable).sort()).toEqual(["Disable", "Import BPMN"]);
	expect(disable).toContain("lucide:loader-2");
});

it.each([
	["desktop", false],
	["mobile", true],
])("%s: every button works while the map is idle", async (_, isMobile) => {
	const html = await openMenus({ isMobile, isActiveModel: true, busy: false });
	expect(disabledButtons(html)).toEqual([]);
	expect(html).not.toContain("lucide:loader-2");
});
