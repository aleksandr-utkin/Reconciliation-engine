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