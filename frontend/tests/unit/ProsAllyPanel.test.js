import { test } from "vitest"
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"
import { dirname, join } from "node:path"

// The frontend has no component harness (see chat/cardExpand.test.mjs), so
// these read the single-file components as text. The staging logic is small,
// so the script block of ProsAllyPanel is also executed against a stand-in
// for Vue's ref/computed, which checks what a turn would actually carry.
const here = fileURLToPath(new URL("../../src/components/", import.meta.url))
const source = (path) => readFileSync(join(here, path), "utf8")
const panel = source("ProsAlly/ProsAllyPanel/ProsAllyPanel.vue")
const chat = source("Chat/AgentChatPanel/AgentChatPanel.vue")

// The panel's choice/turn handlers, lifted from the real <script setup>.
function mountLogic() {
	const script = panel.match(/<script setup>([\s\S]*?)<\/script>/)[1]
	const body = script
		.replace(/^import .*$/gm, "")
		.replace(/const props = defineProps\([\s\S]*?\n\}\);/, "const props = { processName: 'P', diagramName: 'D', getCanvasXml: null };")
		.replace(/const emit = defineEmits\(.*\);/, "const emit = () => {};")
	const factory = new Function(
		"ref",
		"computed",
		"window",
		"defineExpose",
		"useResumedConversation",
		"provide",
		"useProsAllyCards",
		"CARD_HOST",
		"useProsAllyThreads",
		"watch",
		`${body}\nreturn { confirmedAction, turnContext, onChoice, onTurnSent, onTurnComplete, answering, onCardAction, chat };`,
	)
	const ref = (value) => ({ value })
	const computed = (fn) => ({ get value() { return fn() } })
	const resumed = () => ({ conversation: ref(""), ready: ref(true) })
	const threads = () => ({ threads: ref([]), loading: ref(false), error: ref(""), hasMore: ref(false), reload() {}, loadMore() {} })
	const watchers = []
	const watch = (_source, callback) => watchers.push(callback)
	const logic = factory(ref, computed, {}, () => {}, resumed, () => {}, () => ({ host: {} }), Symbol("host"), threads, watch)
	return { ...logic, watchers }
}

test("ProsAllyPanel clears confirmed_action when the turn that carried it is sent", () => {
	assert.match(panel, /@turn-sent="onTurnSent"/)
	// AgentChatPanel emits it after copying props.context, before streaming.
	const send = chat.slice(chat.indexOf("async function send("))
	const copied = send.indexOf("let turnContext = { ...props.context")
	const sentAt = send.indexOf('emit("turn-sent")')
	const streamAt = send.indexOf("streamAgentTurn({")
	assert.ok(copied > -1 && sentAt > copied && sentAt < streamAt)
	assert.match(chat, /defineEmits\(\[[^\]]*"turn-sent"/)
})

test("a real confirmation plus 'Yes, proceed' still sends confirmed_action on that turn", () => {
	const m = mountLogic()
	assert.equal(m.turnContext.value.confirmed_action, "")
	m.onChoice({ option: "Yes, proceed", actionIntent: "GENERATE_NEW" })
	// the context prop the panel copies in send() carries the approval
	assert.equal(m.turnContext.value.confirmed_action, "GENERATE_NEW")
})

test("after the confirmed send, a typed question goes without confirmed_action", () => {
	const m = mountLogic()
	m.onChoice({ option: "Yes, proceed", actionIntent: "GENERATE_NEW" })
	assert.equal(m.turnContext.value.confirmed_action, "GENERATE_NEW")
	// turn-sent fires once the context has been copied; the panel's handler clears it.
	m.onTurnSent()
	assert.equal(m.turnContext.value.confirmed_action, "")
	assert.equal(m.answering.value, true)
})

test("a dismissive option never stages a confirmation", () => {
	const m = mountLogic()
	m.onChoice({ option: "No, let me adjust", actionIntent: "GENERATE_NEW" })
	assert.equal(m.turnContext.value.confirmed_action, "")
})

test("a failed or timed-out turn also emits turn-complete, so the next request is clean", () => {
	assert.match(panel, /@turn-complete="onTurnComplete"/)
	const m = mountLogic()
	m.onChoice({ option: "Yes, proceed", actionIntent: "GENERATE_NEW" })
	m.onTurnSent()
	m.onChoice({ option: "Yes, proceed", actionIntent: "GENERATE_NEW" })
	m.onTurnComplete()
	assert.equal(m.turnContext.value.confirmed_action, "")
	assert.equal(m.answering.value, false)
	const onError = chat.slice(chat.indexOf("onError: (msg) => {"), chat.indexOf("onDone: () => {"))
	assert.match(onError, /sent\.failed = true/)
	assert.match(onError, /emit\("turn-complete"\)/)
	const onDone = chat.slice(chat.indexOf("onDone: () => {"), chat.indexOf("function handleEvent"))
	assert.match(onDone, /emit\("turn-complete"\)/)
})

test("choice buttons wrap inside the panel on a 390px phone and never cover the composer", () => {
	const opts = chat.match(/\.acp-card-opts \.acp-btn \{[^}]*\}/)[0]
	assert.match(opts, /height: auto/)
	assert.match(opts, /max-width: 100%/)
	assert.match(opts, /white-space: normal/)
	assert.match(chat, /\.acp-card-opts \{[^}]*flex-wrap: wrap/)
	const phone = chat.match(/@media \(max-width: 480px\) \{[\s\S]*?\n\}/)[0]
	assert.match(phone, /\.acp-card \{ width: 100%; \}/)
	assert.match(phone, /flex: 1 1 100%/)
})

test("each turn carries the lint findings the editor shows", () => {
	assert.match(panel, /getLintIssues: \{ type: Function, default: null \}/)
	assert.match(panel, /lint_issues: props\.getLintIssues \? await props\.getLintIssues\(\) : \[\]/)
	const editor = source("Editor/BpmnProsAlly/BpmnProsAlly.vue")
	assert.equal(editor.match(/:get-lint-issues="getLintIssues"/g).length, 2)
	assert.match(source("../composables/Editor/useEditorLint.js"), /flattenLintIssues\(linting\._formatIssues\(await linting\.lint\(\)\)\)/)
})

test("ProsAllyPanel exposes ask, which sends through the chat panel", () => {
	assert.match(panel, /defineExpose\(\{ ask \}\)/)
	assert.match(panel, /chat\.value\?\.send\(text\)/)
	assert.match(panel, /<AgentChatPanel\s+ref="chat"/)
})

test("an applied diagram is planned once the editor has saved it, and only once", () => {
	const logic = mountLogic()
	const sent = []
	logic.chat.value = { send: (text, context) => { sent.push([text, context]); logic.onTurnSent() } }
	const saveStatus = logic.watchers[0]
	saveStatus("Saved")
	assert.deepEqual(sent, [])
	logic.onCardAction({ name: "onefm.bpmn_preview", action: "apply-diagram", value: { bpmn_xml: "<x/>" }, confirm() {}, fail() {} })
	saveStatus("Saving...")
	assert.deepEqual(sent, [])
	saveStatus("Saved")
	saveStatus("Saved")
	assert.deepEqual(sent, [["Plan the work for every step", { confirmed_action: "BUILD_ALL" }]])
	const editor = source("Editor/BpmnProsAlly/BpmnProsAlly.vue")
	assert.equal(editor.match(/:save-status="saveStatus"/g).length, 2)
	assert.match(editor, /const saveStatus = toRef\(ed\.props, "saveStatusText"\)/)
})

test("the work plan table shows in the ProsAlly chat with its statuses as badges", () => {
	const registry = readFileSync(fileURLToPath(new URL("../../src/utils/cardRegistry.js", import.meta.url)), "utf8")
	const prosAlly = registry.slice(registry.indexOf("prosAllyCardRegistry"), registry.indexOf("export const cardRegistry"))
	assert.match(prosAlly, /"onefm\.table": DataTableCard/)
	const table = source("Chat/Primitives/DataTable/DataTable.vue")
	assert.match(table, /<Badge\s+v-if="col\.badge"/)
	assert.match(table, /\.prim-dt-scroll \{ overflow-x: auto; \}/)
})
