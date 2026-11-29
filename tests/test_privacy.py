"""Private columns and free-text details must not reach the generated site."""

import csv
import re
from pathlib import Path

import pytest

from familytree.graph import sanitize_text
from familytree.render import build_site

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_COLUMNS = ("birthdate", "age", "address", "phone", "email", "location")
SENTINELS = {
    "birthdate": "BIRTHDATE_SENTINEL_1990-01-15",
    "age": "AGE_SENTINEL_42",
    "address": "ADDRESS_SENTINEL_123_MAIN",
    "phone": "PHONE_SENTINEL_5551234567",
    "email": "secret-sentinel@example.com",
    "location": "LOCATION_SENTINEL_SPRINGFIELD",
}


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_sanitize_text_removes_contact_details_dates_and_ages():
    dirty = (
        "Call secret@example.com or 555-123-4567. "
        "Born 1990-01-15. Age 42. Lives at 123 Main Street."
    )
    cleaned = sanitize_text(dirty)
    for leaked in ("secret@example.com", "555-123-4567", "1990-01-15", "123 Main Street", "42"):
        assert leaked not in cleaned


def test_private_columns_and_notes_do_not_appear_in_the_site(tmp_path: Path):
    data = tmp_path / "data"
    data.mkdir()
    people_fields = [
        "id",
        "display_name",
        "photo",
        "source",
        "profile_url",
        "notes",
        *PRIVATE_COLUMNS,
    ]
    _write_csv(
        data / "people.csv",
        people_fields,
        [
            {
                "id": "ram",
                "display_name": "Ram Vellamsetti",
                "photo": "",
                "source": "manual",
                "profile_url": "",
                "notes": "Call secret@example.com or 555-123-4567. Born 1990-01-15. Age 42. 123 Main Street.",
                **SENTINELS,
            },
            {
                "id": "wife",
                "display_name": "Wife (name TBD)",
                "photo": "",
                "source": "manual",
                "profile_url": "",
                "notes": "",
                **{column: "" for column in PRIVATE_COLUMNS},
            },
        ],
    )
    _write_csv(
        data / "relations.csv",
        ["person_id", "relation", "related_id", "confirmed"],
        [{"person_id": "ram", "relation": "spouse", "related_id": "wife", "confirmed": "yes"}],
    )

    output = tmp_path / "site"
    build_site(data, tmp_path / "photos", output, root_id="ram")
    rendered = "\n".join(path.read_text(encoding="utf-8") for path in output.rglob("*") if path.is_file() and path.suffix not in {".jpg", ".jpeg", ".png", ".webp"})

    assert "Ram Vellamsetti" in rendered
    assert "Wife (name TBD)" in rendered
    for column, sentinel in SENTINELS.items():
        assert sentinel not in rendered
        if column == "age":
            assert re.search(r"\bage\b", rendered, re.I) is None
        else:
            assert column.lower() not in rendered.lower()
    for leaked in ("secret@example.com", "555-123-4567", "1990-01-15", "123 Main Street"):
        assert leaked not in rendered


def test_seed_site_has_connectors_and_no_private_columns(tmp_path: Path):
    output = tmp_path / "site"
    build_site(ROOT / "data", ROOT / "photos", output)
    html = (output / "index.html").read_text(encoding="utf-8")
    rendered = "\n".join(path.read_text(encoding="utf-8") for path in output.rglob("*") if path.is_file() and path.suffix not in {".jpg", ".jpeg", ".png", ".webp"})

    for name in (
        "Ram Prasad Vellamsetti",
        "Leela Swaroopa Vellamsetti",
        "Haureesh Vellamsetti",
        "Swamy Naidu Vallamsetty",
        "Jaya Laxmi Vallamsetty",
        "Thirumala Prasad Vallamsetty",
        "Indira Parvathi Karicherla",
        "Shiva Prasad Vallamsetti",
        "పి వేణు",
    ):
        assert name in html
    for removed in ("Sharan Teja", "Rupa Madhavi", "Revathi Ramesh"):
        assert removed not in html
    assert 'class="edge parent"' in html
    assert html.count('class="edge spouse"') >= 4
    assert "family tentative" in html
    assert "kinship tentative" in html
    assert 'class="edge kinship"' in html
    assert "spouse-mark" in html
    assert ">RV<" in html
    assert "Spouse of Ram Prasad Vellamsetti" in html
    assert "Child of Ram Prasad Vellamsetti" in html
    assert 'src="photos/achuta.jpg"' in html
    assert 'src="photos/shiva-prasad.jpg"' in html
    assert 'src="photos/laxmi-padmaja.jpg"' in html
    assert 'src="photos/leela-father.jpg"' in html
    assert "https://www.facebook.com/leela.karicherla" in rendered
    assert "https://www.facebook.com/swamy.valla" in rendered
    assert "née Papala" in rendered
    assert "née Vallamsetty" in rendered
    assert "instagram.com" not in rendered
    for column in PRIVATE_COLUMNS:
        if column == "age":
            assert re.search(r"\bage\b", rendered, re.I) is None
        else:
            assert column.lower() not in rendered.lower()


def test_profile_links_render_and_contacts_do_not(tmp_path: Path):
    data = tmp_path / "data"
    data.mkdir()
    _write_csv(
        data / "people.csv",
        ["id", "display_name", "photo", "source", "profile_url", "instagram_url", "maiden_name", "notes"],
        [
            {
                "id": "ram",
                "display_name": "Ram Vellamsetti",
                "photo": "",
                "source": "facebook",
                "profile_url": "https://www.facebook.com/ram.example",
                "instagram_url": "",
                "maiden_name": "",
                "notes": "Call secret@example.com or 555-123-4567",
            }
        ],
    )
    _write_csv(data / "relations.csv", ["person_id", "relation", "related_id", "confirmed"], [])
    output = tmp_path / "site"
    build_site(data, tmp_path / "photos", output)
    rendered = (output / "index.html").read_text(encoding="utf-8")
    assert "https://www.facebook.com/ram.example" in rendered
    assert "Facebook profile" in rendered
    assert "secret@example.com" not in rendered
    assert "555-123-4567" not in rendered


def test_photo_file_is_used_when_present(tmp_path: Path):
    data = tmp_path / "data"
    photos = tmp_path / "photos"
    data.mkdir()
    photos.mkdir()
    # 1x1 png is enough to prove the file is copied into the site.
    png = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
        "890000000d49444154789c63000100000500010d0a2db40000000049454e44ae426082"
    )
    (photos / "ram.png").write_bytes(png)
    _write_csv(
        data / "people.csv",
        ["id", "display_name", "photo", "source", "profile_url", "notes"],
        [{"id": "ram", "display_name": "Ram Vellamsetti", "photo": "", "source": "manual", "profile_url": "", "notes": ""}],
    )
    _write_csv(data / "relations.csv", ["person_id", "relation", "related_id", "confirmed"], [])
    output = tmp_path / "site"
    build_site(data, photos, output)
    html = (output / "index.html").read_text(encoding="utf-8")
    assert 'src="photos/ram.png"' in html
    assert (output / "photos" / "ram.png").is_file()
