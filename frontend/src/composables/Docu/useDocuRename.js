import { computed, ref, watch } from "vue";
import { frappeRequest } from "frappe-ui";
import { serverMessage } from "@/utils/serverMessage.js";
import { DOCU_API } from "@/utils/docuApi";

// The API Server Scripts the rename patches install; they sit outside the processa.api.docu module.
const PREVIEW_URL = "/api/method/docu_preview_rename";
const RENAME_URL = "/api/method/docu_rename_doctype";
const STATUS_URL = "/api/method/docu_rename_status";
const PREVIEW_DELAY = 400;
const POLL_DELAY = 3000;
const POLL_LIMIT = 20 * 60 * 1000;

function sleep(ms) {
	return new Promise((resolve) => setTimeout(resolve, ms));
}

export function useDocuRename({ dtName, appliedName, baseModified, flushAutosave, emit }) {
	const renameOpen = ref(false);
	const oldName = ref("");
	const newName = ref("");
	const blocked = ref(""); // why this form cannot be renamed at all, known before a new name is typed
	const problems = ref([]);
	const references = ref([]);
	const previewedFor = ref(""); // the new name the lists above were fetched for
	const renameBusy = ref(false);
	const renameError = ref("");
	let timer = null;
	let latest = 0;

	const usedIn = computed(() => references.value.filter((row) => row.count > 0));
	const canConfirm = computed(() => {
		const name = newName.value.trim();
		return (
			!blocked.value &&
			!renameBusy.value &&
			!!name &&
			name !== oldName.value &&
			previewedFor.value === name &&
			!problems.value.length
		);
	});

	async function openRename() {
		oldName.value = dtName.value.trim();
		newName.value = "";
		problems.value = [];
		references.value = [];
		previewedFor.value = "";
		renameError.value = "";
		blocked.value = "";
		renameOpen.value = true;
		try {
			await flushAutosave(); // so the form being renamed is the form as it now is
			const res = await frappeRequest({
				url: `${DOCU_API}check_doctype_exists`,
				params: { doctype: oldName.value },
			});
			if (!res?.exists) blocked.value = "Save this form first: it does not exist yet.";
			else if (!res.custom) blocked.value = "A standard DocType cannot be renamed.";
		} catch (e) {
			blocked.value = serverMessage(e);
		}
	}

	function closeRename() {
		clearTimeout(timer);
		latest++;
		renameOpen.value = false;
	}

	async function runPreview() {
		const name = newName.value.trim();
		const id = ++latest;
		if (!name) return;
		try {
			const res = await frappeRequest({
				url: PREVIEW_URL,
				params: { old: oldName.value, new: name },
			});
			if (id !== latest) return;
			problems.value = res?.problems || [];
			references.value = res?.references || [];
		} catch (e) {
			if (id !== latest) return;
			problems.value = [serverMessage(e)];
			references.value = [];
		}
		previewedFor.value = name;
	}

	// Preview as the person types, once they pause; a slower, older answer is dropped.
	watch(newName, () => {
		clearTimeout(timer);
		previewedFor.value = "";
		problems.value = [];
		references.value = [];
		timer = setTimeout(runPreview, PREVIEW_DELAY);
	});

	// The rename runs as a background job; ask for its state until it is done or has failed.
	async function waitForRename(name, started) {
		const deadline = Date.now() + POLL_LIMIT;
		while (Date.now() < deadline) {
			await sleep(POLL_DELAY);
			const res = await frappeRequest({
				url: STATUS_URL,
				params: { old: oldName.value, new: name, since: started },
			});
			if (res.status === "done") return res;
			if (res.status === "failed") throw new Error(res.message);
		}
		throw new Error("The rename is still running. Check the form again in a few minutes.");
	}

	async function confirmRename() {
		if (!canConfirm.value) return;
		renameBusy.value = true;
		renameError.value = "";
		const name = newName.value.trim();
		try {
			const queued = await frappeRequest({
				url: RENAME_URL,
				method: "POST",
				params: { old: oldName.value, new: name, confirm: 1 },
			});
			const res = await waitForRename(name, queued.started);
			try {
				localStorage.removeItem(`docu-unsaved:${oldName.value}`);
			} catch {
				/* a browser that keeps nothing has nothing to clear */
			}
			dtName.value = res.name;
			appliedName.value = res.name;
			baseModified.value = res.modified || "";
			emit("applied", res.name); // write the new DocType name onto the shape, so the process map follows
			closeRename();
		} catch (e) {
			renameError.value = serverMessage(e);
		} finally {
			renameBusy.value = false;
		}
	}

	return {
		renameOpen,
		oldName,
		newName,
		blocked,
		problems,
		usedIn,
		renameBusy,
		renameError,
		canConfirm,
		openRename,
		closeRename,
		confirmRename,
	};
}
