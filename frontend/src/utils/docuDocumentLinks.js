import { frappeRequest } from "frappe-ui";

// The API Server Script the document links patch installs; it sits outside the processa.api.docu module.
const DOCUMENT_LINKS_URL = "/api/method/docu_document_links";

export const emptyLink = () => ({
	link_doctype: "",
	link_fieldname: "",
	group: "",
	parent_doctype: "",
	table_fieldname: "",
});

export function normalizeLink(row) {
	const out = emptyLink();
	for (const key of Object.keys(out)) out[key] = (row?.[key] || "").toString().trim();
	return out;
}

// A row left blank is not a connection; the others are sent as they stand.
export function filledLinks(rows) {
	return rows.map(normalizeLink).filter((r) => r.link_doctype || r.link_fieldname);
}

// Puts the saved connections onto an IR read from the server.
export async function mergeDocumentLinks(doctype, ir) {
	const res = await frappeRequest({ url: DOCUMENT_LINKS_URL, params: { doctype } });
	ir.links = res?.links || [];
}

// Throws the server's reason when a connection does not point back; otherwise returns what would change.
export async function previewDocumentLinks(doctype, rows) {
	const res = await frappeRequest({
		url: DOCUMENT_LINKS_URL,
		method: "POST",
		params: { doctype, links: JSON.stringify(filledLinks(rows)) },
	});
	return res?.preview || [];
}

// Saves the connections; returns the DocType's modified stamp.
export async function saveDocumentLinks(doctype, rows) {
	const res = await frappeRequest({
		url: DOCUMENT_LINKS_URL,
		method: "POST",
		params: { doctype, links: JSON.stringify(filledLinks(rows)), confirm: 1 },
	});
	return res?.modified || "";
}
