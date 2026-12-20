// Copyright (c) 2026, one-fm and contributors
// Saves what the user did with a card on the reply that carries it, so a reopened chat shows it.

import { watch } from "vue";
import { frappeRequest } from "frappe-ui";

const TEMPORARY = "restored";
const SAVE_REPLY = "/api/method/processa.api.prosally_chat.set_card_state";
const SAVE_DELEGATED = "/api/method/processa.api.prosally_cards.set_delegated_card_state";

// The reply a card belongs to and its place among that reply's cards of the same name.
function locate(items, index) {
	const card = items[index];
	if (card.task) return { task: card.task, ordinal: card.ordinal };
	let message = card.message || "";
	let first = card.message ? index : -1;
	for (let i = index; !message && i >= 0; i--) {
		if (items[i].kind === "agent" && items[i].message) {
			message = items[i].message;
			first = i;
		}
	}
	if (!message) return null;
	const ordinal = items.slice(first, index).filter((i) => i.kind === "custom" && i.name === card.name).length;
	return { message, ordinal };
}

export function useCardStates({ items }) {
	const saved = new WeakSet();

	watch(
		() => items.value.map((i) => (i.kind === "custom" ? i.doneAction : "")).join("|"),
		() => {
			items.value.forEach((item, index) => {
				const action = item.doneAction;
				if (item.kind !== "custom" || !action || action === TEMPORARY || item.restored || saved.has(item)) return;
				const place = locate(items.value, index);
				if (!place) return;
				saved.add(item);
				frappeRequest({
					url: place.task ? SAVE_DELEGATED : SAVE_REPLY,
					method: "POST",
					params: { ...place, name: item.name, action },
				});
			});
		},
	);
}
