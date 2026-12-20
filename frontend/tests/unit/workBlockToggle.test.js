import { test } from "vitest"
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"
import { join } from "node:path"

// The frontend has no component harness, so these read the single-file components as text.
const here = fileURLToPath(new URL("../../src/components/Chat/", import.meta.url))
const workBlock = readFileSync(join(here, "WorkBlock/WorkBlock.vue"), "utf8")
const chat = readFileSync(join(here, "AgentChatPanel/AgentChatPanel.vue"), "utf8")

test("the work block never assigns to its block prop", () => {
	assert.doesNotMatch(workBlock, /block\.collapsed\s*=[^=]/)
})

test("clicking the header asks the parent to toggle instead", () => {
	assert.match(workBlock, /defineEmits\(\["toggle"\]\)/)
	assert.match(workBlock, /@click="emit\('toggle'\)"/)
})

test("the chat panel flips collapsed on the block it owns", () => {
	assert.match(chat, /<WorkBlock[^>]*@toggle="item\.block\.collapsed = !item\.block\.collapsed"/)
})
