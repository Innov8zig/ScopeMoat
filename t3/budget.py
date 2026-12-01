"""Hard spend guard for T3 API calls. Refuses a call BEFORE it is made if its worst-case cost could
cross any cap. Records actual usage after each call in a local ledger (t3/.ledger.json, gitignored).

Caps (USD), all well under the $25 monthly limit of the Claude Console workspace "ScopeGuard" (its real name):
  per run   1.00   (one repair session)
  per day   5.00   (Pacific date)
  lifetime 20.00   (everything in the ledger)
A cap can be lowered by argument, never raised above these ceilings.
"""
import datetime
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CEILINGS = {"run": 1.00, "day": 5.00, "lifetime": 20.00}
PACIFIC = datetime.timezone(datetime.timedelta(hours=-8))


class BudgetExceeded(RuntimeError):
    pass


def prices():
    with open(os.path.join(HERE, "prices.json"), encoding="utf-8") as f:
        return json.load(f)["models"]


def cost(model, input_tokens, output_tokens):
    p = prices().get(model)
    if p is None:
        raise BudgetExceeded(f"no verified price for model {model!r}; add it to t3/prices.json from the pricing page first")
    return input_tokens / 1e6 * p["input"] + output_tokens / 1e6 * p["output"]


def worst_case_input_tokens(text):
    # Conservative upper bound: one token per 2 characters (real tokenizers average about 4).
    return len(text) // 2 + 64


class Budget:
    def __init__(self, run_cap=None, day_cap=None, lifetime_cap=None, ledger=None):
        caps = {"run": run_cap, "day": day_cap, "lifetime": lifetime_cap}
        self.caps = {k: min(v, CEILINGS[k]) if v is not None else CEILINGS[k] for k, v in caps.items()}
        self.ledger = ledger or os.path.join(HERE, ".ledger.json")
        self.run_spent = 0.0

    def _entries(self):
        if not os.path.exists(self.ledger):
            return []
        with open(self.ledger, encoding="utf-8") as f:
            return json.load(f)

    def spent(self):
        entries = self._entries()
        today = datetime.datetime.now(PACIFIC).date().isoformat()
        return {"run": self.run_spent,
                "day": sum(e["usd"] for e in entries if e["date"] == today),
                "lifetime": sum(e["usd"] for e in entries)}

    def preflight(self, model, prompt_text, max_tokens):
        """Raise BudgetExceeded unless the worst case of this call fits every cap."""
        worst = cost(model, worst_case_input_tokens(prompt_text), max_tokens)
        spent = self.spent()
        for k in ("run", "day", "lifetime"):
            if spent[k] + worst > self.caps[k]:
                raise BudgetExceeded(f"{k} cap ${self.caps[k]:.2f}: spent ${spent[k]:.4f} + worst case ${worst:.4f} would exceed it")
        return worst

    def record(self, model, input_tokens, output_tokens, note=""):
        usd = cost(model, input_tokens, output_tokens)
        entries = self._entries()
        entries.append({"date": datetime.datetime.now(PACIFIC).date().isoformat(),
                        "time": datetime.datetime.now(PACIFIC).isoformat(timespec="seconds"),
                        "model": model, "input_tokens": input_tokens, "output_tokens": output_tokens,
                        "usd": round(usd, 6), "note": note})
        tmp = self.ledger + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(entries, f, indent=1)
        os.replace(tmp, self.ledger)
        self.run_spent += usd
        return usd
