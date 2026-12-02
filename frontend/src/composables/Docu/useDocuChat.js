import { computed } from "vue";
import { frappeRequest } from "frappe-ui";
import { serverMessage } from "@/utils/serverMessage.js";
import { DOCU_API } from "@/utils/docuApi";
import { previewDocumentLinks } from "@/utils/docuDocumentLinks";

export function useDocuChat({ props, dtName, dtApp, dtModule, loadIr, baseModified, autosave }) {
	const { saveNotes, childChanges, childTables, saveError, saveState } = autosave;

	const docuTurnContext = computed(() => ({
		doctype: dtName.value || props.doctype || "",
		target_app: dtApp.value || "",
		target_module: dtModule.value || "",
		process_context: props.processContext || null,
	}));

	const hostContextLine = computed(() =>
		props.doctype
			? `Happy to help with changes to **${props.doctype}** doctype. How would you like me to assist in redefining it or its fields?`
			: "",
	);

	function onDocuCardAction({ name, action, value, confirm, fail }) {
		if (name === "onefm.doctype_schema" && action === "apply-schema") {
			if (!value.doctype_ir) {
				fail("The proposed form was empty, so nothing was applied.");
				return;
			}
			try {
				// A card built on an older copy of the form must not save over a newer one.
				if (value.base_modified) baseModified.value = value.base_modified;
				loadIr(value.doctype_ir);
				loadChildChanges(value.doctype_ir);
				confirm();
			} catch (e) {
				fail(serverMessage(e));
			}
		}
		if (name === "onefm.script_diff" && action === "apply-script")
			applyFormScript(value, confirm, fail);
	}

	async function applyFormScript({ apply_target: doctype, modified_script: script }, confirm, fail) {
		try {
			saveNotes.value = await frappeRequest({
				url: `${DOCU_API}apply_client_script`,
				method: "POST",
				params: { doctype, script },
			});
			confirm();
		} catch (e) {
			fail(serverMessage(e));
		}
	}

	async function loadChildChanges(ir) {
		childChanges.value = [];
		try {
			const res = await frappeRequest({
				url: `${DOCU_API}preview_doctype`,
				params: { ir: JSON.stringify(ir) },
			});
			const connections = ir.links?.length
				? await previewDocumentLinks(ir.doctype_name, ir.links)
				: [];
			childChanges.value = [
				...(res?.child_changes || []).map((c) => `${c.table}: ${c.lines.join(" ")}`),
				...connections,
				...(res?.warnings || []),
				...(res?.seed_total
					? [`${res.seed_total} seed record(s): ${res.seed_new} new, ${res.seed_existing} already there.`]
					: []),
			];
			childTables.value = res?.child_tables_preview || [];
		} catch (e) {
			saveError.value = serverMessage(e);
			saveState.value = "error";
		}
	}

	return { docuTurnContext, hostContextLine, onDocuCardAction, loadChildChanges };
}
