from recon import group_reason, amount_at_risk, line_outcome

def make_line(**kw):
    base = {"receiver_state": "Neutral", "entity_ok": True,
            "group_rejected": False, "group_reason": "MATCH"}
    base.update(kw)
    return base


def test_clean_line_is_affirmed():
    assert line_outcome(make_line()) == "AFFIRM"


def test_already_affirmed_is_not_new_work():
    assert line_outcome(make_line(receiver_state="Affirmed")) == "ALREADY_AFFIRMED"


def test_wrong_entity_is_not_affirmed_even_if_amounts_match():
    assert line_outcome(make_line(entity_ok=False)) == "WRONG_ENTITY"


def test_rejected_group_blocks_affirm():
    assert line_outcome(make_line(group_rejected=True)) == "REJECTED"


def test_wrong_entity_beats_rejected():
    assert line_outcome(make_line(entity_ok=False, group_rejected=True)) == "WRONG_ENTITY"


def test_mismatch_reason_is_passed_through():
    assert line_outcome(make_line(group_reason="VOLUME_DIFF")) == "VOLUME_DIFF"

def make_row(**kw):
    base = {"_merge": "both", "trade_volume": 100, "line_volume": 100,
            "trade_rate_max": 0.5,"trade_rate_min" :0.5, "line_rate_max": 0.5,"line_rate_min": 0.5,
            "trade_revenue": 50.0, "line_amount": 50.0, "line_count": 1}
    base.update(kw)
    return base


def test_exact_match():
    assert group_reason(make_row()) == "MATCH"


def test_one_cent_rounding_is_not_a_break():
    assert group_reason(make_row(line_amount=49.99)) == "MATCH"


def test_volume_difference():
    assert group_reason(make_row(line_volume=150)) == "VOLUME_DIFF"


def test_amount_at_risk_is_difference_for_volume_diff():
    row = {"break_type": "VOLUME_DIFF", "trade_revenue": 150.0, "line_amount": 187.5}
    assert amount_at_risk(row) == 37.5


def test_mixed_trade_rates_flagged_when_everything_else_matches():
    row = make_row(trade_rate_min =0.4)
    assert group_reason(row) == "MIXED_TRADE_RATES"

def test_mixed_line_rates_flagged_when_everything_else_matches():
    row = make_row(line_rate_min = 0.4)
    assert group_reason(row) == 'MIXED_LINE_RATES'
