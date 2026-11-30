import { frappeRequest } from "frappe-ui";

// The API Server Script the link_filters patch installs; it sits outside the processa.api.docu module.
const LINK_FILTERS_URL = "/api/method/docu_link_filters";

export const LINK_FILTER_OPERATORS = [
	"=",
	"!=",
	">",
	"<",
	">=",
	"<=",
	"like",
	"not like",
	"in",
	"not in",
	"is",
	"between",
];

// A field's link_filters is JSON text: [["Employee", "status", "=", "Active"]].
export function parseLinkFilters(text) {
	try {
		const rows = JSON.parse(text || "[]");
		return Array.isArray(rows) ? rows : [];
	} catch {
		return []; // the server refuses the text on save; the editor just shows no rows
	}
}

export function stringifyLinkFilters(rows) {
	return rows.length ? JSON.stringify(rows) : "";
}

// A Link field whose IR says nothing about link_filters (an agent reply may leave it out) keeps the saved ones.
function linkFields(fields) {
	return fields.filter(
		(f) => f.fieldtype === "Link" && f.fieldname && f.link_filters !== undefined,
	);
}

function changesOf(fields) {
	return JSON.stringify(
		linkFields(fields).map((f) => ({
			fieldname: f.fieldname,
			options: f.options || "",
			link_filters: f.link_filters || "",
		})),
	);
}

// Puts each saved filter onto its Link field in an IR read from the server.
export async function mergeLinkFilters(doctype, ir) {
	const res = await frappeRequest({ url: LINK_FILTERS_URL, params: { doctype } });
	for (const f of ir.fields || [])
		if (f.fieldtype === "Link") f.link_filters = res?.filters?.[f.fieldname] || "";
}

// Throws the server's reason when a filter names a field its target does not have.
export async function checkLinkFilters(doctype, fields) {
	if (!linkFields(fields).some((f) => f.link_filters)) return;
	await frappeRequest({
		url: LINK_FILTERS_URL,
		method: "POST",
		params: { doctype, changes: changesOf(fields) },
	});
}

// Saves the filters of the DocType's Link fields; returns its modified stamp, or "" when there was nothing to save.
export async function saveLinkFilters(doctype, fields) {
	if (!linkFields(fields).length) return "";
	const res = await frappeRequest({
		url: LINK_FILTERS_URL,
		method: "POST",
		params: { doctype, changes: changesOf(fields), confirm: 1 },
	});
	return res?.modified || "";
}
