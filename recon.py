import pandas as pd

EXCHANGE_MAP = {"CME": "XCME", "EUREX": "XEUR","ICE": "IFLL"} 
PRODUCT_MAP = {"ERB": "I", "SR3" : "SR3", "FGBL": "FGBL"} 

KEY = ['trade_date', 'client_group_code', 'exchange_code', 'contract_code',
       'contract_month', 'contract_year', 'call_put', 'strike']
VALUE_COLS = ["trade_volume", "line_volume", "trade_revenue", "line_amount",
              "trade_rate_max","trade_rate_min", "line_rate_max", "line_rate_min"]
OUT_COLS = ["break_type", "reason", "next_step"] + KEY + VALUE_COLS + ["reference_id"]

REASON = {
    "VOLUME_DIFF": "Settlement volume differs from our booked trades.",
    "RATE_DIFF": "Fee rate on the settlement line differs from the rate in our exchange data.",
    "VOLUME_AND_RATE_DIFF": "Both volume and fee rate differ from our exchange data.",
    "AMOUNT_DIFF": "Volume and rate agree, but the fee amount differs by more than rounding.",
    "REJECTED": "The payer (clearing broker) rejected the line.",
    "WRONG_ENTITY": "The line was sent to the wrong legal entity: the entity in client_group_code does not match participant_id.",
    "NO_TRADE": "Settlement line has no matching trade in our exchange data.",
    "NO_LINE": "We have trades but no settlement line, so the fee is not claimed.",
    "MIXED_TRADE_RATES": "Trades in this group have different fee rates, although volume and amount match the platform line.",
    "MIXED_LINE_RATES": "Platform lines in this group have different rates, although volume and amount match our trades.",
}

NEXT_STEP = {
    "VOLUME_DIFF": "Compare our trades with the line. If our booking is wrong, fix it; if the line is wrong, ask the payer to correct it. Affirm only once the volumes agree.",
    "RATE_DIFF": "Check the rate in the give-up agreement. If the line is wrong, ask the payer to amend it; if our rate is wrong, correct it. Do not affirm until the rates agree.",
    "VOLUME_AND_RATE_DIFF": "Check the trades and the give-up agreement. Resolve volume and rate before affirming.",
    "AMOUNT_DIFF": "Recalculate the fee from volume and rate and ask the payer to correct the amount.",
    "REJECTED": "Contact the clearing broker to find out why it rejected the line, fix the cause and ask them to approve again.",
    "WRONG_ENTITY": "Do not affirm. Ask the payer to cancel the line and resubmit it under the correct legal entity.",
    "NO_TRADE": "Check whether the trade is missing or mis-booked on our side (date, account, contract). If no trade exists, do not affirm and ask the payer to withdraw the line.",
    "NO_LINE": "Check whether the line exists under different details (date, client, contract). If it is missing, ask for it to be created on the settlement platform, otherwise we will not be paid.",
    "MIXED_TRADE_RATES": "Check the rate of each trade in the group against the agreed fee schedule.",
    "MIXED_LINE_RATES": "Ask the platform why lines in the same group carry different rates.",
}



def group_reason(row):
    if row['_merge'] == 'left_only':
        return 'NO_LINE'
    if row['_merge'] == 'right_only':
        return 'NO_TRADE'
    volume_ok = row["trade_volume"] == row["line_volume"]
    rate_ok = abs(row["trade_rate_max"] - row["line_rate_max"]) < 1e-9
    amount_ok = abs(round(row["trade_revenue"] - row["line_amount"], 2)) <= 0.01 * row["line_count"]
    if not volume_ok and not rate_ok:
        return "VOLUME_AND_RATE_DIFF"
    if not volume_ok:
        return "VOLUME_DIFF"
    if not rate_ok:
        return "RATE_DIFF"
    if not amount_ok:
        return "AMOUNT_DIFF"
    
    if row["trade_rate_max"] != row["trade_rate_min"]:
        return 'MIXED_TRADE_RATES'
    if row["line_rate_max"] != row["line_rate_min"]:
        return 'MIXED_LINE_RATES'
    return "MATCH"


def line_outcome(row):
    if row["receiver_state"] == "Affirmed":
        return "ALREADY_AFFIRMED"
    if not row["entity_ok"]:
        return "WRONG_ENTITY"
    if row["group_rejected"]:
        return "REJECTED"
    if row["group_reason"] != "MATCH":
        return row["group_reason"]
    return "AFFIRM"


def amount_at_risk(row):
    ours = row['trade_revenue']
    their = row['line_amount']
    if row['break_type'] == 'NO_LINE': # Payer won't pay us. We have an entry, payer doesn't
        return ours
    if row['break_type'] in ["VOLUME_DIFF", "RATE_DIFF",
                             "VOLUME_AND_RATE_DIFF", "AMOUNT_DIFF","MIXED_TRADE_RATES", "MIXED_LINE_RATES"]:
        return abs(ours - their)
    if row['break_type'] in ["NO_TRADE", "REJECTED", "WRONG_ENTITY"]:
        return their
    raise ValueError(f"No amount_at_risk rule for break type: {row['break_type']}")

def run_reconciliation(exchange_data, settlement_data, date_from= None, date_to = None, clients= None):
    
    # 1. copies, dates, client code
    trades = exchange_data.copy()
    lines = settlement_data.copy()
    trades['trade_date'] = pd.to_datetime(trades['trade_date'])
    lines['trade_date'] = pd.to_datetime(lines['trade_date'])
    trades['client_group_code'] = trades['account'].str[:3] + trades['account'].str[4:8]

    # 2. period and client filters
    if date_from is not None:
        trades = trades[trades['trade_date'] >= pd.to_datetime(date_from)]
        lines = lines[lines['trade_date'] >= pd.to_datetime(date_from)]
    if date_to is not None:
        trades = trades[trades['trade_date'] <= pd.to_datetime(date_to)]
        lines = lines[lines['trade_date'] <= pd.to_datetime(date_to)]
    if clients is not None:
        trades = trades[trades['client_group_code'].isin(clients)]
        lines = lines[lines['client_group_code'].isin(clients)]

    # 3. scope: count what is left out, then drop it
    scope_info = {"manual_trades": int(trades['manual_invoicing'].sum()),
                  "ignored_lines": int(lines['ignore'].sum())}
    trades = trades[trades['manual_invoicing'] == False].copy()
    lines = lines[lines['ignore'] == False].copy()

    # 4. common names in both tables
    trades['exchange_code'] = trades['exchange'].map(EXCHANGE_MAP)
    missing = trades.loc[trades['exchange_code'].isna(), 'exchange'].unique()
    if len(missing):
        raise ValueError(f"Unknown exchange names, add them to the mapping: {sorted(missing)}")
    
    unknown_products = set(trades['product_code']) - set(PRODUCT_MAP)
    if unknown_products:
        raise ValueError(f"Unknown product names, add them to the mapping: {sorted(unknown_products)}")
    trades['contract_code'] = trades['product_code'].replace(PRODUCT_MAP)

    lines = lines.rename(columns={"settlement_exchange_code": "exchange_code",
                                  "settlement_contract_code": "contract_code"})
    lines['call_put'] = lines['call_put'].fillna('F')
    lines['strike'] = lines['strike'].fillna(0.0)
    trades['strike'] = trades['strike'].fillna(0.0)

    # 5. Grouping and merging.
    trades_grouped = trades.groupby(KEY, as_index=False).agg(
        trade_volume=('volume', 'sum'), trade_rate_min=('fee_rate_per_lot', 'min'),
        trade_rate_max = ('fee_rate_per_lot', 'max'),
        trade_revenue=('revenue_gross', 'sum'), trade_count=('trade_id', 'count'))
    lines_grouped = lines.groupby(KEY, as_index=False).agg(
        line_volume=('volume', 'sum'), line_amount=('give_up_amount', 'sum'),
        line_rate_min=('give_up_rate', 'min'),line_rate_max=('give_up_rate', 'max'),
        line_count=('reference_id', 'count'))
    merged = trades_grouped.merge(lines_grouped, how='outer', on=KEY, indicator=True)
    merged['group_reason'] = merged.apply(group_reason, axis=1)

    # 6. Outcome for every line for settlement table.
    lines['entity_ok'] = lines['client_group_code'].str[:3] == lines['participant_id'].str[-3:] #entity check
    lines['rejected'] = lines['payer_state'] == 'Rejected'
    lines_result = lines.merge(merged[KEY + ['group_reason']], on=KEY, how='left')
    lines_result['group_rejected'] = lines_result.groupby(KEY)['rejected'].transform('any')
    lines_result['outcome'] = lines_result.apply(line_outcome, axis=1)
    lines_result['reason'] = lines_result['outcome'].map(REASON)
    lines_result['next_step'] = lines_result['outcome'].map(NEXT_STEP)

    # 7. Unified break list.
    breaks = lines_result[~lines_result['outcome'].isin(['AFFIRM', 'ALREADY_AFFIRMED'])]
    line_breaks = breaks.merge(merged[KEY + VALUE_COLS], on=KEY, how='left')
    line_breaks = line_breaks.rename(columns={'outcome': 'break_type'})[OUT_COLS]

    no_line = merged[merged['group_reason'] == 'NO_LINE'].copy()
    no_line['break_type'] = no_line['group_reason']
    no_line['reason'] = no_line['break_type'].map(REASON)
    no_line['next_step'] = no_line['break_type'].map(NEXT_STEP)
    no_line['reference_id'] = None
    no_line = no_line[OUT_COLS]

    all_breaks = pd.concat([line_breaks, no_line], ignore_index=True)

    # 8. Urgency
    if all_breaks.empty:
        all_breaks['amount_at_risk'] = pd.Series(dtype=float)
    else:
        all_breaks['amount_at_risk'] = all_breaks.apply(amount_at_risk, axis=1).round(2)
    as_of = pd.concat([trades['trade_date'], lines['trade_date']]).max()
    all_breaks['age_days'] = (as_of - all_breaks['trade_date']).dt.days
    all_breaks = all_breaks.sort_values(['amount_at_risk', 'age_days'],
                                        ascending=[False, False],
                                        kind='stable').reset_index(drop=True)
    return all_breaks, lines_result, trades, lines, scope_info