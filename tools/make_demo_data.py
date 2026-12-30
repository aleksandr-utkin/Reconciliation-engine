"""Generate a small, fully fictional data set for the reconciliation tool.

Run:  python make_demo_data.py
Writes (next to this script, in ./demo_data):
    exchange_data.csv, settlement_data.csv, clients.csv, expected_cases.csv

The data is random but reproducible (fixed seed). A set of hand-designed
scenarios is added on top, so every kind of break appears at least once.
expected_cases.csv lists each designed scenario and the outcome the tool
should report for it, which makes the demo easy to check.
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 42
OUT = Path(__file__).resolve().parent / "demo_data"

# client_group_code, name, entity, futures rate, options rate
CLIENTS = [
    ("ALP0101", "Harbor Lane Capital", "ALP", 0.35, 0.75),
    ("ALP0102", "Maple Ridge Macro Fund", "ALP", 0.50, 0.90),
    ("ALP0103", "Willow Creek Asset Management", "ALP", 0.40, 0.60),
    ("BET0201", "Stone Bridge Rates LP", "BET", 0.50, 0.75),
    ("BET0202", "Fern Hollow Partners", "BET", 0.35, 0.60),
]
ACCOUNT_SUFFIXES = ["AXR001", "BMT002", "CVN003", "DLS001"]

# exchange, product, settlement exchange, settlement product, strike range
PRODUCTS = [
    ("ICE", "ERB", "IFLL", "I", (97.75, 98.25)),
    ("CME", "SR3", "XCME", "SR3", (96.0, 96.75)),
    ("EUREX", "FGBL", "XEUR", "FGBL", None),
]
MONTHS = [("DEC", 2026), ("MAR", 2027), ("JUN", 2027)]
VOLUMES = [5, 10, 20, 25, 50, 75, 100, 150, 200, 250, 300, 500]

START = date(2026, 3, 2)
N_DAYS = 20          # weekdays
N_BASE_TRADES = 130  # ordinary trades, each matched by a line


def weekdays(start, n):
    d, out = start, []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


class Builder:
    def __init__(self):
        self.rng = random.Random(SEED)
        self.days = weekdays(START, N_DAYS)
        self.trades = []     # dicts
        self.lines = []      # dicts
        self.used_keys = set()
        self.used_refs = set()
        self.pending_notes = []  # expected_cases rows

    # ---------- small helpers ----------
    def client(self, code=None):
        if code:
            return next(c for c in CLIENTS if c[0] == code)
        return self.rng.choice(CLIENTS)

    def rate_for(self, client, cp):
        return client[3] if cp == "F" else client[4]

    def random_key(self, fresh=True):
        """Pick a random position (date, client, contract...). fresh=True
        guarantees that no earlier position has the same matching key."""
        while True:
            d = self.rng.choice(self.days)
            client = self.client()
            ex, prod, sex, sprod, strikes = self.rng.choice(PRODUCTS)
            if strikes is None:
                month, year, cp, strike = "DEC", 2026, "F", None
            else:
                month, year = self.rng.choice(MONTHS)
                cp = self.rng.choice(["F", "F", "C", "P"])
                if cp == "F":
                    strike = None
                else:
                    steps = int(round((strikes[1] - strikes[0]) / 0.25))
                    strike = strikes[0] + 0.25 * self.rng.randint(0, steps)
            key = (d, client[0], ex, prod, month, year, cp, strike)
            if fresh and key in self.used_keys:
                continue
            self.used_keys.add(key)
            return key

    def add_trade(self, key, volume, rate=None, manual=False):
        d, ccode, ex, prod, month, year, cp, strike = key
        client = self.client(ccode)
        rate = self.rate_for(client, cp) if rate is None else rate
        suffix = self.rng.choice(ACCOUNT_SUFFIXES)
        t = {
            "trade_id": None,
            "trade_date": d.isoformat(),
            "account": f"{ccode[:3]} {ccode[3:]}{suffix}",
            "exchange": ex, "product_code": prod,
            "contract_month": month, "contract_year": year,
            "call_put": cp,
            "strike": "" if strike is None else str(float(strike)),
            "volume": volume,
            "fee_rate_per_lot": f"{rate:.2f}",
            "revenue_gross": f"{round(volume * rate, 2):.2f}",
            "manual_invoicing": "true" if manual else "false",
            "_key": key,
        }
        self.trades.append(t)
        return t

    def ref_id(self):
        while True:
            r = "STL" + str(self.rng.randrange(10**9, 10**10))
            if r not in self.used_refs:
                self.used_refs.add(r)
                return r

    def add_line(self, key, volume, rate, amount, entity=None,
                 payer="Neutral", receiver="Neutral", ignore=False):
        d, ccode, ex, prod, month, year, cp, strike = key
        client = self.client(ccode)
        sex, sprod = next((p[2], p[3]) for p in PRODUCTS
                          if p[0] == ex and p[1] == prod)
        entity = entity or client[2]
        line = {
            "reference_id": self.ref_id(),
            "trade_date": d.isoformat(),
            "participant_id": "DEMO" + entity,
            "client_group_code": ccode,
            "settlement_exchange_code": sex,
            "settlement_contract_code": sprod,
            "contract_month": month, "contract_year": year,
            "call_put": "" if cp == "F" else cp,
            "strike": "" if strike is None else str(float(strike)),
            "volume": volume,
            "give_up_rate": f"{rate:.4f}",
            "give_up_amount": f"{amount:.2f}",
            "payer_state": payer, "receiver_state": receiver,
            "ignore": "true" if ignore else "false",
            "_key": key,
        }
        self.lines.append(line)
        return line

    # ---------- ordinary data ----------
    def base_data(self):
        groups = {}
        for _ in range(N_BASE_TRADES):
            key = self.random_key(fresh=False)
            vol = self.rng.choice(VOLUMES)
            t = self.add_trade(key, vol)
            groups.setdefault(key, []).append(t)
        for key, ts in groups.items():
            vol = sum(t["volume"] for t in ts)
            rate = float(ts[0]["fee_rate_per_lot"])
            amount = round(sum(float(t["revenue_gross"]) for t in ts), 2)
            receiver = "Affirmed" if self.rng.random() < 0.65 else "Neutral"
            payer = self.rng.choice(["Neutral", "Approved"])
            self.add_line(key, vol, rate, amount, payer=payer, receiver=receiver)

    # ---------- designed scenarios ----------
    # every scenario uses a fresh key, and lines are left in state Neutral
    # so that nothing is hidden behind "already affirmed"
    def scenarios(self):
        # 1. trade without any line
        for _ in range(3):
            key = self.random_key()
            t = self.add_trade(key, self.rng.choice(VOLUMES))
            self.pending_notes.append(("NO_LINE", "NO_LINE", [t], [],
                                       "trade exists, platform sent no line"))
        # 2. line without any trade
        for _ in range(3):
            key = self.random_key()
            client = self.client(key[1])
            rate = self.rate_for(client, key[6])
            vol = self.rng.choice(VOLUMES)
            l = self.add_line(key, vol, rate, round(vol * rate, 2))
            self.pending_notes.append(("NO_TRADE", "NO_TRADE", [], [l],
                                       "platform line, no trade on our side"))
        # 3. volume differs, amount follows the platform volume
        for _ in range(3):
            key = self.random_key()
            vol = self.rng.choice([50, 100, 200])
            t = self.add_trade(key, vol)
            rate = float(t["fee_rate_per_lot"])
            lv = vol + 10
            l = self.add_line(key, lv, rate, round(lv * rate, 2))
            self.pending_notes.append(("VOLUME_DIFF", "VOLUME_DIFF", [t], [l],
                                       f"volume {vol} vs {lv}"))
        # 4. rate differs, volume equal
        for _ in range(3):
            key = self.random_key()
            vol = self.rng.choice([100, 150, 200])
            t = self.add_trade(key, vol)
            rate = float(t["fee_rate_per_lot"])
            lr = round(rate + 0.05, 4)
            l = self.add_line(key, vol, lr, round(vol * lr, 2))
            self.pending_notes.append(("RATE_DIFF", "RATE_DIFF", [t], [l],
                                       f"rate {rate:.2f} vs {lr:.2f}"))
        # 5. volume and rate both differ
        for _ in range(2):
            key = self.random_key()
            vol = self.rng.choice([100, 200])
            t = self.add_trade(key, vol)
            rate = float(t["fee_rate_per_lot"])
            lv, lr = vol - 20, round(rate + 0.10, 4)
            l = self.add_line(key, lv, lr, round(lv * lr, 2))
            self.pending_notes.append(("VOLUME_AND_RATE_DIFF",
                                       "VOLUME_AND_RATE_DIFF", [t], [l],
                                       "both volume and rate differ"))
        # 6. volume and rate equal, amount off by 2.50
        for _ in range(2):
            key = self.random_key()
            vol = self.rng.choice([100, 200])
            t = self.add_trade(key, vol)
            rate = float(t["fee_rate_per_lot"])
            l = self.add_line(key, vol, rate, round(vol * rate + 2.50, 2))
            self.pending_notes.append(("AMOUNT_DIFF", "AMOUNT_DIFF", [t], [l],
                                       "amount is 2.50 higher than volume x rate"))
        # 7. one-cent rounding difference: not a break
        for _ in range(2):
            key = self.random_key()
            vol = self.rng.choice([75, 150])
            t = self.add_trade(key, vol)
            rate = float(t["fee_rate_per_lot"])
            l = self.add_line(key, vol, rate, round(vol * rate + 0.01, 2))
            self.pending_notes.append(("ROUNDING_1_CENT", "AFFIRM", [t], [l],
                                       "amount differs by 0.01, inside tolerance"))
        # 8. wrong legal entity on the line
        for _ in range(3):
            key = self.random_key()
            client = self.client(key[1])
            other = "BET" if client[2] == "ALP" else "ALP"
            vol = self.rng.choice(VOLUMES)
            t = self.add_trade(key, vol)
            rate = float(t["fee_rate_per_lot"])
            l = self.add_line(key, vol, rate, round(vol * rate, 2), entity=other)
            self.pending_notes.append(("WRONG_ENTITY", "WRONG_ENTITY", [t], [l],
                                       "participant entity does not match client"))
        # 9. single rejected line, numbers match
        for _ in range(2):
            key = self.random_key()
            vol = self.rng.choice(VOLUMES)
            t = self.add_trade(key, vol)
            rate = float(t["fee_rate_per_lot"])
            l = self.add_line(key, vol, rate, round(vol * rate, 2),
                              payer="Rejected")
            self.pending_notes.append(("REJECTED", "REJECTED", [t], [l],
                                       "payer rejected the line"))
        # 10. two lines in one group, one rejected: both lines blocked
        for _ in range(2):
            key = self.random_key()
            t1 = self.add_trade(key, 100)
            t2 = self.add_trade(key, 50)
            rate = float(t1["fee_rate_per_lot"])
            l1 = self.add_line(key, 100, rate, round(100 * rate, 2))
            l2 = self.add_line(key, 50, rate, round(50 * rate, 2),
                               payer="Rejected")
            self.pending_notes.append(("REJECTED_GROUP", "REJECTED", [t1, t2],
                                       [l1, l2],
                                       "one rejected line blocks the whole group"))
        # 11. several trades, one line: sums match
        for n in (2, 3, 2, 4):
            key = self.random_key()
            vols = [self.rng.choice([10, 25, 50]) for _ in range(n)]
            ts = [self.add_trade(key, v) for v in vols]
            rate = float(ts[0]["fee_rate_per_lot"])
            l = self.add_line(key, sum(vols), rate, round(sum(vols) * rate, 2))
            self.pending_notes.append(("MANY_TRADES_ONE_LINE", "AFFIRM", ts, [l],
                                       f"{n} trades summed into one line"))
        # 12. trades in one group with different rates, money matches
        for _ in range(2):
            key = self.random_key()
            client = self.client(key[1])
            r1 = self.rate_for(client, key[6])
            r2 = round(r1 + 0.10, 2)
            t1 = self.add_trade(key, 100, rate=r1)
            t2 = self.add_trade(key, 100, rate=r2)
            amount = round(100 * r1 + 100 * r2, 2)
            l = self.add_line(key, 200, r2, amount)
            self.pending_notes.append(("MIXED_TRADE_RATES", "MIXED_TRADE_RATES",
                                       [t1, t2], [l],
                                       f"rates {r1:.2f} and {r2:.2f} in one group"))
        # 13. lines in one group with different rates, money matches
        key = self.random_key()
        client = self.client(key[1])
        r = self.rate_for(client, key[6])
        r_low = round(r - 0.10, 4)
        t1 = self.add_trade(key, 100, rate=r)
        t2 = self.add_trade(key, 100, rate=r)
        l1 = self.add_line(key, 100, r, round(100 * r, 2))
        l2 = self.add_line(key, 100, r_low, round(100 * r, 2))
        self.pending_notes.append(("MIXED_LINE_RATES", "MIXED_LINE_RATES",
                                   [t1, t2], [l1, l2],
                                   "two lines in one group carry different rates"))
        # 14. out of scope: manual invoicing trade + ignored line
        for _ in range(4):
            key = self.random_key()
            vol = self.rng.choice(VOLUMES)
            t = self.add_trade(key, vol, manual=True)
            rate = float(t["fee_rate_per_lot"])
            l = self.add_line(key, vol, rate, round(vol * rate, 2), ignore=True)
            self.pending_notes.append(("OUT_OF_SCOPE_PAIR", "not reported", [t],
                                       [l], "manual trade and ignored line"))
        key = self.random_key()
        t = self.add_trade(key, 20, manual=True)
        self.pending_notes.append(("OUT_OF_SCOPE_TRADE", "not reported", [t], [],
                                   "manual-invoicing trade with no line"))
        key = self.random_key()
        client = self.client(key[1])
        rate = self.rate_for(client, key[6])
        l = self.add_line(key, 25, rate, round(25 * rate, 2), ignore=True)
        self.pending_notes.append(("OUT_OF_SCOPE_LINE", "not reported", [], [l],
                                   "ignored line with no trade"))

    # ---------- output ----------
    def write(self):
        OUT.mkdir(exist_ok=True)
        self.trades.sort(key=lambda t: (t["trade_date"], self.rng.random()))
        for i, t in enumerate(self.trades, 1):
            t["trade_id"] = f"TR{i:05d}"
        self.lines.sort(key=lambda l: (l["trade_date"], l["reference_id"]))

        t_cols = ["trade_id", "trade_date", "account", "exchange",
                  "product_code", "contract_month", "contract_year", "call_put",
                  "strike", "volume", "fee_rate_per_lot", "revenue_gross",
                  "manual_invoicing"]
        l_cols = ["reference_id", "trade_date", "participant_id",
                  "client_group_code", "settlement_exchange_code",
                  "settlement_contract_code", "contract_month", "contract_year",
                  "call_put", "strike", "volume", "give_up_rate",
                  "give_up_amount", "payer_state", "receiver_state", "ignore"]
        with open(OUT / "exchange_data.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=t_cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(self.trades)
        with open(OUT / "settlement_data.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=l_cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(self.lines)
        with open(OUT / "clients.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["client_group_code", "client_name", "entity"])
            for c in CLIENTS:
                w.writerow([c[0], c[1], c[2]])
        rows = []
        for scenario, expected, ts, ls, comment in self.pending_notes:
            rows.append({
                "scenario": scenario, "expected_result": expected,
                "trade_ids": " ".join(t["trade_id"] for t in ts),
                "reference_ids": " ".join(l["reference_id"] for l in ls),
                "comment": comment,
            })
        with open(OUT / "expected_cases.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["scenario", "expected_result",
                                              "trade_ids", "reference_ids",
                                              "comment"])
            w.writeheader()
            w.writerows(rows)
        print(f"{len(self.trades)} trades, {len(self.lines)} lines, "
              f"{len(rows)} designed scenarios -> {OUT}")


def main():
    b = Builder()
    b.base_data()
    b.scenarios()
    b.write()


if __name__ == "__main__":
    main()
