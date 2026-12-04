/** Properties panel entries for a Service Task with Service Type Send Message. */

import { useService } from "bpmn-js-properties-panel";
import { getBusinessObject } from "bpmn-js/lib/util/ModelUtil";
import { h } from "preact";

import { RecordPickerField } from "../shared/RecordPickerField";

export const SEND_MESSAGE_ATTRS = ["messageName", "messageTargetDoctype", "messageTargetName", "messagePayloadRows"];

export function sendMessageEntries(element) {
	return [
		{ id: "spiffworkflow-messageName", element, component: MessageNameComponent },
		{ id: "spiffworkflow-messageTargetDoctype", element, component: TargetDoctypeComponent },
		{ id: "spiffworkflow-messageTargetName", element, component: TargetNameComponent },
		{ id: "spiffworkflow-messagePayloadRows", element, component: DataRowsComponent },
	];
}

const getAttr = (bo, name) => bo.get(`spiffworkflow:${name}`) ?? "";

/** Writes one attribute, removing it when the value is empty. */
function useSave(element, name) {
	const modeling = useService("modeling");
	const bo = getBusinessObject(element);
	return (value) => modeling.updateModdleProperties(element, bo, { [`spiffworkflow:${name}`]: value || undefined });
}

function TextField({ id, label, value, hint, onSave }) {
	return h(
		"div",
		{ class: "bio-properties-panel-entry", "data-entry-id": id },
		h("div", { class: "bio-properties-panel-textfield" }, [
			h("label", { class: "bio-properties-panel-label", for: id }, label),
			h("input", {
				id,
				type: "text",
				class: "bio-properties-panel-input",
				value,
				onChange: (event) => onSave(event.target.value.trim()),
			}),
			hint && h("div", { class: "bpmn-frappe-hint" }, hint),
		])
	);
}

function MessageNameComponent({ element, id }) {
	const translate = useService("translate");
	return h(TextField, {
		id,
		label: translate("Message"),
		value: getAttr(getBusinessObject(element), "messageName"),
		onSave: useSave(element, "messageName"),
	});
}

function TargetDoctypeComponent({ element, id }) {
	const translate = useService("translate");
	return h(RecordPickerField, {
		id,
		label: translate("Target DocType"),
		value: getAttr(getBusinessObject(element), "messageTargetDoctype"),
		onChange: useSave(element, "messageTargetDoctype"),
		valueField: "name",
		renderOption: (option) => option.name,
	});
}

function TargetNameComponent({ element, id }) {
	const translate = useService("translate");
	return h(TextField, {
		id,
		label: translate("Target Name"),
		value: getAttr(getBusinessObject(element), "messageTargetName"),
		hint: translate("Jinja, for example {{ conversation }}"),
		onSave: useSave(element, "messageTargetName"),
	});
}

/** The saved data rows, or none when the attribute is missing or not a JSON list. */
export function parseRows(stored) {
	try {
		const rows = JSON.parse(stored || "[]");
		return Array.isArray(rows) ? rows.map((row) => ({ key: row?.key || "", value: row?.value || "" })) : [];
	} catch {
		return [];
	}
}

function DataRowsComponent({ element, id }) {
	const translate = useService("translate");
	const save = useSave(element, "messagePayloadRows");
	const rows = parseRows(getAttr(getBusinessObject(element), "messagePayloadRows"));

	const saveRows = (next) => save(next.length ? JSON.stringify(next) : "");
	const setCell = (index, cell, value) =>
		saveRows(rows.map((row, i) => (i === index ? { ...row, [cell]: value } : row)));

	return h("div", { class: "bio-properties-panel-entry", "data-entry-id": id }, [
		h("label", { class: "bio-properties-panel-label" }, translate("Data")),
		h("div", { class: "bpmn-field-rows" }, [
			...rows.map((row, index) =>
				h("div", { key: index, class: "bpmn-field-row bpmn-message-row" }, [
					h("input", {
						type: "text",
						class: "bio-properties-panel-input bpmn-field-row-value",
						value: row.key,
						placeholder: translate("Key"),
						"aria-label": translate("Key"),
						onChange: (event) => setCell(index, "key", event.target.value.trim()),
					}),
					h("input", {
						type: "text",
						class: "bio-properties-panel-input bpmn-field-row-value",
						value: row.value,
						placeholder: translate("Value or {{ field }}"),
						"aria-label": translate("Value"),
						onChange: (event) => setCell(index, "value", event.target.value),
					}),
					h(
						"button",
						{
							type: "button",
							class: "bpmn-tag-remove",
							title: translate("Remove row"),
							"aria-label": translate("Remove row"),
							onClick: () => saveRows(rows.filter((_, i) => i !== index)),
						},
						"×"
					),
				])
			),
			h(
				"button",
				{ type: "button", class: "bpmn-add-row-btn", onClick: () => saveRows([...rows, { key: "", value: "" }]) },
				`+ ${translate("Add Data")}`
			),
		]),
	]);
}
