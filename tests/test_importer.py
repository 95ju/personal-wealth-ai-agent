# Test written during the lessons, for the CSV importer (designed by the user)
from wealth_agent.importer import import_bank_csv


def test_importer_rent_is_negative():
    payments = import_bank_csv("data/sample_bank_export.csv")
    rent = []
    for p in payments:
        if "rent" in p["description"]:
            rent.append(p)
    assert len(rent) > 0
    for p in rent:
        assert p["amount"] < 0
