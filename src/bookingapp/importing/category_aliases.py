"""Old Chinese category names used in spreadsheets, mapped to the current category names.

A test checks that every target exists in the seeded categories.
"""

from __future__ import annotations

from collections.abc import Iterable

from bookingapp.importing.csv_reader import strip

ALIASES = {
    "衣-服装": "CL - Apparel",
    "衣-清洁": "CL - Laundry & Cleaning",
    "衣-理发": "CL - Haircuts",
    "食-EO": "FO - Eating Out",
    "食-食材": "FO - Groceries",
    "住-房贷": "HO - Mortgage",
    "住-保险": "HO - Insurance",
    "住-房税": "HO - Property Tax",
    "住-维修": "HO - Repairs",
    "住-装修": "HO - Renovation",
    "住-日杂": "HO - Household Supplies",
    "住-通讯": "HO - Phone & Internet",
    "住-绿植": "HO - Plants",
    "住-礼品": "HO - Gifts",
    "行-汽油": "TR - Gas",
    "行-保险": "TR - Insurance",
    "行-维修": "TR - Repairs",
    "行-车贷": "TR - Car Loan",
    "行-停车": "TR - Parking",
    "行-公共交通": "TR - Public Transit",
    "娃-玩具": "KI - Toys",
    "娃-教育": "KI - Education",
    "娱-运动": "EN - Sports",
    "娱-旅游": "EN - Travel",
    "娱-书": "EN - Books",
    "娱-彩票": "EN - Lottery",
    "健康-医疗": "HE - Medical",
    "健康-药": "HE - Medicine",
    "健康-保险": "HE - Insurance",
}


def resolve(raw: str | None, categories: Iterable[dict]) -> dict | None:
    """Resolves a category as written in a file: first the alias table, then an existing
    category name ignoring case. Surrounding whitespace is ignored."""
    if raw is None:
        return None
    text = strip(raw)
    name = ALIASES.get(text, text).lower()
    return next((c for c in categories if c["name"].lower() == name), None)
