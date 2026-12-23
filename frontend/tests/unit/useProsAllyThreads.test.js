import { beforeEach, test, vi } from "vitest";
import assert from "node:assert/strict";

const request = vi.fn();
vi.mock("frappe-ui", () => ({ frappeRequest: (...args) => request(...args) }));

const { THREADS_PAGE, mergeThreads, threadLabel, useProsAllyThreads } = await import(
	"@/composables/ProsAlly/useProsAllyThreads.js"
);

const thread = (name, extra = {}) => ({ name, title: name, first_message: "", ...extra });
const page = (count, from = 0) => Array.from({ length: count }, (_, i) => thread(`T${from + i}`));
const scope = (diagram) => () => ({ process: "Onboarding", diagram });

beforeEach(() => request.mockReset());

test("each diagram asks for its own threads", async () => {
	request.mockResolvedValue([]);
	await useProsAllyThreads(scope("Onboarding - v1")).reload();
	await useProsAllyThreads(scope("Onboarding - v2")).reload();
	assert.deepEqual(request.mock.calls.map(([call]) => call.params.diagram), ["Onboarding - v1", "Onboarding - v2"]);
	assert.equal(request.mock.calls[0][0].url, "/api/method/processa.api.prosally_chat.list_threads");
	assert.deepEqual(request.mock.calls[0][0].params, {
		process: "Onboarding",
		diagram: "Onboarding - v1",
		start: 0,
		page_length: THREADS_PAGE,
	});
});

test("no diagram means no request and an empty list", async () => {
	const list = useProsAllyThreads(scope(""));
	await list.reload();
	assert.equal(request.mock.calls.length, 0);
	assert.deepEqual(list.threads.value, []);
	assert.equal(list.hasMore.value, false);
});

test("a full page offers older chats, and the next page starts after what is shown", async () => {
	request.mockResolvedValueOnce(page(THREADS_PAGE)).mockResolvedValueOnce(page(3, THREADS_PAGE));
	const list = useProsAllyThreads(scope("D"));
	await list.reload();
	assert.equal(list.hasMore.value, true);
	await list.loadMore();
	assert.equal(request.mock.calls[1][0].params.start, THREADS_PAGE);
	assert.equal(list.threads.value.length, THREADS_PAGE + 3);
	assert.equal(list.hasMore.value, false);
});

test("a thread repeated on the next page is kept once", () => {
	assert.deepEqual(
		mergeThreads([thread("A"), thread("B")], [thread("B"), thread("C")]).map((t) => t.name),
		["A", "B", "C"],
	);
});

test("an untitled thread is labelled by its first message", () => {
	assert.equal(threadLabel(thread("x", { title: "New chat", first_message: "Draw onboarding" })), "Draw onboarding");
	assert.equal(threadLabel(thread("Add an approval step")), "Add an approval step");
	assert.equal(threadLabel({ name: "x" }), "New chat");
});

test("an older load finishing late does not overwrite a newer one", async () => {
	let finishOld;
	request
		.mockImplementationOnce(() => new Promise((resolve) => (finishOld = resolve)))
		.mockResolvedValueOnce([thread("New")]);
	const list = useProsAllyThreads(scope("D"));
	const old = list.reload();
	await list.reload();
	finishOld([thread("Old")]);
	await old;
	assert.deepEqual(list.threads.value.map((t) => t.name), ["New"]);
	assert.equal(list.loading.value, false);
});

test("a failed load shows the server's message", async () => {
	request.mockRejectedValueOnce({ messages: ["Not permitted"] });
	const list = useProsAllyThreads(scope("D"));
	await list.reload();
	assert.equal(list.error.value, "Not permitted");
	assert.equal(list.loading.value, false);
});
