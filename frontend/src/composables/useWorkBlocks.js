// Copyright (c) 2026, one-fm and contributors
// Work blocks in the ProsAlly transcript: delegated Logix and Docu turns from realtime, ProsAlly's own from the stream.

import { onBeforeUnmount, onMounted, reactive, watch } from "vue";
import { cardItems } from "@/utils/delegatedCards";
import { stampNow } from "@/utils/showsTime";
import { applyRecord, collapseFinished, delegatedBlock, newBlock, recordFromStream } from "@/utils/workBlocks";

const DELEGATED_EVENT = "processa_delegated_event";
const OWN_AGENT = "prosally_agent";

const __ = (window.__ && typeof window.__ === "function") ? window.__ : (s) => s;

export function useWorkBlocks({ items, conversationName, busy, status, errorMessage, agentId, scrollDown }) {
	const enabled = agentId === OWN_AGENT;
	let own = null;

	const blocks = () => items.value.filter((i) => i.kind === "work").map((i) => i.block);

	function add(block) {
		collapseFinished(blocks(), block.id);
		items.value.push({ kind: "work", block });
	}

	function onDelegated(message) {
		if (!enabled || !message?.event || message.conversation !== conversationName.value) return;
		if (message.event.kind === "cards") {
			items.value.push(...cardItems({ task: message.task, proposals: message.event.proposals, ts: stampNow() }));
			scrollDown();
			return;
		}
		let block = blocks().find((b) => b.id === message.task);
		if (!block) {
			block = reactive(delegatedBlock(message));
			add(block);
		}
		applyRecord(block, message.event);
		scrollDown();
	}

	function onStreamEvent(event) {
		if (!enabled) return;
		const record = recordFromStream(event);
		if (!record) return;
		if (!own) {
			own = reactive(newBlock({ id: `own-${Date.now()}`, agent: OWN_AGENT, title: __("Working on your request") }));
			add(own);
		}
		applyRecord(own, record);
		scrollDown();
	}

	watch(busy, (running) => {
		if (running || !own) return;
		const failed = status.value === "error";
		applyRecord(
			own,
			failed
				? { kind: "status", state: "failed", reason: errorMessage.value }
				: { kind: "status", state: "done", elapsedMs: Date.now() - own.startedAt },
		);
		own = null;
	});

	onMounted(() => window.frappe?.realtime?.on(DELEGATED_EVENT, onDelegated));
	onBeforeUnmount(() => window.frappe?.realtime?.off(DELEGATED_EVENT, onDelegated));

	return { onStreamEvent };
}
