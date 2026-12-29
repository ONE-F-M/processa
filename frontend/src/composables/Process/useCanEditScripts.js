import { ref } from "vue";
import { frappeRequest } from "frappe-ui";

const canEditScripts = ref(false);
let loading = null;

// False until the server answers, so the editor starts locked.
export function useCanEditScripts() {
	loading ??= frappeRequest({ url: "/api/method/processa.api.server_scripts.can_edit_scripts" })
		.then((allowed) => (canEditScripts.value = !!allowed))
		.catch(() => (loading = null));
	return canEditScripts;
}
