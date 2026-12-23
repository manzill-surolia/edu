"""S4.4: the tool is better than Grep for one kind of question, and its description says so."""

import importlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from claude_env import ScriptedClient, reply, text, tool_use
from mcp_server.code_index import find_callers, modules
from mcp_server.descriptions import CALLERS, FIND_CALLERS, VAGUE
from mcp_server.tool_descriptions import first_choice


class DescriptionTest(unittest.TestCase):
    def test_find_callers_follows_aliases_and_wrappers(self):
        names = {call["file"]: call["called_as"] for call in find_callers("shipping_fee")}
        self.assertEqual(names["shop/invoice.py"], "get_rate")
        self.assertEqual(names["shop/labels.py"], "compat.calc")
        self.assertEqual(names["shop/nightly.py"], "price_it")
        self.assertNotIn("shop/tax.py", names)  # its calc is another function

    def test_find_callers_understands_an_import_with_a_dot(self):
        with tempfile.TemporaryDirectory() as folder:
            shop = Path(folder, "shop")
            shop.mkdir()
            (shop / "pricing.py").write_text("def fee(weight): ...\n", encoding="utf-8")
            Path(folder, "b.py").write_text("import shop.pricing\nshop.pricing.fee(1)\n", encoding="utf-8")
            self.assertEqual([call["file"] for call in find_callers("fee", Path(folder))], ["b.py"])

    def test_the_description_admits_what_the_tool_cannot_see(self):
        self.assertEqual(find_callers("price_line"), [])  # run.py keeps it in a dict and calls it from there
        self.assertIn("stored in a dict", FIND_CALLERS)

    def test_a_wrong_name_says_what_to_send_instead(self):
        with self.assertRaisesRegex(ValueError, "bare name"):
            find_callers("pricing.shipping_fee")

    def test_the_clear_description_names_the_alternative_both_ways(self):
        self.assertIn("instead of Grep", FIND_CALLERS)
        self.assertIn("use Grep", FIND_CALLERS)

    def test_the_server_uses_the_clear_description(self):
        server = Path(__file__).resolve().parents[1] / "mcp_server" / "server.py"
        tool = CALLERS.split("__")[-1]
        self.assertIn(f'name="{tool}", description=FIND_CALLERS', server.read_text(encoding="utf-8"))

    def test_the_server_loads_neither_the_agent_nor_the_key(self):
        with patch.dict(sys.modules):  # puts everything back afterwards
            for name in [m for m in sys.modules if m.split(".")[0] in ("agent", "claude_env", "mcp_server")]:
                del sys.modules[name]
            importlib.import_module("mcp_server.server")
            self.assertEqual([m for m in ("agent", "claude_env") if m in sys.modules], [])

    def test_only_the_description_differs_between_the_two_runs(self):
        client = ScriptedClient([reply("tool_use", tool_use("t", CALLERS, {"function": "x"})),
                                 reply("end_turn", text("Hm."))])
        picked = [first_choice(client, words, "Who calls x?") for words in (VAGUE, FIND_CALLERS)]
        self.assertEqual(picked, [CALLERS, "no tool (end_turn)"])
        first, second = client.requests
        tools, others = first.pop("tools"), second.pop("tools")
        self.assertEqual((first, tools[:2]), (second, others[:2]))
        self.assertNotEqual(tools[2]["description"], others[2]["description"])

    def test_the_catalogue_lists_every_module(self):
        uses = {m["module"]: m["uses"] for m in modules()}
        self.assertEqual(uses["shop.compat"], ["shop.pricing"])
        self.assertEqual(len(uses), 9)


if __name__ == "__main__":
    unittest.main()
