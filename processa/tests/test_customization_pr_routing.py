"""A customization PR must go to a repository the organisation controls.

"Review Doctypes → Sync" grouped changed doctypes by the app that OWNS each
doctype and derived that app's git remote. On this bench those remotes are the
public upstream projects — ``frappe/erpnext``, ``frappe/hrms``,
``frappe/helpdesk`` — and every one of one_fm's 108 customization modules targets
a doctype owned by one of them. So the feature aimed 100% of real customization
PRs at a repository nobody here can merge into.

These tests pin the routing (customizations go to the configured app), the
exception (a doctype belonging to one of our own apps stays with that app), the
fallback (no configuration behaves as before), and the guard that refuses to open
a PR against an outside owner even if routing were wrong again.

Run with:
    bench --site SITE run-tests --app processa --module processa.tests.test_customization_pr_routing
"""

from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase

from processa.api.customization_repo import (
    allowed_repo_owners,
    app_for_doctype,
    customization_app_for_doctype,
)
from processa.api.production_review import _customization_pr_files

SETTINGS = "Processa Settings"


def _set_app(value):
    frappe.db.set_single_value(SETTINGS, "customization_app", value)
    frappe.clear_cache(doctype=SETTINGS)


class TestCustomizationRouting(FrappeTestCase):
    def setUp(self):
        self.previous = frappe.db.get_single_value(SETTINGS, "customization_app")
        _set_app("one_fm")

    def tearDown(self):
        _set_app(self.previous)

    def test_foreign_doctype_routes_to_the_configured_app(self):
        """The bug: Employee is erpnext's, but its Custom Fields are one_fm's."""
        if not frappe.db.exists("DocType", "Employee"):
            self.skipTest("Employee is not installed")
        self.assertNotEqual(app_for_doctype("Employee"), "one_fm")
        self.assertEqual(customization_app_for_doctype("Employee"), "one_fm")

    def test_every_app_one_fm_customises_routes_to_one_fm(self):
        for dt in ("Employee", "Interview", "HD Ticket", "Item", "Purchase Order"):
            if not frappe.db.exists("DocType", dt):
                continue
            self.assertEqual(
                customization_app_for_doctype(dt), "one_fm", f"{dt} should route to one_fm"
            )

    def test_our_own_apps_doctype_stays_with_its_own_app(self):
        """processa's doctypes are customised in processa, not exported into
        one_fm — both repos are ours, so the owning app wins."""
        if not frappe.db.exists("DocType", "BPMN Process Instance"):
            self.skipTest("processa doctypes not installed")
        self.assertEqual(app_for_doctype("BPMN Process Instance"), "processa")
        self.assertEqual(customization_app_for_doctype("BPMN Process Instance"), "processa")

    def test_configured_app_owns_its_own_doctypes_too(self):
        if not frappe.db.exists("DocType", "Department Weekly Review"):
            self.skipTest("Department Weekly Review is not installed")
        self.assertEqual(customization_app_for_doctype("Department Weekly Review"), "one_fm")

    def test_blank_configuration_falls_back_to_the_owning_app(self):
        """An existing site with the field unset must behave exactly as before,
        so installing this change cannot alter routing until it is configured."""
        _set_app("")
        if not frappe.db.exists("DocType", "Employee"):
            self.skipTest("Employee is not installed")
        self.assertEqual(customization_app_for_doctype("Employee"), app_for_doctype("Employee"))


class TestRepoOwnerGuard(FrappeTestCase):
    def setUp(self):
        self.previous = frappe.db.get_single_value(SETTINGS, "customization_app")
        _set_app("one_fm")

    def tearDown(self):
        _set_app(self.previous)

    def test_allowed_owner_is_derived_from_the_configured_app(self):
        owners = allowed_repo_owners()
        self.assertTrue(owners, "an owner must be derived so the guard is active")
        self.assertNotIn("frappe", [o.lower() for o in owners])

    def test_guard_refuses_a_repository_outside_the_allowed_owner(self):
        """Belt and braces: even if routing regressed, nothing reaches an
        upstream project's pull request queue."""
        from processa.agents_sandbox.customization.github_sync import open_customization_pr

        with self.assertRaises(frappe.ValidationError):
            open_customization_pr(
                token="dummy",
                repo="frappe/hrms",
                base_branch=None,
                head_branch="x",
                files={"a.txt": "b"},
                commit_message="m",
                pr_title="t",
                pr_body="b",
                allowed_owners=("ONE-F-M",),
            )

    def test_guard_allows_the_expected_owner(self):
        """Must fail for a reason other than the guard — proving it passed it.

        The token is fake, so the first real API call fails; what matters is that
        the refusal is not the "Unexpected Repository" one.
        """
        from processa.agents_sandbox.customization.github_sync import open_customization_pr

        try:
            open_customization_pr(
                token="dummy-not-a-real-token",
                repo="ONE-F-M/one_fm",
                base_branch=None,
                head_branch="x",
                files={"a.txt": "b"},
                commit_message="m",
                pr_title="t",
                pr_body="b",
                allowed_owners=("ONE-F-M",),
            )
        except Exception as e:
            self.assertNotIn("Refusing to open a pull request", str(e))

    def test_no_allowed_owners_leaves_the_guard_inactive(self):
        """Passing none must not silently block every PR."""
        from processa.agents_sandbox.customization.github_sync import open_customization_pr

        try:
            open_customization_pr(
                token="dummy", repo="anyone/anything", base_branch=None, head_branch="x",
                files={"a.txt": "b"}, commit_message="m", pr_title="t", pr_body="b",
            )
        except Exception as e:
            self.assertNotIn("Refusing to open a pull request", str(e))


class TestOwnerAppPatch(FrappeTestCase):
    """The field's `default` only applies to a Single that does not exist yet, so
    every already-installed site needs the patch to set it — the same
    fresh-install / existing-site split this whole feature is about."""

    def setUp(self):
        self.previous = frappe.db.get_single_value(SETTINGS, "customization_app")

    def tearDown(self):
        _set_app(self.previous)

    def test_patch_fills_a_blank_value(self):
        from processa.patches.v1_0.set_customization_owner_app import execute

        _set_app("")
        execute()
        self.assertEqual(frappe.db.get_single_value(SETTINGS, "customization_app"), "one_fm")

    def test_patch_leaves_a_deliberate_choice_alone(self):
        from processa.patches.v1_0.set_customization_owner_app import execute

        _set_app("processa")
        execute()
        self.assertEqual(frappe.db.get_single_value(SETTINGS, "customization_app"), "processa")

    def test_patch_does_not_probe_a_single_with_has_column(self):
        """Processa Settings is a Single: it has no table, so has_column RAISES
        TableMissingError instead of returning False. Under
        `bench migrate --skip-failing` that exception is swallowed and the patch
        is still logged as applied — it never runs again and the field stays
        blank. Verified live: that is exactly what happened before this changed.
        """
        with self.assertRaises(Exception):
            frappe.db.has_column("Processa Settings", "customization_app")
        self.assertTrue(frappe.get_meta(SETTINGS).has_field("customization_app"))

        import inspect

        from processa.patches.v1_0 import set_customization_owner_app as mod

        source = inspect.getsource(mod.execute)
        # The call, not the substring: the docstring above explains why
        # has_column is wrong here, so it legitimately appears in a comment.
        self.assertNotIn("has_column(", source)
        self.assertIn("has_field(", source)

    def test_field_default_covers_the_fresh_install_path(self):
        self.assertEqual(frappe.get_meta(SETTINGS).get_field("customization_app").default, "one_fm")


class TestPrFileSet(FrappeTestCase):
    """The PR carries all four artefacts of the convention, not just the JSON."""

    def setUp(self):
        self.previous = frappe.db.get_single_value(SETTINGS, "customization_app")
        _set_app("one_fm")
        if not frappe.db.exists("DocType", "Interview"):
            self.skipTest("Interview is not installed")
        self.files, self.build_files, self.artefacts, self.routing = _customization_pr_files(
            "one_fm", ["Interview"], "Some Map", "abc123"
        )

    def tearDown(self):
        _set_app(self.previous)

    def test_data_modules_and_patch_are_written_whole(self):
        self.assertIn("one_fm/custom/custom_field/interview.py", self.files)
        self.assertIn("one_fm/custom/property_setter/interview.py", self.files)
        self.assertIn("one_fm/patches/v15_0/processa_sync_some_map_abc123.py", self.files)

    def test_shared_files_are_deferred_to_build_files_not_written_blind(self):
        """They are appended to, so they must be read off the branch first —
        writing them from ``files`` would replace the aggregator wholesale."""
        for shared in (
            "one_fm/setup/custom_field.py",
            "one_fm/setup/property_setter.py",
            "one_fm/patches.txt",
        ):
            self.assertNotIn(shared, self.files, f"{shared} must not be a blind whole-file write")
            self.assertIn(shared, self.artefacts)

    def test_customizations_json_is_still_part_of_the_pr(self):
        json_path = "one_fm/one_fm/custom/interview.json"
        self.assertIn(json_path, self.artefacts)
        self.assertNotIn(json_path, self.files, "must be merged with the existing file, not replaced")

    def test_every_artefact_is_inside_the_target_repo(self):
        for path in self.artefacts:
            self.assertFalse(path.startswith(".."), f"{path} escapes the repository")
            self.assertTrue(path.startswith("one_fm/"), f"{path} is not in the one_fm repo")

    def test_build_files_produces_the_shared_files_when_given_a_reader(self):
        import ast
        import json
        import os

        root = os.path.dirname(frappe.get_app_path("one_fm"))

        def reader(path):
            full = os.path.join(root, path)
            return open(full).read() if os.path.exists(full) else None

        out = self.build_files(reader)
        self.assertEqual(
            set(out),
            {
                "one_fm/setup/custom_field.py",
                "one_fm/setup/property_setter.py",
                "one_fm/patches.txt",
                "one_fm/one_fm/custom/interview.json",
            },
        )
        ast.parse(out["one_fm/setup/custom_field.py"])
        ast.parse(out["one_fm/setup/property_setter.py"])
        self.assertIn("processa_sync_some_map_abc123", out["one_fm/patches.txt"])
        merged = json.loads(out["one_fm/one_fm/custom/interview.json"])
        self.assertEqual(merged["doctype"], "Interview")
        self.assertEqual(merged["sync_on_migrate"], 1)

    def test_build_files_raises_when_an_aggregator_is_missing(self):
        """Better than pushing a getter nothing ever calls."""
        with self.assertRaises(ValueError):
            self.build_files(lambda path: None)

    def test_generated_modules_are_valid_python(self):
        import ast

        for path, content in self.files.items():
            ast.parse(content)


class TestSyncPullRequestBase(FrappeTestCase):
    """Review PRs must land on staging, where the change can be tested before release."""

    def test_the_pull_request_targets_staging(self):
        from unittest.mock import MagicMock, patch

        from processa.api import production_review as review

        change = {"doctype": "Interview", "object_type": "Custom Field", "name": "custom_x", "action": "Added"}
        opener = MagicMock(return_value="https://github.com/ONE-F-M/one_fm/pull/1")
        with patch.object(review, "_require_ba_instance"), patch.object(
            review, "_refs_for_model", return_value={"doctypes": ["Interview"]}
        ), patch.object(review, "_with_fetch_sources", side_effect=sorted), patch.object(
            review, "_build_doctype_snapshot", return_value={}
        ), patch.object(
            review, "_call_production_api", return_value={}
        ), patch.object(review, "_diff_doctypes", return_value=[change]), patch.object(
            review, "customization_app_for_doctype", return_value="one_fm"
        ), patch.object(review, "repo_for_app", return_value="ONE-F-M/one_fm"), patch.object(
            review, "_customization_pr_files", return_value=({"a.py": ""}, None, ["a.py"], {"owned": False})
        ), patch.object(review, "_pr_body", return_value=""), patch.object(
            review, "allowed_repo_owners", return_value={"ONE-F-M"}
        ), patch.object(
            frappe, "get_cached_doc", return_value=MagicMock(get_password=MagicMock(return_value="token"))
        ), patch("processa.agents_sandbox.customization.github_sync.open_customization_pr", opener):
            out = review.sync_doctypes("Some Map")

        self.assertTrue(out["synced"])
        self.assertEqual(opener.call_args.kwargs["base_branch"], "staging")


class TestPermissionPatch(FrappeTestCase):
    """The generated patch applies the new and changed rules once and leaves every other rule alone."""

    def setUp(self):
        self.addCleanup(frappe.clear_cache, doctype="ToDo")

    def _run(self, owned, rules, times=1):
        from processa.agents_sandbox.customization import customization_codegen as gen

        code = gen.render_patch("one_fm", "Some Map", [], "abc123", (), {"ToDo": (owned, rules)})
        namespace = {}
        exec(compile(code, "patch.py", "exec"), namespace)
        for _ in range(times):
            namespace["execute"]()
            frappe.clear_cache(doctype="ToDo")

    def _custom_rules(self):
        rows = frappe.get_all(
            "Custom DocPerm", filters={"parent": "ToDo"}, fields=["role", "permlevel", "if_owner", "read", "write"]
        )
        return sorted((r.role, r.permlevel, r.if_owner, r.read, r.write) for r in rows)

    def test_a_new_rule_is_added_and_every_other_rule_is_kept(self):
        from processa.agents_sandbox.customization.doctype_source_sync import permission_rules

        before = permission_rules("ToDo")
        rule = dict(next(iter(before.values())), role="Blogger", permlevel=2, read=1, write=1)
        self._run(False, [rule])

        after = permission_rules("ToDo")
        self.assertEqual(after.pop("Blogger|2|0"), rule)
        self.assertEqual(after, before)

    def test_a_second_run_changes_nothing(self):
        from processa.agents_sandbox.customization.doctype_source_sync import permission_rules

        rule = dict(next(iter(permission_rules("ToDo").values())), role="Blogger", permlevel=2, read=1)
        self._run(False, [rule])
        once = self._custom_rules()
        self._run(False, [rule])

        self.assertEqual(self._custom_rules(), once)

    def test_a_changed_rule_is_written_over_its_own_row(self):
        from processa.agents_sandbox.customization.doctype_source_sync import permission_rules

        key, rule = next(iter(permission_rules("ToDo").items()))
        changed = dict(rule, export=0 if rule["export"] else 1)
        self._run(False, [changed])

        self.assertEqual(permission_rules("ToDo")[key], changed)
        self.assertEqual(len([r for r in self._custom_rules() if r[0] == rule["role"] and r[1] == rule["permlevel"]]), 1)

    def test_a_doctype_of_ours_without_custom_docperm_is_left_to_its_json(self):
        frappe.db.delete("Custom DocPerm", {"parent": "ToDo"})
        self._run(True, [{"role": "Blogger", "permlevel": 2, "if_owner": 0, "read": 1}])

        self.assertEqual(self._custom_rules(), [])

    def test_a_doctype_whose_only_change_is_a_rule_gets_the_patch_and_no_custom_perms(self):
        import json
        import os

        if not frappe.db.exists("DocType", "Interview"):
            self.skipTest("Interview is not installed")
        previous = frappe.db.get_single_value(SETTINGS, "customization_app")
        _set_app("one_fm")
        self.addCleanup(_set_app, previous)
        rule = {"role": "Blogger", "permlevel": 0, "if_owner": 0, "read": 1}
        files, build_files, _artefacts, _routing = _customization_pr_files(
            "one_fm", ["Interview"], "Some Map", "abc123", None, {"Interview": [rule]}
        )
        patch = files["one_fm/patches/v15_0/processa_sync_some_map_abc123.py"]
        self.assertIn('apply_permission_rules("Interview", False,', patch)

        root = os.path.dirname(frappe.get_app_path("one_fm"))

        def reader(path):
            full = os.path.join(root, path)
            return open(full).read() if os.path.exists(full) else None

        merged = json.loads(build_files(reader)["one_fm/one_fm/custom/interview.json"])
        self.assertEqual(merged["custom_perms"], [])
