import { beforeEach, test, vi } from "vitest";
import assert from "node:assert/strict";

const request = vi.fn();
vi.mock("frappe-ui", () => ({ frappeRequest: (...args) => request(...args) }));

const { THREADS_PAGE, mergeThreads, threadLabel, useLogixThreads } = await import(
	"@/composables/Logix/useLogixThreads.js"
);

const thread = (name, extra = {}) => ({ name, title: name, first_message: "", ...extra });
const page = (count, from = 0) => Array.from({ length: count }, (_, i) => thread(`T${from + i}`));
const scope = (scriptTaskId) => () => ({ processModel: "Model A", scriptTaskId });

beforeEach(() => request.mockReset());

test("each Script Task asks for its own threads by model and task id", async () => {
	request.mockResolvedValue([]);
	await useLogixThreads(scope("Activity_one")).reload();
	await useLogixThreads(scope("Activity_two")).reload();
	const asked = request.mock.calls.map(([call]) => call.params.script_task_id);
	assert.deepEqual(asked, ["Activity_one", "Activity_two"]);
	assert.equal(request.mock.calls[0][0].url, "/api/method/processa.api.logix_threads.list_threads");
	assert.deepEqual(request.mock.calls[0][0].params, {
		process_model: "Model A",
		script_task_id: "Activity_one",
		start: 0,
		page_length: THREADS_PAGE,
	});
});

test("no Script Task means no request and an empty list", async () => {
	const list = useLogixThreads(scope(""));
	await list.reload();
	assert.equal(request.mock.calls.length, 0);
	assert.deepEqual(list.threads.value, []);
	assert.equal(list.hasMore.value, false);
});

test("a full page offers older chats, and the next page starts after what is shown", async () => {
	request.mockResolvedValueOnce(page(THREADS_PAGE)).mockResolvedValueOnce(page(3, THREADS_PAGE));
	const list = useLogixThreads(scope("Activity_one"));
	await list.reload();
	assert.equal(list.hasMore.value, true);
	await list.loadMore();
	assert.equal(request.mock.calls[1][0].params.start, THREADS_PAGE);
	assert.equal(list.threads.value.length, THREADS_PAGE + 3);
	assert.equal(list.hasMore.value, false);
});

test("a failed load shows the server's message and keeps the list", async () => {
	request.mockResolvedValueOnce(page(2)).mockRejectedValueOnce({ messages: ["Authentication required"] });
	const list = useLogixThreads(scope("Activity_one"));
	await list.reload();
	await list.reload();
	assert.equal(list.error.value, "Authentication required");
	assert.equal(list.threads.value.length, 2);
	assert.equal(list.loading.value, false);
});

test("an older reload that answers last does not overwrite a newer one", async () => {
	let answerOld;
	request
		.mockImplementationOnce(() => new Promise((resolve) => { answerOld = resolve; }))
		.mockResolvedValueOnce([thread("new")]);
	const list = useLogixThreads(scope("Activity_one"));
	const old = list.reload();
	await list.reload();
	answerOld([thread("old")]);
	await old;
	assert.deepEqual(list.threads.value.map((t) => t.name), ["new"]);
});

test("a thread is labelled by its first message when untitled, else by its title", () => {
	assert.equal(threadLabel({ title: "New chat", first_message: "Why does it fail?" }), "Why does it fail?");
	assert.equal(threadLabel({ title: "Fix the loop", first_message: "" }), "Fix the loop");
	assert.equal(threadLabel({ title: "", first_message: "" }), "New chat");
});

test("a page that repeats a shown thread keeps the first copy", () => {
	const merged = mergeThreads([thread("A"), thread("B")], [thread("B", { title: "moved" }), thread("C")]);
	assert.deepEqual(merged.map((t) => [t.name, t.title]), [["A", "A"], ["B", "B"], ["C", "C"]]);
});
