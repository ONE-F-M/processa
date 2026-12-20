// Copyright (c) 2026, one-fm and contributors
// The ProsAlly conversation to reopen on a diagram, looked up before the chat mounts.

import { onMounted, ref } from "vue";
import { frappeRequest } from "frappe-ui";

export function useResumedConversation({ processName, diagramName }) {
	const conversation = ref("");
	const ready = ref(false);

	onMounted(async () => {
		try {
			if (processName() && diagramName()) {
				const found = await frappeRequest({
					url: "/api/method/processa.api.prosally_chat.resume_conversation",
					params: { process: processName(), diagram: diagramName() },
				});
				conversation.value = found?.conversation || "";
			}
		} finally {
			ready.value = true;
		}
	});

	return { conversation, ready };
}
