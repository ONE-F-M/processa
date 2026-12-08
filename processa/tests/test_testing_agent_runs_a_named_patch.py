"""run_patch as a Testing Agent tool: a fast action, the script, the prompt step and the map tool."""

import unittest

from processa.agents_sandbox.sandbox import fast_actions
from processa.patches.v1_0 import add_testing_agent_run_patch_tool as patch

MAP = (
	'<definitions><adHocSubProcess id="sandbox_tools" name="Tools"></adHocSubProcess><bpmndi:BPMNPlane>'
	'<bpmndi:BPMNShape id="d" bpmnElement="sandbox_tools" isExpanded="true"><ns4:Bounds x="380" y="420" width="970" height="490"/></bpmndi:BPMNShape>'
	"</bpmndi:BPMNPlane></definitions>"
)
PROMPT = "intro\n5. write_spec\n6. Tag a test @ui when it is about what a person sees."


class TestRunPatchTool(unittest.TestCase):
	def test_it_is_a_fast_action_and_the_script_sends_the_patch_name_and_the_run(self):
		self.assertIn("run_patch", fast_actions.SPEC_TOOL_ACTIONS)
		compile(patch.SCRIPT, "run_patch", "exec")
		self.assertIn('"run_patch"', patch.SCRIPT)
		self.assertIn('{"run_id": run_id, "patch": patch}', patch.SCRIPT)

	def test_the_script_takes_the_run_from_the_map_never_from_the_model(self):
		self.assertIn('run_id = (task_data.get("run_id")', patch.SCRIPT)
		self.assertNotIn("run_id", patch.MAP_TOOL["properties"])

	def test_the_prompt_step_goes_in_once_before_step_6_and_a_changed_prompt_is_left_alone(self):
		new = patch.patched(PROMPT)
		self.assertTrue(new.index("5g.") < new.index("6. Tag a test"))
		self.assertIn("get_value", new)
		self.assertIsNone(patch.patched(new))
		self.assertIsNone(patch.patched("no step six here"))
		self.assertIsNone(patch.patched(""))

	def test_the_tool_is_added_to_the_map_once_and_asks_for_the_patch(self):
		new = patch.map_xml(MAP)
		self.assertIn('<scriptTask id="run_patch"', new)
		self.assertIn("<script>Sandbox Tool: Run Patch</script>", new)
		self.assertIn("&quot;required&quot;: [&quot;patch&quot;]", new)
		self.assertIsNone(patch.map_xml(new))
		self.assertIsNone(patch.map_xml(MAP.replace("sandbox_tools", "other")))


if __name__ == "__main__":
	unittest.main()
