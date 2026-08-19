import csv

try:
    from smartclass_enrollment_augmentation.build_manifests import (
        build_photo_index,
        find_photo,
        get_enrollment_year,
        load_vfstr_data,
    )
except ModuleNotFoundError:
    from build_manifests import (
        build_photo_index,
        find_photo,
        get_enrollment_year,
        load_vfstr_data,
    )


def test_get_enrollment_year():
    """Verify registry prefix translates to 4-digit enrollment year."""
    assert get_enrollment_year("25CSE001") == 2025
    assert get_enrollment_year("22ECE010") == 2022
    assert get_enrollment_year("invalid") == 2000

def test_build_photo_index_and_find_photo(tmp_path):
    """Verify recursive scanning index and case-insensitive matching."""
    photo_dir = tmp_path / "photos"
    photo_dir.mkdir()
    (photo_dir / "25CSE001.jpg").write_text("dummy", encoding="utf-8")
    sub_dir = photo_dir / "section_a"
    sub_dir.mkdir()
    (sub_dir / "vuid-123.png").write_text("dummy", encoding="utf-8")

    index = build_photo_index(str(photo_dir))
    assert "25CSE001" in index
    assert "VUID-123" in index

    # Test exact and lowercase match
    assert find_photo("25CSE001", "other", index) is not None
    assert find_photo("other", "vuid-123", index) is not None
    assert find_photo("other", "unknown", index) is None

import pytest


def test_load_vfstr_data(tmp_path):
    """Verify header row search and spreadsheet loading."""
    pytest.importorskip("pandas")
    csv_file = tmp_path / "data.csv"
    with open(csv_file, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Some Title", ""])
        w.writerow(["Registerno", "Name", "Vuid", "Branch"])
        w.writerow(["25CSE001", "Alice", "V1", "cse"])

    # Load and assert
    df = load_vfstr_data(str(csv_file))
    assert len(df) == 1
    assert df.iloc[0]["Name"] == "Alice"
