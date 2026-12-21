# Copyright (c) 2026, one-fm and contributors
"""The Docu field editor adds a field from plain wording and asks what to add when it has nothing to go on."""

from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from processa.patches.v1_0 import docu_adds_a_field_from_plain_wording as fix

# The live Field Property Editor prompt around the three anchors the patch edits.
PROMPT = (
	"Field type words: dropdown or select = Select, checkbox or tick box = Check, text = Data, "
	"link to X = Link with options X, table = Table.\n"
	"\nA dropdown (Select) needs its choices in options, one per line.\n"
	"\nRespond with ONLY a JSON object:\n"
	'{"operations": [ ... ]}\n'
	"When the user asks to add a field whose label is already in the list, still return the add_field operation.\n"
	'Return {"operations": []} when the request names no field or section you can find.\n'
)
# The live edit script around the empty-result reply.
SCRIPT = (
	"    if not _props and not _schema_ops:\n"
	'        reply = frappe._("I couldn\'t find that field or section on {0}. Which one do you mean? '
	'Give its label as it appears on the form.").format(doctype)\n'
)


class _Row:
	sub_agent_id = fix.SUB_AGENT_ID
	prompt_text = PROMPT


class _Doc:
	def __init__(self):
		self.sub_prompts = [_Row()]
		self.saved = False

	def save(self, **kwargs):
		self.saved = True


class TestFieldEditorAddsFromPlainWording(FrappeTestCase):
	def test_file_words_map_to_attach_and_image_words_to_attach_image(self):
		prompt = fix.patched_prompt(PROMPT)
		attach_words = prompt.split("= Attach, image")[0].rsplit("table = Table,", 1)[1]
		for word in ("file", "attachment", "upload", "document"):
			self.assertIn(word, attach_words)
		self.assertIn("image or photo = Attach Image", prompt)

	def test_an_add_request_always_returns_add_field_and_defaults_to_data(self):
		prompt = fix.patched_prompt(PROMPT)
		self.assertIn("always returns an add_field operation", prompt)
		self.assertIn("When no word fits, the type is Data.", prompt)
		self.assertIn("and is not a request to add a field.", prompt)

	def test_the_rule_sits_before_the_response_format_and_is_added_once(self):
		prompt = fix.patched_prompt(PROMPT)
		self.assertLess(prompt.index("always returns an add_field"), prompt.index("Respond with ONLY"))
		self.assertEqual(fix.patched_prompt(prompt), prompt)

	def test_a_prompt_missing_an_anchor_is_left_alone(self):
		self.assertEqual(fix.patched_prompt("no anchors here"), "no anchors here")

	def test_the_empty_reply_asks_what_to_add_and_does_not_say_not_found(self):
		script = fix.patched_script(SCRIPT)
		self.assertIn("To add a field, give its label and type", script)
		self.assertNotIn("couldn't find", script)
		self.assertEqual(fix.patched_script(script), script)

	def test_execute_edits_the_prompt_row_and_the_script(self):
		doc = _Doc()
		with (
			patch.object(fix.frappe.db, "get_value", side_effect=["CFG", SCRIPT]),
			patch.object(fix.frappe, "get_doc", return_value=doc),
			patch.object(fix.frappe, "get_all", return_value=["Docu Tool Edit Field Property v2"]),
			patch.object(fix.frappe.db, "set_value") as set_value,
			patch.object(fix.frappe.cache, "delete_value"),
		):
			fix.execute()
		self.assertTrue(doc.saved)
		self.assertIn("always returns an add_field", doc.sub_prompts[0].prompt_text)
		self.assertIn("To add a field, give its label and type", set_value.call_args.args[3])
