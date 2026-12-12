from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.techem.api import TechemClient, Tokens
from tests.common import FakeTechem


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load the integration under test."""
    yield


@pytest.fixture
def techem():
    """Replace the Techem transport with a FakeTechem and mock the token calls."""
    fake = FakeTechem()
    tokens = AsyncMock(return_value=Tokens("access", float("inf"), "rotated"))
    with (
        patch.object(
            TechemClient, "request", lambda _, *args, **kwargs: fake.request(*args, **kwargs)
        ),
        patch.object(TechemClient, "refresh", tokens) as refresh,
        patch.object(TechemClient, "sign_in", tokens) as sign_in,
    ):
        yield SimpleNamespace(api=fake, refresh=refresh, sign_in=sign_in)
