import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("frappe-ui", () => ({ frappeRequest: vi.fn() }));

const { frappeRequest } = await import("frappe-ui");
const { useDocuThreads } = await import("../../src/composables/Docu/useDocuThreads");

const ROWS = [
	{ name: "T2", title: "Second", creation: "2024-02-01 10:00:00", last_updated: "2024-02-02 10:00:00" },
	{ name: "T1", title: "First", creation: "2024-01-01 10:00:00", last_updated: "2024-01-01 11:00:00" },
];

describe("useDocuThreads", () => {
	beforeEach(() => {
		frappeRequest.mockReset();
	});

	it("asks for the threads of the open DocType and shows the list when there are some", async () => {
		frappeRequest.mockResolvedValue(ROWS);
		const state = useDocuThreads({ props: { doctype: "Vehicle" } });
		await state.initThreads();
		expect(frappeRequest).toHaveBeenCalledWith({
			url: "/api/method/processa.api.docu_threads.list_threads",
			params: { doctype: "Vehicle" },
		});
		expect(state.threads.value.map((t) => t.name)).toEqual(["T2", "T1"]);
		expect(state.showList.value).toBe(true);
	});

	it("opens an empty chat when the DocType has no threads", async () => {
		frappeRequest.mockResolvedValue([]);
		const state = useDocuThreads({ props: { doctype: "Vehicle" } });
		await state.initThreads();
		expect(state.showList.value).toBe(false);
		expect(state.conversation.value).toBe("");
	});

	it("opens an empty chat when the list cannot be loaded", async () => {
		frappeRequest.mockRejectedValue(new Error("boom"));
		const state = useDocuThreads({ props: { doctype: "Vehicle" } });
		await state.initThreads();
		expect(state.showList.value).toBe(false);
		expect(state.error.value).not.toBe("");
	});

	it("makes no request when no DocType is open", async () => {
		const state = useDocuThreads({ props: { doctype: "" } });
		await state.initThreads();
		expect(frappeRequest).not.toHaveBeenCalled();
		expect(state.showList.value).toBe(false);
	});

	it("continues an opened thread by its id and remounts the chat", async () => {
		frappeRequest.mockResolvedValue(ROWS);
		const state = useDocuThreads({ props: { doctype: "Vehicle" } });
		await state.initThreads();
		const key = state.chatKey.value;
		state.openThread("T1");
		expect(state.conversation.value).toBe("T1");
		expect(state.showList.value).toBe(false);
		expect(state.chatKey.value).toBe(key + 1);
	});

	it("starts a new thread with no conversation id and remembers the id the stream returns", async () => {
		const state = useDocuThreads({ props: { doctype: "Vehicle" } });
		state.openThread("T1");
		state.startThread();
		expect(state.conversation.value).toBe("");
		state.onConversation("T9");
		expect(state.conversation.value).toBe("T9");
	});
});
