
import pytest
from unittest.mock import patch

from app.core.config import get_settings
from app.core.errors import AppError
from app.services.payment_service import check_mock_payment_allowed


def test_mock_payment_disabled():
    settings = get_settings()

    with patch.object(settings, "mock_payment_enabled", False):
        with pytest.raises(AppError) as exc_info:
            check_mock_payment_allowed()

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "MOCK_PAYMENT_DISABLED"


def test_mock_payment_blocked_in_production():
    settings = get_settings()

    with (
        patch.object(settings, "mock_payment_enabled", True),
        patch.object(settings, "environment", "production"),
    ):
        with pytest.raises(AppError) as exc_info:
            check_mock_payment_allowed()

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "MOCK_PAYMENT_NOT_ALLOWED"
