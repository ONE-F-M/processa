// Copyright (c) 2026, one-fm and contributors
// What the cards of delegated steps do in the ProsAlly chat: apply through the existing save paths, correct, reject.

import { frappeRequest } from "frappe-ui";
import { DOCU_API } from "@/utils/docuApi";
import { serverMessage } from "@/utils/serverMessage.js";
import { stampNow } from "@/utils/showsTime";

export const CARD_HOST = Symbol("prosally-card-host");

const API = "/api/method/processa.api.";
const USED_DOCTYPE =
	/\b(?:\w+:)?(?:triggerDoctype|targetDoctype|serviceTargetDoctype|emailDoctype|updateFieldDoctype|pushDoctype)="([^"]+)"/g;

// The Server Script a script card saves: the one it modifies, else the one the agent named, else one named for the step.
export function scriptNameFor(value) {
	return value.apply_target || value.suggested_name || value.step_id || "";
}

// What a form card does with the answer of apply_doctype: finish as applied or requested, or say what is still needed.
export function formOutcome(result) {
	switch (result?.status) {
		case "applied":
			return { action: "apply-schema" };
		case "pending_approval":
			return { action: "change-requested" };
		case "needs_placement":
			return { notice: result.message, placement: true };
		case "needs_listing_decision":
			return { notice: result.message || "Say where this form should be listed for this process." };
		default:
			return { notice: "The form was not applied." };
	}
}

export function useProsAllyCards({ process, getCanvasXml, linkScript }) {
	async function applyScript(value) {
		if (!value.step_id) throw new Error("This script does not say which step it is for.");
		const modifies = value.mode === "MODIFY" && value.apply_target;
		const saved = await frappeRequest({
			url: `${API}server_scripts.${modifies ? "update" : "create"}_server_script`,
			params: modifies
				? { script_name: value.apply_target, script: value.modified_script }
				: { script_name: scriptNameFor(value), script_type: "API", script: value.modified_script },
		});
		const name = saved?.name || scriptNameFor(value);
		if (!linkScript(value.step_id, name)) throw new Error("That step is not on the diagram any more.");
		return name;
	}

	function applyForm(doctypeIr, { app, module }) {
		const ir = { ...doctypeIr, ...(app && module ? { app, module } : {}) };
		return frappeRequest({ url: `${DOCU_API}apply_doctype`, method: "POST", params: { ir: JSON.stringify(ir) } });
	}

	function applyFields({ doctype, changes }) {
		return frappeRequest({
			url: `${API}prosally_cards.apply_field_changes`,
			method: "POST",
			params: { doctype, changes: JSON.stringify(changes) },
		});
	}

	async function defaultPlacement() {
		const xml = (await getCanvasXml?.()) || "";
		const used = [...new Set([...xml.matchAll(USED_DOCTYPE)].map((m) => m[1]))];
		if (!used.length) return { app: "", module: "" };
		return frappeRequest({ url: `${API}prosally_cards.default_placement`, params: { doctypes: JSON.stringify(used) } });
	}

	const apps = () => frappeRequest({ url: `${DOCU_API}list_apps` });
	const modules = (app) => frappeRequest({ url: `${DOCU_API}list_modules`, params: { app } });

	// Cards save their own changes, so a finished apply only confirms; a correction goes to the step's agent.
	async function onCardAction({ name, action, payload, item, confirm, fail, push }) {
		if (action === "correct") {
			try {
				await frappeRequest({
					url: `${API}prosally_cards.correct_card`,
					method: "POST",
					params: { task: item.task, name, ordinal: item.ordinal, text: payload.text, label: payload.label },
				});
				push({ kind: "user", text: `${payload.label}: ${payload.text}`, ts: stampNow() });
				confirm();
			} catch (e) {
				fail(serverMessage(e));
			}
		} else if (action.startsWith("apply-")) {
			confirm();
		}
	}

	const host = { process, applyScript, applyForm, applyFields, defaultPlacement, apps, modules };
	return { host, onCardAction };
}
