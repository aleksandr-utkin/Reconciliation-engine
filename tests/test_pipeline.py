import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))
import pytest

import pandas as pd
from recon import run_reconciliation

DATA = Path(__file__).resolve().parent.parent / "data"
NAN = float("nan")


def trade(trade_id, volume, rate=0.5, **kw):
    row = {"trade_id": trade_id, "trade_date": "2026-09-01", "account": "PUK 0011KWB002",
           "exchange": "CME", "product_code": "SR3", "contract_month": "DEC",
           "contract_year": 2026, "call_put": "F", "strike": NAN, "volume": volume,
           "fee_rate_per_lot": rate, "revenue_gross": volume * rate,
           "manual_invoicing": False}
    row.update(kw)
    return row


def line(ref, volume, rate=0.5, **kw):
    row = {"reference_id": ref, "trade_date": "2026-09-01", "participant_id": "PRSMPUK",
           "client_group_code": "PUK0011", "settlement_exchange_code": "XCME",
           "settlement_contract_code": "SR3", "contract_month": "DEC",
           "contract_year": 2026, "call_put": None, "strike": NAN, "volume": volume,
           "give_up_rate": rate, "give_up_amount": volume * rate,
           "payer_state": "Approved", "receiver_state": "Neutral", "ignore": False}
    row.update(kw)
    return row


def test_rejected_line_blocks_the_whole_group():
    trades = pd.DataFrame([trade("T1", 300)])
    lines = pd.DataFrame([line("L1", 150, payer_state="Rejected"), line("L2", 150)])
    _, lines_result, *_ = run_reconciliation(trades, lines)
    outcomes = lines_result.set_index("reference_id")["outcome"]
    assert outcomes["L1"] == "REJECTED"
    assert outcomes["L2"] == "REJECTED"


def test_several_trades_can_match_one_line():
    trades = pd.DataFrame([trade("T1", 10), trade("T2", 25)])
    lines = pd.DataFrame([line("L1", 35)])
    _, lines_result, *_ = run_reconciliation(trades, lines)
    assert list(lines_result["outcome"]) == ["AFFIRM"]


def test_manual_and_ignored_are_out_of_scope():
    trades = pd.DataFrame([trade("T1", 10), trade("T2", 20, manual_invoicing=True, contract_month="JUN")])
    lines = pd.DataFrame([line("L1", 10),
                          line("L2", 20, ignore=True, contract_month="JUN"),
                          line("L3", 99, contract_month="MAR")])
    all_breaks, lines_result, _, _, scope_info = run_reconciliation(trades, lines)
    assert scope_info == {"manual_trades": 1, "ignored_lines": 1}
    assert sorted(lines_result["reference_id"]) == ["L1", "L3"]
    assert list(all_breaks["break_type"]) == ["NO_TRADE"]


def test_run_without_any_breaks_does_not_crash():
    trades = pd.DataFrame([trade("T1", 10)])
    lines = pd.DataFrame([line("L1", 10)])
    all_breaks, lines_result, *_ = run_reconciliation(trades, lines)
    assert list(lines_result["outcome"]) == ["AFFIRM"]
    assert len(all_breaks) == 0


def test_full_run_on_real_data():
    ex = pd.read_csv(DATA / "exchange_data.csv")
    st = pd.read_csv(DATA / "settlement_data.csv")
    all_breaks, lines_result, *_ = run_reconciliation(ex, st)
    counts = lines_result["outcome"].value_counts()
    assert counts["AFFIRM"] == 55
    assert counts["ALREADY_AFFIRMED"] == 70
    assert len(all_breaks) == 29


def test_period_run_matches_full_run():
    ex = pd.read_csv(DATA / "exchange_data.csv")
    st = pd.read_csv(DATA / "settlement_data.csv")
    _, full, *_ = run_reconciliation(ex, st)
    _, week, *_ = run_reconciliation(ex, st, date_from="2026-03-02", date_to="2026-03-27")
    part = full[(full["trade_date"] >= "2026-03-02") & (full["trade_date"] <= "2026-03-27")]
    pd.testing.assert_series_equal(
        part.set_index("reference_id")["outcome"].sort_index(),
        week.set_index("reference_id")["outcome"].sort_index())

def test_unknown_exchange():
    trades = pd.DataFrame([trade("T1",10,exchange = "NOT_IN_MAP")])
    lines  = pd.DataFrame([line("L1",10,settlement_exchange_code = "NOT_IN_MAP")])
    with pytest.raises(ValueError,match='exchange'):
        run_reconciliation(trades,lines)

def test_unknown_product():
    trades = pd.DataFrame([trade("T1",10,product_code = "NOT_IN_MAP")])
    lines  = pd.DataFrame([line("L1",10,settlement_contract_code = "NOT_IN_MAP")])
    with pytest.raises(ValueError):
        run_reconciliation(trades,lines)