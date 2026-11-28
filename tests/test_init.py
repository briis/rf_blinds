"""Tests for integration metadata."""

from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration


async def test_has_brand_assets(hass: HomeAssistant) -> None:
    """Home Assistant picks up the bundled brand icons."""
    integration = await async_get_integration(hass, "rf_blinds")
    assert integration.name == "RF Blinds"
    assert integration.has_branding
    brand = integration.file_path / "brand"
    assert {p.name for p in brand.iterdir()} >= {
        "icon.png",
        "icon@2x.png",
        "dark_icon.png",
        "dark_icon@2x.png",
    }


def test_no_protocol_name_in_ui() -> None:
    """The UI says RF Blinds; 'A-OK' only names the protocol in the docs."""
    import json
    from pathlib import Path

    base = Path(__file__).parent.parent / "custom_components" / "rf_blinds"
    for path in (base / "translations").glob("*.json"):
        assert "A-OK" not in path.read_text(), path.name
    manifest = json.loads((base / "manifest.json").read_text())
    assert "A-OK" not in manifest["name"]


async def test_device_manufacturer(hass: HomeAssistant, mock_rf_entity) -> None:
    """Remote and curtain devices show RF Blinds as manufacturer."""
    from homeassistant.helpers import device_registry as dr

    from .conftest import make_entry, setup_entry

    entry = await setup_entry(hass, make_entry())
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 2
    assert {d.manufacturer for d in devices} == {"RF Blinds"}
