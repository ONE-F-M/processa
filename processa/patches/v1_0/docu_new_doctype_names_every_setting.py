"""A new DocType proposal names every builder setting, so none is carried over from the open form."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

SCRIPT_PATTERN = "Docu%Tool Review Schema"

PREVIEW = "    # A field of the DocType the request did not ask to remove is put back before the preview.\n"
BLANK_SETTINGS = '''    # The builder keeps what a proposal leaves out, so a new DocType opened over another names every setting.
    if (turn.get("doctype") or "").strip() and not _target_dt:
        for _key in (
            "is_submittable",
            "issingle",
            "quick_entry",
            "track_changes",
            "track_seen",
            "track_views",
            "beta",
            "hide_toolbar",
            "allow_copy",
            "allow_rename",
            "allow_import",
            "allow_events_in_timeline",
            "allow_auto_repeat",
            "show_preview_popup",
            "show_name_in_global_search",
            "show_title_field_in_link",
            "translated_doctype",
            "make_attachments_public",
            "is_tree",
            "max_attachments",
        ):
            candidate.setdefault(_key, 0)
        for _key in (
            "description",
            "image_field",
            "title_field",
            "search_fields",
            "default_print_format",
            "sort_field",
            "document_type",
        ):
            candidate.setdefault(_key, "")
        for _key in ("permissions", "links", "seed_records"):
            candidate.setdefault(_key, [])
        candidate.setdefault("editable_grid", 1)
        candidate.setdefault("sort_order", "DESC")
        candidate.setdefault("app", frappe.db.get_value("Module Def", candidate.get("module"), "app_name"))
''' + PREVIEW


def execute():
	for name in frappe.get_all("Server Script", filters={"name": ["like", SCRIPT_PATTERN]}, pluck="name"):
		apply_edits("Server Script", name, "script", ((PREVIEW, BLANK_SETTINGS),), "names every setting")
