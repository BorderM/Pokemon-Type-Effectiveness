"""Explicit names for base-key forms must survive generation and public APIs."""
import json
from pathlib import Path

import pytest

from app import app, get_form_choices
from data.generate_form_reference import build_references, clean_form_display

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("key,label", [
    ("ogerpon", "Ogerpon Teal Mask"),
    ("terapagos", "Terapagos Normal Form"),
    ("gimmighoul", "Gimmighoul Chest Form"),
    ("zacian", "Zacian Hero of Many Battles"),
    ("zamazenta", "Zamazenta Hero of Many Battles"),
    ("hoopa", "Hoopa Confined"),
    ("castform", "Castform Normal"),
    ("frillish", "Frillish Male"),
    ("jellicent", "Jellicent Male"),
    ("pyroar", "Pyroar Male"),
    ("meowstic", "Meowstic Male"),
    ("floette", "Floette Red Flower"),
    ("alcremie", "Alcremie Vanilla Cream Strawberry Sweet"),
    ("koraidon", "Koraidon Apex Build"),
    ("miraidon", "Miraidon Ultimate Mode"),
])
def test_named_base_form_keeps_its_identity_everywhere(key, label):
    processed = json.loads((ROOT / "processed_pokemon_cache.json").read_text())
    entry = next(form for form in processed if form["name"] == key)
    static = json.loads((ROOT / "static/processed_pokemon_cache.json").read_text())
    static_entry = next(form for form in static if form["name"] == key)
    assert clean_form_display(entry) == label
    assert entry["display_name"] == static_entry["display_name"] == label

    generated, _, _ = build_references(processed)
    committed = json.loads((ROOT / "data/form_reference.json").read_text())
    assert generated[key]["raw_display"] == committed[key]["raw_display"] == label
    choices = get_form_choices(key)
    if choices:
        assert next(form for form in choices if form["key"] == key)["display_name"] == label

    response = app.test_client().get("/api/pokemon/profile", query_string={"name": key})
    assert response.status_code == 200
    assert response.json["display_name"] == label
    assert next(form for form in response.json["forms"] if form["key"] == key)["display_name"] == label
    for route in ("/api/pokemon/info", "/api/pokemon/stats"):
        exact = app.test_client().get(route, query_string={"name": key})
        assert exact.status_code == 200
        assert exact.json[0]["display_name"] == label
    named = app.test_client().get("/api/pokemon/profile", query_string={"name": label})
    assert named.status_code == 200
    # These four datasets also contain explicit -male aliases for the same
    # Pokémon ID, so a display-name search may resolve to either equivalent key.
    duplicate_male_aliases = {"frillish", "jellicent", "pyroar", "meowstic"}
    valid_keys = {key, f"{key}-male"} if key in duplicate_male_aliases else {key}
    assert named.json["key"] in valid_keys
    assert named.json["types"] == response.json["types"]
    assert named.json["stats"] == response.json["stats"]


def test_generic_species_name_stays_unchanged_when_no_specific_default_name():
    processed = json.loads((ROOT / "processed_pokemon_cache.json").read_text())
    entry = next(form for form in processed if form["name"] == "charizard")
    assert clean_form_display(entry) == "Charizard"
    assert entry["display_name"] == "Charizard"
