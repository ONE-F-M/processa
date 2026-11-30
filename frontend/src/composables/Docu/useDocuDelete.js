import { computed, ref } from "vue";
import { frappeRequest } from "frappe-ui";
import { serverMessage } from "@/utils/serverMessage.js";

// Served by the API Server Scripts 'Docu: Preview Delete' and 'Docu: Delete Doctype' (no backend code).
// Read-only: what deleting this DocType would lose, and whether the server will allow it.
export function previewDeleteApi(doctype) {
	return frappeRequest({ url: "/api/method/docu_preview_delete", params: { doctype } });
}

// confirm=1 is the 'Confirm data loss' step; the server refuses without it.
export function deleteDoctypeApi(doctype, confirm) {
	return frappeRequest({
		url: "/api/method/docu_delete_doctype",
		method: "POST",
		params: { doctype, confirm: confirm ? 1 : 0 },
	});
}

// Every reference that blocks the delete, as one line each. `t` is the translator.
export function referenceLines(preview, t = (s) => s) {
	const links = (preview?.link_fields || []).map((r) =>
		t("{0} field “{1}” in {2}")
			.replace("{0}", r.fieldtype)
			.replace("{1}", r.label || r.fieldname)
			.replace("{2}", r.doctype),
	);
	const processes = (preview?.process_references || []).map((r) =>
		t("{0} {1} (listed through {2})")
			.replace("{0}", r.type)
			.replace("{1}", r.name)
			.replace("{2}", r.via),
	);
	return [...links, ...processes];
}

export function useDocuDelete({ onDeleted } = {}) {
	const preview = ref(null);
	const loading = ref(false);
	const loadError = ref("");
	const deleting = ref(false);
	const deleteError = ref("");
	const confirmed = ref(false);

	// Only a preview the server marked deletable, and only once the user has confirmed the data loss.
	const deletable = computed(() => Boolean(preview.value?.deletable));
	const canDelete = computed(() => deletable.value && confirmed.value && !deleting.value);

	function reset() {
		preview.value = null;
		loadError.value = "";
		deleteError.value = "";
		confirmed.value = false;
	}

	async function loadPreview(doctype) {
		reset();
		loading.value = true;
		try {
			preview.value = await previewDeleteApi(doctype);
		} catch (e) {
			loadError.value = serverMessage(e);
		} finally {
			loading.value = false;
		}
	}

	async function confirmDelete(doctype) {
		if (!canDelete.value) return false;
		deleting.value = true;
		deleteError.value = "";
		try {
			const res = await deleteDoctypeApi(doctype, confirmed.value);
			if (onDeleted) onDeleted(res);
			return true;
		} catch (e) {
			// The server's refusal names every reference; show it as it is.
			deleteError.value = serverMessage(e);
			return false;
		} finally {
			deleting.value = false;
		}
	}

	return {
		preview,
		loading,
		loadError,
		deleting,
		deleteError,
		confirmed,
		deletable,
		canDelete,
		loadPreview,
		confirmDelete,
		reset,
	};
}
