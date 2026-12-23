"""The `Literal` option types list exactly the values each function accepts."""

from typing import get_args

import pytest

from nsh.components.alert import VARIANT_CLASSES, AlertVariant
from nsh.components.avatar import SIZES, AvatarSize
from nsh.components.badge import _VARIANTS as BADGE_VARIANTS
from nsh.components.badge import BadgeVariant
from nsh.components.button import _SIZES as BUTTON_SIZES
from nsh.components.button import _VARIANTS as BUTTON_VARIANTS
from nsh.components.button import ButtonSize, ButtonVariant
from nsh.components.toast import VARIANTS as TOAST_VARIANTS
from nsh.components.toast import ToastVariant


@pytest.mark.parametrize(
    ("literal", "accepted"),
    [
        (ButtonVariant, BUTTON_VARIANTS),
        (ButtonSize, BUTTON_SIZES),
        (BadgeVariant, BADGE_VARIANTS),
        (AvatarSize, SIZES),
        (AlertVariant, VARIANT_CLASSES),
        (ToastVariant, TOAST_VARIANTS),
    ],
)
def test_literal_matches_accepted_values(literal, accepted):
    assert set(get_args(literal)) == set(accepted)
