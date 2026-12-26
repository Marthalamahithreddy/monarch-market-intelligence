"""Reading files: Excel and CSV, what is suggested, and what is saved."""

import base64
import io
import zipfile
import zlib
from datetime import date, datetime

import openpyxl
import pytest
from fastapi.testclient import TestClient
from test_portfolio import bars, brief, trade, world  # noqa: F401

from app import main, portfolio, tables

client = TestClient(main.app)
HEAD = "date,symbol,side,shares,price\n"


def excel(**sheets) -> bytes:
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


NAMES = ["Trade Date", "Action", "Symbol", "Quantity", "Price", "Fees & Comm"]
ROW = [datetime(2025, 1, 15), "Buy", "AAA", 10, 100.5, 1]


def test_an_excel_file_gives_the_same_trades_as_a_csv_file(world):  # noqa: F811
    rows = [["Transactions of account 123"], [], NAMES, ROW, [date(2025, 2, 3), "Sell", "AAA", -4, "$101.00", None]]
    found = portfolio.look(excel(Trades=rows))
    expected = [("2025-01-15", "buy", "AAA", 10, 100.5, 1), ("2025-02-03", "sell", "AAA", 4, 101, 0)]
    assert brief(found["trades"]) == expected and found["problems"] == []
    assert [t["line"] for t in found["trades"]] == [4, 5]
    text = "Trade Date\tAction\tSymbol\tQuantity\tPrice\tFees & Comm\n01/15/2025\tBuy\tAAA\t10\t100.5\t1\n"
    for data in (text.encode("utf-16"), text.encode("utf-8-sig"), text.replace("\t", ",").encode("cp1252")):
        assert brief(portfolio.look(data)["trades"]) == expected[:1]


def test_the_sheet_with_trades_is_found_and_can_be_changed(world):  # noqa: F811
    data = excel(Summary=[["Hello"]], Y2025=[NAMES, ROW], Y2026=[NAMES, [datetime(2026, 1, 15), *ROW[1:]]])
    found = portfolio.look(data)
    assert (found["sheets"], found["sheet"], found["trades"][0]["day"]) == (["Y2025", "Y2026"], "Y2025", "2025-01-15")
    assert portfolio.look(data, sheet="Y2026")["trades"][0]["day"] == "2026-01-15"
    with pytest.raises(portfolio.BadTrade, match="must name the columns"):
        portfolio.look(excel(Summary=[["Hello"]]))


def bomb() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * (tables.UNPACKED + 1))
    return out.getvalue()


@pytest.mark.parametrize(
    ("make", "says"),
    [
        (lambda: b"\xd0\xcf\x11\xe0" + b"\0" * 600, "has a password or is damaged"),
        (lambda: b"%PDF-1.7 ...", "PDF"),
        (lambda: b"<html><table></table></html>", "web page"),
        (lambda: excel(A=[NAMES, ROW])[:3000], "could not be read"),
        (lambda: b"PK\x03\x04 nonsense", "could not be read"),
        (bomb, "too large"),
        (lambda: b"\x89PNG\r\n\0\0\0", "not a CSV or Excel"),
        (lambda: b"", "must name the columns"),
        (lambda: b"x" * (tables.BIGGEST + 1), "5 MB"),
    ],
)
def test_other_files_are_refused_with_the_reason(world, make, says):  # noqa: F811
    response = client.put("/api/portfolio/file", content=make())
    assert response.status_code in (413, 422) and says in response.json()["detail"]


def test_a_formula_is_never_run():
    assert tables.read(excel(A=[["=1+1", '=HYPERLINK("http://x.example")']]))["A"] == [[]]


def test_a_trade_much_like_a_saved_one_is_shown_and_not_suggested(world):  # noqa: F811
    portfolio.add([trade(), trade("BBB", price=50.0)])
    # The day the money moved and a rounded price; then a different number of shares; then a week later.
    text = HEAD + "2025-01-16,AAA,buy,10,100.2\n2025-01-16,BBB,buy,12,50\n2025-01-24,AAA,buy,10,100\n"
    near, more, later = portfolio.look(text.encode())["trades"]
    assert (near["kind"], near["add"]) == ("near", False) and "Jan 15, 2025, 10 at $100.00" in near["why"]
    assert more["add"] and later["add"] and more["why"] is later["why"] is None


def test_an_exact_match_is_not_also_taken_as_a_near_one(world):  # noqa: F811
    # The same purchase on two days in a row. Both are saved, and the file has a third.
    portfolio.add([trade(day="2025-01-15"), trade(day="2025-01-16")])
    text = HEAD + "2025-01-17,AAA,buy,10,100\n2025-01-15,AAA,buy,10,100\n2025-01-16,AAA,buy,10,100\n"
    assert [t["kind"] for t in portfolio.look(text.encode())["trades"]] == ["new", "same", "same"]


def test_a_wrong_date_or_price_is_pointed_out(world):  # noqa: F811
    world["AAA"] = bars(splits={"2025-06-02": 4})
    text = HEAD + "2025-01-18,AAA,buy,1,400\n2025-01-15,AAA,buy,1,400\n2025-01-15,AAA,buy,2,100\n"
    closed, right, wrong = portfolio.look(text.encode())["trades"]
    assert "closed" in closed["why"] and right["why"] is None  # $400 before a 4-for-1 split is $100 now
    assert "$396.00 to $404.00" in wrong["why"] and wrong["add"]


def test_missing_purchases_stop_only_their_own_stock(world):  # noqa: F811
    text = HEAD + "2025-02-03,AAA,sell,5,100\n2025-02-04,AAA,buy,1,100\n2025-02-03,BBB,buy,1,50\n"
    found = portfolio.look(text.encode())
    assert [(t["kind"], t["add"]) for t in found["trades"]] == [("short", False)] * 2 + [("new", True)]
    assert "more AAA shares would be sold" in found["problems"][0]
    chosen = {"trades": found["trades"]}
    assert client.post("/api/portfolio/import", json=chosen).status_code == 422 and portfolio.saved() == []
    chosen["trades"] = [t for t in found["trades"] if t["add"]]
    assert client.post("/api/portfolio/import", json=chosen).status_code == 204
    assert brief(portfolio.saved()) == [("2025-02-03", "buy", "BBB", 1, 50, 0)]
    assert client.post("/api/portfolio/import", json={"trades": []}).status_code == 422


def test_other_currencies_and_missing_prices_are_left_out_openly(world):  # noqa: F811
    text = "Currency,Symbol,Date/Time,Quantity,T. Price,Comm/Fee\n" + "USD,AAA,2025-01-15 09:31:00,10,100,-1\n"
    text += "GBP,BBB,2025-01-15 09:31:00,10,100,-1\n"
    found = portfolio.look(text.encode())
    assert brief(found["trades"]) == [("2025-01-15", "buy", "AAA", 10, 100, 1)]
    assert found["problems"] == ["1 trade is not in US dollars."]
    assert portfolio.look((HEAD + "2025-01-15,AAA,buy,1,\n").encode())["problems"] == ["Line 2: it has no price."]


def test_dates_that_excel_may_have_turned_around_are_refused(world):  # noqa: F811
    rows = [NAMES, ROW, ["25/01/2025", *ROW[1:]]]
    with pytest.raises(portfolio.BadTrade, match="two kinds of dates"):
        portfolio.look(excel(A=rows))


# A real .xls file, packed: two trades on one sheet, and a hidden sheet.
OLD = """
    eNrtWE1oE0EU/mazadLSJmlthVYooWDVWCjixUu7plR7aUJiBX8QNG0WDI2JpOkhHrRacxQET/5cCvXgJerFH1RQEPEgVPQgCEKjxx5EUPDQdn
    3zdlPbmEIDGqjsF+bNzJt538zOezM72bdzzfMz9zuKKEM/HFg26lG3Sico1ZcqPlC7YchiKXdTMmxsKtS7yZF1TjxpeuOSPpT+LkLBPfUFSeAz
    pRM4i3A6pftriAGeQ0zIOfQJlWJPwS1KHrTzvFpYjrHcwvIu933Kcj9rrrDso77z4jjmtHBgnxXHR5UubvOQFHjINh9ZswdteC3j+MJVYfZ1Ip
    hJxJKbrKFTbcQsyKVDekrPyLoXt9EAhEK9g4O9xwjzaCV3z+KH4Qe+l/b1c7+tr61egPQ/1+pd6+jd5MRy/TVFBaZgnBIymPMU1CHV3MqHM7G4
    PpFHE6brzNgIp7P6xCKiMhL4LKeeg7GsTs3BsWwinaLCSO7MaDpJh3l0MpbKJrI5JxDJJMZ0BzAwmSOLYDAyTNmInkxS/9OJeFxPMSEfJr41h0
    kTb7FGknF4udzMG81Hz7J459u70GhEO8maKX6BmK+Z7fKZYOCitCBjD7c4WNJ0EGCL3SwvMes2LnewbKU+lHdH2qzCwWnuc5lbu2mcvYz32o5V
    5Z1Uzi9EH3Xmv2i7qFwYKp5rLXzQZtBFSxUne/mbRo/oETeuSzzWSrmwDqRPLNv/OJzcis+au2G9S71YYieA1kPCrMnVESs1xVors+agmmOlpl
    JNtZhFGfN5pYF1LSi8VLi/YGanZS2YWXrnGfURzBzgmdxsFsQqOZUKnObB2//K5DR96bI4lTWcCnMuOCTn12HJ2a+04IEkoMP5N2oRNWJFbtao
    ERWjRj43ryoqraoNGzZs2LBhw8Y6EHzNNK/WqnW5lhcwl/VdZ4nSsv2Z5L/FIaTpl6W/lAeQojyDXFXxsxVOUeISG7QpfS+UOEKjZzCOUZ7HeN
    XxSxdosfp5Nmzo+3tbqNrxl6uZ5z8e/xfFRBiH
"""


def test_an_old_excel_file_is_read_like_a_new_one(world):  # noqa: F811
    data = zlib.decompress(base64.b64decode(OLD))
    assert tables.read(data) == {
        "Trades": [
            ["Date", "Action", "Symbol", "Quantity", "Price"],
            ["2024-03-04", "Buy", "AAPL", "10", "175.1"],
            ["2024-06-12", "Sell", "AAPL", "2.5", "213.07"],
        ]
    }
    response = client.put("/api/portfolio/file", content=data)
    assert response.status_code == 200, response.json()
    with pytest.raises(tables.BadFile, match="damaged"):
        tables.read(data[:3000])
