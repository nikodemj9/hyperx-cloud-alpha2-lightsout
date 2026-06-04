"""Golden tests for the shared app-mode button-staging core."""
from hyperx_alpha2 import buttons


def test_build_sequence_shape():
    seq = buttons.build_sequence(buttons.staging_bytes_off())
    assert len(seq) == 3
    assert all(len(r) == 64 for r in seq)
    assert seq[0][:8] == buttons.MSG_OPEN
    assert seq[1][:4] == buttons.MSG_STAGE_PREFIX
    assert seq[2][:5] == buttons.MSG_COMMIT


def test_off_is_near_black_not_zero():
    # (1,1,1) passes the firmware memcmp gate; (0,0,0) would be skipped.
    assert buttons.staging_bytes_off(near_black=True) == bytes([1, 1, 1]) * 6
    assert buttons.staging_bytes_off(near_black=False) == bytes(18)


def test_set_one_targets_only_its_slot():
    staging = buttons.staging_bytes_set_one(2, (200, 20, 0))
    assert staging[6:9] == bytes([200, 20, 0])
    assert staging[:6] == bytes(6)        # earlier buttons left at zero (gate skips)
    assert staging[9:] == bytes(9)        # later buttons left at zero


def test_set_all_repeats_triplet():
    assert buttons.staging_bytes_set_all((10, 20, 30)) == bytes([10, 20, 30]) * 6


def test_from_page_reorders_bgr_to_rgb():
    # Flash record byte order is (B, R, G, _); staging must emit (R, G, B).
    page = bytearray(64)
    for offset in buttons.flash.button_color_record_offsets():
        page[offset:offset + 4] = bytes([0xBB, 0xAA, 0xCC, 0x00])
    page = bytes(page)
    out = buttons.staging_bytes_from_page(page)
    # raw=(B=0xBB, R=0xAA, G=0xCC) -> staging triplet (R, G, B) = (0xAA, 0xCC, 0xBB)
    assert out[:3] == bytes([0xAA, 0xCC, 0xBB])


def test_invalid_inputs_raise():
    import pytest
    with pytest.raises(ValueError):
        buttons.staging_bytes_set_one(9, (0, 0, 0))
    with pytest.raises(ValueError):
        buttons.staging_bytes_set_all((0, 0, 256))
    with pytest.raises(ValueError):
        buttons.build_sequence(b"\x00" * 17)
