import copy
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / "tools/install_pi.py"
spec = importlib.util.spec_from_file_location("nordnet_installer", path)
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class InstallerTests(unittest.TestCase):
    def test_inserts_after_wrapped_huskeliste_and_preserves_neighbors(self):
        before = {"type": "calendar", "title": "Madplan"}
        huske = {"type": "custom:list-popup-card", "card": {"type": "todo-list", "title": "Huskeliste"}}
        after = {"type": "markdown", "content": "Existing"}
        data = {"data": {"config": {"views": [{"cards": [copy.deepcopy(before), huske, copy.deepcopy(after)]}]}}}
        installer.place_card(data)
        cards = data["data"]["config"]["views"][0]["cards"]
        self.assertEqual(cards, [before, huske, {"type": "custom:nordnet-portfolio-card"}, after])
        installer.place_card(data)
        self.assertEqual(len(cards), 4)

    def test_ambiguous_dashboard_is_rejected(self):
        data = {"data": {"config": {"cards": [{"type": "todo-list", "title": "Huskeliste"}] * 2}}}
        with self.assertRaises(ValueError):
            installer.place_card(data)

    def test_preserves_other_resources_and_existing_nordnet_id(self):
        original = {"id": "map", "type": "module", "url": "/local/device-map-nav.js?v=abc"}
        data = {"data": {"items": [copy.deepcopy(original), {"id": "nordnet", "type": "module", "url": "/local/nordnet-card.js?v=old"}]}}
        installer.update_resources(data, "new")
        self.assertEqual(data["data"]["items"][0], original)
        self.assertEqual(data["data"]["items"][1]["id"], "nordnet")
        self.assertEqual(data["data"]["items"][1]["url"], "/local/nordnet-card.js?v=new")

    def test_resource_is_added_once(self):
        data = {"data": {"items": []}}
        installer.update_resources(data, "first")
        installer.update_resources(data, "second")
        self.assertEqual(len(data["data"]["items"]), 1)
