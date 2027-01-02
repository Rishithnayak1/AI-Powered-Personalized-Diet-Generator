from ingredient_nutrition import coverage, find_ingredient, load_ingredient_records, parse_quantity
from food_loader import load_foods


def test_supplementary_records_are_separate_and_provenanced():
    records = load_ingredient_records()
    assert len(records) == 14
    foods = load_foods()
    assert len(foods) == 383
    assert not ({r.record_id for r in records} & {f["food_id"] for f in foods})
    assert {r.source_organization for r in records} == {"USDA Agricultural Research Service", "ICMR-NIN"}
    assert coverage(records)["complete_calculation_records"] == 7


def test_grams_kg_and_documented_cup_conversion_are_exact():
    rice = find_ingredient("rice")
    assert rice is not None
    assert parse_quantity("200 g rice", rice) == (200.0, None)
    assert parse_quantity("1 kg rice", rice) == (1000.0, None)
    assert parse_quantity("1 cup rice", rice) == (158.0, None)


def test_ml_without_source_density_is_rejected():
    rice = find_ingredient("rice")
    grams, error = parse_quantity("100 ml rice", rice)
    assert grams is None
    assert "no source-backed density" in error


def test_ifct_pending_record_never_fabricates_nutrients():
    paneer = find_ingredient("paneer")
    assert paneer is not None
    assert paneer.verification_status == "reference_identified_not_digitized"
    assert all(value is None for value in paneer.nutrients.values())
