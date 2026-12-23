"""A symbol search lists contracts by expiry, not by the text of their names.

OpenAlgo symbology writes the day before the month, so as text 02FEB27 sorts
above 29DEC26. A search returns only its first rows, so on a real NFO list the
options of the current expiry were not just far down: they were missing (#1754).
"""

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest

import database.token_db_enhanced as tde

CONTRACT = re.compile(r"^.+?(\d{2})([A-Z]{3})(\d{2})(?:FUT|(\d+)(?:CE|PE))$")


def _row(number: int, symbol: str, exchange: str) -> SimpleNamespace:
    contract = CONTRACT.match(symbol) if exchange != "NSE" else None
    return SimpleNamespace(
        symbol=symbol,
        brsymbol=symbol,
        name=symbol,
        exchange=exchange,
        brexchange=exchange,
        token=f"t{number}",
        expiry="-".join(contract.group(1, 2, 3)) if contract else None,
        strike=float(contract.group(4) or 0) if contract else None,
        lotsize=1,
        instrumenttype=None,
        tick_size=0.05,
    )


def _search(query: str, symbols: list[str], exchange: str = "NFO", limit: int = 500) -> list[str]:
    snap = tde._build_snapshot([_row(i, s, exchange) for i, s in enumerate(symbols)], "test")
    cache = tde.BrokerSymbolCache()
    return [row.symbol for row in cache.search_symbols(query, exchange, limit, snap=snap)]


@pytest.mark.parametrize(
    ("query", "exchange", "in_order"),
    [
        (
            "CRUDEOIL",
            "MCX",
            [
                "CRUDEOIL19JAN27FUT",
                "CRUDEOIL19FEB27FUT",
                "CRUDEOIL19APR27FUT",
                "CRUDEOIL17DEC27FUT",
            ],
        ),
        # One strike across expiries, and each underlying kept together.
        (
            "NIFTY 26000",
            "NFO",
            [
                "NIFTY29DEC2626000CE",
                "NIFTY29DEC2626000PE",
                "NIFTY05JAN2726000CE",
                "NIFTY02FEB2726000CE",
                "FINNIFTY29DEC2626000CE",
                "FINNIFTY25JAN2726000CE",
            ],
        ),
        # A longer strike does not push a contract below the next expiry.
        (
            "GOLDM",
            "MCX",
            [
                "GOLDM29DEC2697500CE",
                "GOLDM29DEC2699500PE",
                "GOLDM29DEC26100000CE",
                "GOLDM29JAN2797500CE",
            ],
        ),
        # `60ONE29` has the shape of a date.
        ("360ONE", "NFO", ["360ONE29DEC26FUT", "360ONE25JAN27FUT", "360ONE23FEB27FUT"]),
    ],
)
def test_contracts_come_nearest_expiry_first(query, exchange, in_order):
    assert _search(query, sorted(in_order), exchange) == in_order


def test_the_current_expiry_is_inside_the_limit():
    later = [f"BANKNIFTY23FEB27{strike}CE" for strike in range(40000, 100000, 100)]
    current = ["BANKNIFTY29DEC2659000CE", "BANKNIFTY29DEC2659000PE"]

    assert _search("BANKNIFTY", later + current, limit=500)[:2] == current


def test_futures_are_not_crowded_out_by_options_that_expire_sooner():
    options = [f"CRUDEOIL15JAN27{strike}PE" for strike in range(3000, 9000, 10)]
    futures = ["CRUDEOIL19JAN27FUT", "CRUDEOIL19FEB27FUT", "CRUDEOILM19JAN27FUT"]

    assert _search("CRUDEOIL", options + futures, "MCX", limit=500)[:3] == futures


def test_cash_names_still_go_shortest_first():
    # ACE ends in CE by chance and is not an option.
    assert _search("AC", ["ACEINTEG", "ACE", "ACC"], "NSE") == ["ACC", "ACE", "ACEINTEG"]
