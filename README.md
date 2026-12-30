## Small give-up fee reconciliation engine

The engine checks give-up fees in settlement platform's data against exchange data (our data) and says which lines can be affirmed and which are breaks. The engine never changes anything, all initial files are left the same.
Python version is 3.14.5


## How to run
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

results are  written to `output`:
 - `report.html` - summary, breaks most urgent first (based on the amount at risk first, then on days)
 - `affirm_list.csv` - the lines the engine would affirm
 - `breaks.csv` - everything left for the analyst

Optional filters:
 * date_from : date_to (example: `python run.py --from 2026-09-08 --to 2026-09-14`)
 * clients (example: `python run.py --clients ALP0101 ALP0103`)

## Tests
```
python -m pytest -v
```


## How it works
1. **Scope:** Trades with `manual_invoicing = true` and lines from the settlement platform `ignore = true` are left out because they are billed outside the platform
2. **Normalise:** Client code, exchange code, product code are brought to settlement platform's form
3. **Match:** Both sides are summed by key:
    `trade_date + client_group_code + exchange_code + contract_code + contract_month + contract_year + call_put + strike`
4. **Rules:** Volume, rate and amount are compared. The engine also performs entity check.
    (first 3 characters of `client_group_code` = last 3 of `participant_id`)
    The engine would affirm (i.e. would set receiver_state to 'Affirmed') the line only if all the following conditions are met:
        1. The line is not already `Affirmed`.
        2. The entity check passes.
        3. No line in its group is `Rejected`.
        4. Volume and rate are equal on both sides, and the amount differs by at most 0.01 per platform line.

5. **Outcome per line:**  `ALREADY_AFFIRMED`, `AFFIRM`, or a break
   (`VOLUME_DIFF`, `RATE_DIFF`, `REJECTED`, `WRONG_ENTITY`, `NO_TRADE`), plus `NO_LINE` for trades that have no line.
   Every break has a reason, a next step, an amount at risk and an age.

Adding a new exchange or product code is one line in `EXCHANGE_MAP` or `PRODUCT_MAP` in `recon.py`.
## Data
 - You can also generate your own sample data using `make_demo_data.py` from the `tools` folder.
   ### How to run
   ```
   python tools/make_demo_data.py
   ```
   
   Please note that all data - except exchange and product codes - is fictious and generated wis fixed seed.
## Assumptions
 - **Product and exchange codes:** `exchange`,`product_code` columns from exchange_data and `settlement_exchange_code`, `settlement_contract_code` from settlement_data differ from each other. They were brought to the settlement data's form. ( CME->XCME, EUREX->XEUR, ICE->IFLL, ERB->I).
 - **Account, clients:** `BET 0201AXR001` belongs to client group `BET0201` (characters 1-3 and 5-8).
 - **Futures:** in settlement_data `call_put` column only has 2 values (`P` and `C`) instead of 3 (as in exchange_data), the empty lines for futures were filled with `F`. Strike values in both tables for futures are set to 0.00 to avoid having NaN values.
 - **Rounding:** Amount may differ by up to 0.01 per platform line and is still a match.
    The tolerance is applied to the amount only, volume and rate are compared exactly.
 - **Date is a part of the key:** so groups never cross days. This is what makes a period run equal
    the same part of a full run.
 - **Already affirmed lines** count towards the volume of their group but are not new work and are not counted as affirmed by the engine.
 - **Check order**:
    1. Already affirmed
    2. Entity check
    3. Rejected
    4. Mismatch
 - **Amount at risk:** The whole amount for: (`NO_LINE`, `NO_TRADE`, `REJECTED`, `WRONG_ENTITY`);
    the abs difference for: (`VOLUME_DIFF`, `RATE_DIFF`,`MIXED_RATES`)
 - **Rejected** by the payer blocks the whole group, not only the rejected line.
 - **Urgency:** Amount at risk first (in descending order), then age (in days, descending order)
    Age is measured to the latest date in the dataset, so results don't depend on the run date.
 - Amounts shown for a break are totals of its group.


## The Result
 On the supplied data: 55 lines to affirm, 70 already affirmed, 29 breaks.
