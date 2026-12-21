import { ref } from "vue";
import { frappeRequest } from "frappe-ui";
import { THREADS_API } from "@/utils/docuApi";
import { serverMessage } from "@/utils/serverMessage.js";

export function useDocuThreads({ props }) {
	const threads = ref([]);
	const loading = ref(false);
	const error = ref("");
	const showList = ref(false);
	const conversation = ref("");
	const chatKey = ref(0);

	// The server returns only this user's threads on this DocType, latest first.
	async function loadThreads() {
		if (!props.doctype) return;
		loading.value = true;
		error.value = "";
		try {
			const rows = await frappeRequest({
				url: `${THREADS_API}list_threads`,
				params: { doctype: props.doctype },
			});
			threads.value = Array.isArray(rows) ? rows : [];
		} catch (e) {
			threads.value = [];
			error.value = serverMessage(e);
		} finally {
			loading.value = false;
		}
	}

	async function showHistory() {
		showList.value = true;
		await loadThreads();
	}

	// A DocType with no threads goes straight to an empty chat.
	async function initThreads() {
		await loadThreads();
		showList.value = threads.value.length > 0;
	}

	function openThread(name) {
		conversation.value = name;
		chatKey.value += 1;
		showList.value = false;
	}

	function startThread() {
		openThread("");
	}

	function onConversation(name) {
		conversation.value = name;
	}

	return {
		threads,
		loading,
		error,
		showList,
		conversation,
		chatKey,
		initThreads,
		showHistory,
		openThread,
		startThread,
		onConversation,
		loadThreads,
	};
}
