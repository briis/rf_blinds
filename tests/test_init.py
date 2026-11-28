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
