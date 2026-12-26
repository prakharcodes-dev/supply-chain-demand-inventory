import io
import pandas as pd
import pytest
from backend.services import data, schema

def test_alternative_names_are_reviewable():
    frame = pd.DataFrame({"Order Date": ["2024-01-01"], "SKU": ["A1"],
                          "Qty Sold": [12], "Stock Level": [20]})
    result = schema.inspect(frame)
    assert result["mapping"]["date"] == "Order Date"
    assert result["mapping"]["product_id"] == "SKU"
    assert result["mapping"]["demand"] == "Qty Sold"
    assert result["mapping"]["inventory_on_hand"] == "Stock Level"
    assert result["suggestions"]["demand"][0]["reason"]

def test_uncertain_fields_require_confirmation():
    frame = pd.DataFrame({"When": ["2024-01-01"], "Code": ["A1"], "Qty": [12]})
    result = schema.inspect(frame)
    assert result["mapping"]["date"] is None
    assert result["mapping"]["demand"] is None
    assert result["suggestions"]["date"][0]["column"] == "When"
    assert result["suggestions"]["demand"][0]["column"] == "Qty"
    assert result["suggestions"]["product_id"][0]["column"] == "Code"

def test_semicolon_csv():
    frame = data.read_table(b"Order Date;SKU;Qty Sold\n2024-01-01;A1;12\n", "sales.csv")
    assert schema.inspect(frame)["mapping"]["demand"] == "Qty Sold"

def test_excel_cover_sheet_and_title_are_skipped():
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame([["Monthly report"]]).to_excel(writer, sheet_name="Cover", index=False, header=False)
        pd.DataFrame([["Sales report", None, None], ["Order Date", "SKU", "Qty Sold"],
                      ["2024-01-01", "A1", 12]]).to_excel(writer, sheet_name="Sales", index=False, header=False)
    frame = data.read_table(buffer.getvalue(), "sales.xlsx")
    info = schema.inspect(frame)
    assert info["source"]["sheet"] == "Sales"
    assert info["source"]["header_row"] == 2
    assert info["mapping"]["demand"] == "Qty Sold"

def test_header_only_is_explained():
    with pytest.raises(ValueError, match="No data rows"):
        data.read_table(b"date,product_id,demand\n", "empty.csv")
