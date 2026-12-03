import { expect, test, vi } from "vitest"

vi.mock("frappe-ui", () => ({ frappeRequest: vi.fn() }))

import { frappeRequest } from "frappe-ui"

import { loadStartConditionResults } from "@/composables/useStartConditionLintState.js"

test("each start condition is sent to the server once", async () => {
	frappeRequest.mockResolvedValue([{ error: null, unknown_names: ["comment_typ"] }])
	const found = [{ doctype: "Comment", condition: 'comment_typ == "Comment"' }]

	expect(await loadStartConditionResults(found)).toBe(true)
	expect(await loadStartConditionResults(found)).toBe(false)

	expect(frappeRequest).toHaveBeenCalledTimes(1)
	expect(frappeRequest).toHaveBeenCalledWith({
		url: "/api/method/processa.api.lookups.check_start_conditions",
		method: "GET",
		params: { conditions: JSON.stringify(found) },
	})
})

test("refresh asks again about a condition already answered", async () => {
	frappeRequest.mockClear()
	frappeRequest.mockResolvedValue([{ error: null, unknown_names: [] }])
	const found = [{ doctype: "Comment", condition: 'comment_typ == "Comment"' }]

	expect(await loadStartConditionResults(found, { refresh: true })).toBe(true)

	expect(frappeRequest).toHaveBeenCalledTimes(1)
})
