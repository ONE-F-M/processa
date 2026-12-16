import { test } from "vitest"
import assert from "node:assert/strict"
import {
	initialInstanceListState,
	instancesRouteFor,
	loadInstanceListState,
	saveInstanceListState,
} from "@/stores/instanceList.js"

function fakeStorage(initial = {}) {
	const data = { ...initial }
	return {
		getItem: (k) => (k in data ? data[k] : null),
		setItem: (k, v) => {
			data[k] = v
		},
	}
}

test("saved filters are returned by the next load", () => {
	const storage = fakeStorage()
	const state = { filters: { process_model: "Leave", status: "Active" }, limitStart: 20 }
	saveInstanceListState(state, storage)
	assert.deepEqual(loadInstanceListState(storage), state)
})

test("nothing saved loads as an empty state", () => {
	assert.deepEqual(loadInstanceListState(fakeStorage()), {})
})

test("corrupt stored JSON loads as an empty state", () => {
	const storage = fakeStorage({ processa_instance_list_state: "{not json" })
	assert.deepEqual(loadInstanceListState(storage), {})
})

test("a storage that throws on write does not break the caller", () => {
	const storage = {
		setItem: () => {
			throw new Error("quota")
		},
	}
	assert.doesNotThrow(() => saveInstanceListState({ a: 1 }, storage))
})

test("the editor link targets the instance list with the model as a query param", () => {
	assert.deepEqual(instancesRouteFor("ToDo Lifecycle - v3"), {
		name: "InstanceList",
		query: { process_model: "ToDo Lifecycle - v3" },
	})
})

test("a process_model in the URL starts a fresh list for that model only", () => {
	const saved = {
		filters: { search: "SD5", status: "Errored" },
		activeContext: { doctype: { value: "ToDo" }, docname: null },
		initiatedBy: { value: "a@x.test" },
		processModel: "Other - v1",
		limitStart: 40,
	}
	assert.deepEqual(initialInstanceListState(saved, { process_model: "Leave - v1" }), {
		processModel: "Leave - v1",
	})
})

test("without a process_model in the URL the saved state, model included, is resumed", () => {
	const saved = { processModel: "Leave - v1", limitStart: 20 }
	assert.equal(initialInstanceListState(saved, {}), saved)
	assert.equal(initialInstanceListState(saved, { process_model: "" }), saved)
})

test("a repeated process_model param does not become a filter", () => {
	const saved = { limitStart: 0 }
	assert.equal(initialInstanceListState(saved, { process_model: ["A", "B"] }), saved)
})
