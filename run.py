import argparse
from pathlib import Path
import pandas as pd
from recon import run_reconciliation
from report import build_report


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "output"


def main():
    parser = argparse.ArgumentParser(
        description="Reconcile exchange trades with settlement lines.")
    parser.add_argument("--from", dest="date_from", help="first trade date, YYYY-MM-DD")
    parser.add_argument("--to", dest="date_to", help="last trade date, YYYY-MM-DD")
    parser.add_argument("--clients", nargs="+",
                        help="client group codes, for example PUK0011 PUS0031")
    args = parser.parse_args()

    if args.clients:
        known = set(pd.read_csv(DATA / "clients.csv")["client_group_code"])
        unknown = set(args.clients) - known
        if unknown:
            parser.error(f"Unknown client code(s): {', '.join(sorted(unknown))}")

    exchange_data = pd.read_csv(DATA / "exchange_data.csv")
    settlement_data = pd.read_csv(DATA / "settlement_data.csv")

    all_breaks, lines_result, trades, lines, scope_info = run_reconciliation(
        exchange_data, settlement_data,
        date_from=args.date_from, date_to=args.date_to, clients=args.clients)

    if args.date_from or args.date_to :
        date_min = min(pd.to_datetime(exchange_data['trade_date']).min(),pd.to_datetime(settlement_data['trade_date']).min())
        date_max = max(pd.to_datetime(exchange_data['trade_date']).max(),pd.to_datetime(settlement_data['trade_date']).max())
        
        start = pd.to_datetime(args.date_from) if args.date_from else date_min
        end   = pd.to_datetime(args.date_to) if args.date_to else date_max
        if start > end:
            parser.error(f"Period start {start:%Y-%m-%d} is after period end {end:%Y-%m-%d}.")

        if end < date_min or start > date_max:
            parser.error(f"No data in the period {start:%Y-%m-%d}..{end:%Y-%m-%d}. "
                         f"Data covers {date_min:%Y-%m-%d}..{date_max:%Y-%m-%d}.")

        if start < date_min : 
            print(f"Warning: period starts {start:%Y-%m-%d}, data starts {date_min:%Y-%m-%d}.")

        if end > date_max:
            print(f"Warning: period ends {end:%Y-%m-%d}, data ends {date_max:%Y-%m-%d}")

        
    OUT.mkdir(exist_ok=True)

    affirm = lines_result[lines_result["outcome"] == "AFFIRM"]
    affirm[["reference_id", "trade_date", "client_group_code",
            "volume", "give_up_rate", "give_up_amount"]].to_csv(
        OUT / "affirm_list.csv", index=False)
    all_breaks.to_csv(OUT / "breaks.csv", index=False)
    build_report(all_breaks, lines_result, trades, lines, scope_info,
                 path=OUT / "report.html")

    print(f"{len(affirm)} lines to affirm, {len(all_breaks)} breaks. "
          f"Results are in {OUT}")


if __name__ == "__main__":
    main()