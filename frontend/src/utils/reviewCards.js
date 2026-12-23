// Copyright (c) 2026, one-fm and contributors
// What a card in the ProsAlly chat says once the person has acted on it.

const DONE_TEXT = {
	"apply-script": "Applied",
	"apply-schema": "Applied",
	"apply-field-changes": "Applied",
	"change-requested": "Change request sent to the owner",
	correct: "Replaced",
	reject: "Rejected",
};

export function reviewDoneText(action) {
	return DONE_TEXT[action] || "";
}
