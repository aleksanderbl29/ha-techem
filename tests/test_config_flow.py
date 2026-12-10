import tempfile
import unittest
from pathlib import Path

from homeassistant import config_entries, loader
from homeassistant.core import HomeAssistant


class WizardTest(unittest.IsolatedAsyncioTestCase):
    async def test_open_setup_wizard(self):
        with tempfile.TemporaryDirectory() as config_dir:
            components = Path(__file__).resolve().parents[1] / "custom_components"
            (Path(config_dir) / "custom_components").symlink_to(components)
            hass = HomeAssistant(config_dir)
            loader.async_setup(hass)
            hass.config_entries = config_entries.ConfigEntries(hass, {})
            form = await hass.config_entries.flow.async_init(
                "techem", context={"source": config_entries.SOURCE_USER}
            )
            self.assertEqual(form["type"], "form")
            self.assertEqual(form["step_id"], "user")
            self.assertEqual(
                set(form["data_schema"].schema),
                {"email", "password", "object_id", "country"},
            )
