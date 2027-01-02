"""Separate development examples for strict and inclusive constraint recognition."""

import chatbot


CASES = [
    ("protein more than 30g", {"protein_min": 30.0}, {"protein_min": "more_than"}),
    ("protein at least 30g", {"protein_min": 30.0}, {"protein_min": "at_least"}),
    ("protein less than 50g", {"protein_max": 50.0}, {"protein_max": "less_than"}),
    ("protein at most 50g", {"protein_max": 50.0}, {"protein_max": "at_most"}),
    ("more than 30g protein", {"protein_min": 30.0}, {"protein_min": "more_than"}),
    ("at least 30g protein", {"protein_min": 30.0}, {"protein_min": "at_least"}),
    ("less than 50g protein", {"protein_max": 50.0}, {"protein_max": "less_than"}),
    ("at most 50g protein", {"protein_max": 50.0}, {"protein_max": "at_most"}),
    ("calories >= 400", {"calories_min": 400.0}, {"calories_min": "at_least"}),
    ("calories <= 500", {"calories_max": 500.0}, {"calories_max": "at_most"}),
    ("carbs greater than 20g", {"carbs_min": 20.0}, {"carbs_min": "more_than"}),
    ("sodium below 1000mg", {"sodium_max": 1000.0}, {"sodium_max": "less_than"}),
    ("fibre no less than 10g", {"fibre_min": 10.0}, {"fibre_min": "at_least"}),
    ("fat no more than 20g", {"fat_max": 20.0}, {"fat_max": "at_most"}),
]


def test_development_constraint_examples():
    for text, bounds, operators in CASES:
        entities = chatbot.extract_chat_entities(text)
        assert entities["bounds"] == bounds
        assert entities["bound_operators"] == operators
