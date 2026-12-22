// Copyright (c) 2026, one-fm and contributors
// The session user's past Logix chats on one Script Task, latest activity first, a page at a time.

import { ref } from "vue";
import { frappeRequest } from "frappe-ui";

const LIST_URL = "/api/method/processa.api.logix_threads.list_threads";
export const THREADS_PAGE = 20;

const __ = typeof globalThis.window?.__ === "function" ? globalThis.window.__ : (s) => s;

// The server sends first_message only for an untitled thread, so it comes first.
export function threadLabel(thread) {
	return thread.first_message || thread.title || __("New chat");
}

// A later page can repeat a thread that moved while paging; the first copy stays.
export function mergeThreads(current, page) {
	const seen = new Set(current.map((thread) => thread.name));
	return [...current, ...page.filter((thread) => !seen.has(thread.name))];
}

// scope() returns { processModel, scriptTaskId }; with either missing there is nothing to list.
export function useLogixThreads(scope) {
	const threads = ref([]);
	const loading = ref(false);
	const error = ref("");
	const hasMore = ref(false);
	let generation = 0;

	async function load(more) {
		const { processModel, scriptTaskId } = scope() || {};
		const run = ++generation; // a newer load wins over an older one still in flight
		if (!processModel || !scriptTaskId) {
			threads.value = [];
			hasMore.value = false;
			return;
		}
		loading.value = true;
		error.value = "";
		try {
			const rows = (await frappeRequest({
				url: LIST_URL,
				params: {
					process_model: processModel,
					script_task_id: scriptTaskId,
					start: more ? threads.value.length : 0,
					page_length: THREADS_PAGE,
				},
			})) || [];
			if (run !== generation) return;
			threads.value = more ? mergeThreads(threads.value, rows) : rows;
			hasMore.value = rows.length === THREADS_PAGE;
		} catch (e) {
			if (run === generation) error.value = e?.messages?.[0] || e?.message || __("Could not load past chats");
		} finally {
			if (run === generation) loading.value = false;
		}
	}

	return { threads, loading, error, hasMore, reload: () => load(false), loadMore: () => load(true) };
}
