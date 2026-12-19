// Copyright (c) 2026, one-fm and contributors
// Work blocks in the ProsAlly transcript: delegated Logix and Docu turns from realtime, ProsAlly's own from the stream.

import { onBeforeUnmount, onMounted, reactive } from "vue";
import { applyRecord, collapseFinished, delegatedBlock, newBlock, recordFromStream } from "@/utils/workBlocks";

const DELEGATED_EVENT = "processa_delegated_event";
const OWN_AGENT = "prosally_agent";

export function useWorkBlocks({ items, conversation, enabled, scrollDown, title }) {
	const blocks = [];
	let own = null;

	function add(block) {
		collapseFinished(blocks, block.id);
		blocks.push(block);
		items.value.push({ kind: "work", block });
	}

	function onDelegated(message) {
		if (!enabled() || !message?.event || message.conversation !== conversation()) return;
		let block = blocks.find((b) => b.id === message.task);
		if (!block) {
			block = reactive(delegatedBlock(message));
			add(block);
		}
		applyRecord(block, message.event);
		scrollDown();
	}

	function onStreamEvent(event) {
		if (!enabled()) return;
		const record = recordFromStream(event);
		if (!record) return;
		if (!own) {
			own = reactive(newBlock({ id: `own-${Date.now()}`, agent: OWN_AGENT, title: title() }));
			add(own);
		}
		applyRecord(own, record);
		scrollDown();
	}

	function endOwnTurn(error = "") {
		if (!own) return;
		const status = error
			? { kind: "status", state: "failed", reason: error }
			: { kind: "status", state: "done", elapsedMs: Date.now() - own.startedAt };
		applyRecord(own, status);
		own = null;
	}

	onMounted(() => window.frappe?.realtime?.on(DELEGATED_EVENT, onDelegated));
	onBeforeUnmount(() => window.frappe?.realtime?.off(DELEGATED_EVENT, onDelegated));

	return { onStreamEvent, endOwnTurn };
}
