import { test } from "vitest"
import assert from "node:assert/strict"
import { heatFor, flowHeatFor } from "@/components/Instances/BpmnDiagramViewer/heat.js"

test("a shape that ran zero or one time has no heat", () => {
	assert.equal(heatFor(0), null)
	assert.equal(heatFor(1), null)
})

test("count 2 is level 2, 3 is level 3, 4 and above is level 4", () => {
	assert.equal(heatFor(2).level, 2)
	assert.equal(heatFor(3).level, 3)
	assert.equal(heatFor(4).level, 4)
	assert.equal(heatFor(9).level, 4)
})

test("the level depends on the count alone, not on any other count", () => {
	assert.equal(heatFor.length, 1)
	// A stray second argument (the old maxFreq) must change nothing.
	for (const other of [1, 2, 5, 50]) {
		assert.equal(heatFor(2, other).level, 2)
		assert.equal(heatFor(3, other).level, 3)
		assert.equal(heatFor(4, other).level, 4)
	}
})

test("the badge class follows the level", () => {
	assert.equal(heatFor(2).badgeClass, "heatmap-badge heat-2")
	assert.equal(heatFor(3).badgeClass, "heatmap-badge heat-3")
	assert.equal(heatFor(4).badgeClass, "heatmap-badge heat-4")
	assert.equal(heatFor(9).badgeClass, "heatmap-badge heat-4")
})

test("a flow with an end that ran once or never has no heat", () => {
	assert.equal(flowHeatFor(1, 5), null)
	assert.equal(flowHeatFor(5, 1), null)
	assert.equal(flowHeatFor(0, 3), null)
})

test("a repeated flow takes the heat of the less-run of its two ends", () => {
	assert.equal(flowHeatFor(2, 2).level, 2)
	assert.equal(flowHeatFor(3, 2).level, 2)
	assert.equal(flowHeatFor(2, 3).level, 2)
	assert.equal(flowHeatFor(3, 3).level, 3)
	assert.equal(flowHeatFor(15, 29).level, 4)
})
