"""MCP tool contract. Skipped when the optional mcp extra is not installed (as in CI)."""
import asyncio
import importlib.util
import unittest

HAS_MCP = importlib.util.find_spec("mcp") is not None

OPEN_WORLD = {"search_listings": True, "plan_basket": True, "listing_details": True,
              "user_preferences": False, "landed_cost": False, "list_sources": False}


@unittest.skipUnless(HAS_MCP, "needs the mcp extra: pip install 'marketscout[mcp]'")
class ToolContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from marketscout.mcp_server import build_server
        cls.tools = {t.name: t for t in asyncio.run(build_server().list_tools())}

    def test_expected_tools(self):
        self.assertEqual(set(self.tools), set(OPEN_WORLD))

    def test_every_tool_is_annotated_read_only(self):
        for name, tool in self.tools.items():
            a = tool.annotations.model_dump(by_alias=True, exclude_none=True)
            with self.subTest(tool=name):
                self.assertTrue(a.get("title"))
                self.assertIs(a.get("readOnlyHint"), True)
                self.assertIs(a.get("openWorldHint"), OPEN_WORLD[name])
                self.assertNotIn("destructiveHint", a)  # meaningful only for tools that write

    def test_descriptions_present(self):
        for name, tool in self.tools.items():
            with self.subTest(tool=name):
                self.assertGreater(len(tool.description or ""), 40)


if __name__ == "__main__":
    unittest.main()
