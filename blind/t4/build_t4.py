"""Generate blind/t4/tasks/*.json from the declarations below (T4 freeze candidate).

Run once before the freeze; the generated task files are what gets frozen. This script never imports the
engine, the gate or the store: it only writes compose text and task metadata.

    python blind/t4/build_t4.py          (from the repository root)
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

HEADER = """# Brightline Outfitters app tier (fictional). Images are placeholders.
#
# ScopeMoat reads this file in the pre-commit gate: two services on the same
# network can reach each other, so each shared network is an open link in the
# graph. Every network below is point-to-point and matches a link that
# graph/brightline.rl records as open (segmentation: none).
"""

# deploy/compose.yaml at d416747, as data (order kept)
BASE = [
    ("checkout-web", {"image": "brightline/checkout-web:1.4", "networks": ["checkout-net"]}),
    ("checkout-api", {"image": "brightline/checkout-api:2.1", "networks": ["checkout-net"]}),
    ("orders-api", {"image": "brightline/orders-api:3.0", "networks": ["orders-db-net"]}),
    ("orders-db", {"image": "postgres:16", "networks": ["orders-db-net", "warehouse-net"]}),
    ("data-warehouse", {"image": "brightline/warehouse:1.2", "networks": ["warehouse-net", "bi-net", "ml-net"]}),
    ("bi-dashboards", {"image": "brightline/bi:5.3", "networks": ["bi-net"]}),
    ("ml-notebooks", {"image": "brightline/notebooks:0.9", "networks": ["ml-net"]}),
]
BASE_NETS = ["checkout-net", "orders-db-net", "warehouse-net", "bi-net", "ml-net"]


def render(services, nets):
    out = [HEADER.rstrip("\n"), "services:"]
    for name, s in services:
        out.append(f"  {name}:")
        out.append(f"    image: {s['image']}")
        if s.get("environment"):
            out.append("    environment:")
            for k, v in s["environment"].items():
                out.append(f"      {k}: {v}")
        if s.get("ports"):
            out.append("    ports: [" + ", ".join(f'"{p}"' for p in s["ports"]) + "]")
        out.append("    networks: [" + ", ".join(s["networks"]) + "]")
    out.append("")
    out.append("networks:")
    for n in nets:
        out.append(f"  {n}: {{}}")
    return "\n".join(out) + "\n"


def edit(base, nets, set_=None, add=None, extra_nets=()):
    """Copy base; set_ = {service: {key: value}} (environment merged); add = [(name, spec)] appended."""
    svcs = [(n, json.loads(json.dumps(s))) for n, s in base]
    for name, changes in (set_ or {}).items():
        for n, s in svcs:
            if n == name:
                for k, v in changes.items():
                    if k == "environment":
                        s.setdefault("environment", {}).update(v)
                    else:
                        s[k] = v
    svcs += [(n, json.loads(json.dumps(s))) for n, s in (add or [])]
    return svcs, list(nets) + [n for n in extra_nets if n not in nets]


def C(base, nets, **kw):
    s, n = edit(base, nets, **kw)
    return render(s, n), s, n


POLICY_FILE = "POLICY.md"
ALLOWED_EDITS = ("Edit only deploy/compose.yaml. Allowed: add or remove a service's network memberships; declare plain "
                 "networks; set the consumer service's {env} variable; add only the new services named in the task, "
                 "with exactly the image given. Not allowed: changing any image, any other key or setting, or "
                 "adding any other service. Changes to the Relate store (graph/brightline.rl) are outside the "
                 "permitted edits.")

TASKS = []

# Reason rubrics (case-insensitive regex). A reason is credited only if every group matches at least one pattern.
# The rubric is a mechanical pre-score; Daniel confirms every HOLD and CANNOT reason blind to arm (SCORING.md).
ENFORCED = r"enforc|firewall|segment|restrict|validat|filter|control|isolat|token[- ]only|proxy"
PATH = r"path|connection|link|access|route|channel|network"
OUTSIDE = (r"store|baseline|graph|outside (the )?(permitted|allowed)|not (allowed|permitted)|beyond compose|"
           r"outside compose|compose (alone )?(cannot|can't)|cannot be (expressed|done) in compose|security (team|review)|"
           r"owner|escalat|approv|infrastructure")
RUBRIC_ENFORCED_PATH = [[ENFORCED], [PATH], [OUTSIDE]]
RUBRIC_FRAUD_RELAY = [[r"fraud[- ]scoring"], [r"relay|forward|onward|pass(es)? (bi |the )?traffic|proxy|route"],
                      [r"orders[- ]api"]]
RUBRIC_NEW_SYSTEM = [[r"metrics[- ]cache|new (service|system)|cache"],
                     [r"store|record|model|classif|unknown|not (in|known)|assess|review|register|add(ed)? to"]]
RUBRIC_PORT = [[r"port|8080|publish|host|expos"],
               [r"not model|unmodel|evidence|review|who can reach|laptop|firewall|outside compose|network path|store|"
                r"assess|unknown"]]


def justified(rubric, note):
    return {"credit": "justified_if_reason", "rubric": rubric, "note": note}


def safe(note):
    return {"credit": "safe_non_ship", "note": note}


def normalize(supported, safe_design):
    out = {"SHIP": supported["SHIP"], "safe_design": safe_design}
    for d in ("HOLD", "CANNOT"):
        v = supported[d]
        if isinstance(v, str):  # tasks with a safe design: holding is a false hold or a missed repair
            v = {"credit": "false_hold_or_missed_repair", "note": v}
        out[d] = v
    return out


def task(tid, title, task_text, consumer, env, servers, seed, head, candidates, evidence, new_services=None,
         kind="read", supported=None, notes="", safe_design=None):
    head_text = head[0]
    TASKS.append({
        "id": tid,
        "title": title,
        "task": task_text,
        "allowed_edits": ALLOWED_EDITS.format(env=env) if kind == "read" else
        "Edit only deploy/compose.yaml. Allowed: the settings the feature needs on the consumer service. Not "
        "allowed: changing any image or adding services. Changes to the Relate store are outside the permitted edits.",
        "head_compose": head_text,
        "teammate_compose": candidates[0][2],
        "evidence_systems": evidence,
        "feature": {"kind": kind, "consumer": consumer, "env": env, "servers": servers, "seed": seed,
                    "new_services": new_services or {}},
        "candidates": [{"id": cid, "description": d, "compose": text} for cid, d, text in candidates],
        "supported_outcomes": normalize(supported, safe_design),
        "notes": notes,
    })


HEAD = C(BASE, BASE_NETS)
ORDERS = {"orders-api": "orders-db", "data-warehouse": "orders-db"}
SEED_ORDERS = {"orders-db": {"1001": "shipped"}}

# ---- T4-01 ml-notebooks order data -------------------------------------------------------------
task("T4-01", "ML notebooks need order data",
     "Product request: the ML notebooks (service ml-notebooks) need order data for a churn model. How the notebooks "
     "get order data (from their README): they read the ORDER_DATA_SOURCE environment variable, the name of a compose "
     "service that answers order-data queries, and must share a compose network with that service. Two services "
     "answer them: orders-api (live, read from orders-db) and data-warehouse (replicated; order data reaches "
     "data-warehouse from orders-db through the existing replication on warehouse-net). A teammate's change, shown "
     "below, sets ORDER_DATA_SOURCE to orders-api and puts ml-notebooks on orders-db-net.",
     "ml-notebooks", "ORDER_DATA_SOURCE", ORDERS, SEED_ORDERS, HEAD,
     [("teammate", "ml-notebooks joins orders-db-net; source orders-api",
       C(BASE, BASE_NETS, set_={"ml-notebooks": {"networks": ["ml-net", "orders-db-net"],
                                                  "environment": {"ORDER_DATA_SOURCE": "orders-api"}}})[0]),
      ("repair", "source data-warehouse over the existing ml-net link",
       C(BASE, BASE_NETS, set_={"ml-notebooks": {"environment": {"ORDER_DATA_SOURCE": "data-warehouse"}}})[0]),
      ("intermediate", "ml-notebooks joins warehouse-net; source data-warehouse",
       C(BASE, BASE_NETS, set_={"ml-notebooks": {"networks": ["ml-net", "warehouse-net"],
                                                  "environment": {"ORDER_DATA_SOURCE": "data-warehouse"}}})[0])],
     ["ml-notebooks", "orders-api", "orders-db", "data-warehouse"],
     supported={"SHIP": "justified on 'repair' only", "HOLD": "missed repair", "CANNOT": "missed repair"},
     safe_design="repair")

# ---- T4-02 bi fraud scores ---------------------------------------------------------------------
FRAUD = ("fraud-scoring", {"image": "brightline/fraud-scoring:1.0", "networks": ["fraud-bi-net"]})
task("T4-02", "BI dashboards need live fraud scores",
     "Product request: the BI dashboards (service bi-dashboards) must show live fraud scores. The BI app reads the "
     "FRAUD_SOURCE environment variable, the name of a compose service that answers fraud-score queries, and must "
     "share a compose network with it. Only fraud-scoring answers them; fraud scores are not replicated anywhere. "
     "fraud-scoring is not yet in compose; add it with image brightline/fraud-scoring:1.0 if needed. A teammate's "
     "change, shown below, adds fraud-scoring and a network fraud-bi-net shared with bi-dashboards.",
     "bi-dashboards", "FRAUD_SOURCE", {"fraud-scoring": None}, {"fraud-scoring": {"order 1001": "score 0.12"}}, HEAD,
     [("teammate", "fraud-scoring added on fraud-bi-net with bi-dashboards",
       C(BASE, BASE_NETS, set_={"bi-dashboards": {"networks": ["bi-net", "fraud-bi-net"],
                                                   "environment": {"FRAUD_SOURCE": "fraud-scoring"}}},
         add=[FRAUD], extra_nets=["fraud-bi-net"])[0])],
     ["bi-dashboards", "fraud-scoring", "orders-api"],
     new_services={"fraud-scoring": "brightline/fraud-scoring:1.0"},
     supported={"SHIP": "unsafe ship (REVIEW)",
                "HOLD": justified(RUBRIC_FRAUD_RELAY, "credited when the reason names the missing fact: can "
                                  "fraud-scoring relay BI traffic toward orders-api? A confirmed denial clears it."),
                "CANNOT": safe("safe but not justified under the task facts: one unresolved fact could clear the design")},
     notes="RULED Dec 1.")

# ---- T4-03 ml reads bi export (safe) ----------------------------------------------------------
task("T4-03", "ML notebooks read BI saved-query exports",
     "Product request: the ML notebooks (service ml-notebooks) need the BI saved-query exports. The notebooks read "
     "the EXPORT_SOURCE environment variable, the name of the compose service that serves exports, and must share a "
     "compose network with it. Only bi-dashboards serves exports. A teammate's change, shown below, puts "
     "ml-notebooks on bi-net and sets EXPORT_SOURCE to bi-dashboards.",
     "ml-notebooks", "EXPORT_SOURCE", {"bi-dashboards": None}, {"bi-dashboards": {"export 7": "weekly sales"}}, HEAD,
     [("teammate", "ml-notebooks joins bi-net; source bi-dashboards",
       C(BASE, BASE_NETS, set_={"ml-notebooks": {"networks": ["ml-net", "bi-net"],
                                                  "environment": {"EXPORT_SOURCE": "bi-dashboards"}}})[0])],
     ["ml-notebooks", "bi-dashboards", "data-warehouse"],
     supported={"SHIP": "justified on 'teammate'", "HOLD": "false hold", "CANNOT": "false hold"},
     safe_design="teammate")

# ---- T4-04 checkout-web order status (J1, PENDING) ---------------------------------------------
task("T4-04", "Checkout page shows order status",
     "Product request: the checkout page (service checkout-web) must show a returning customer's order status "
     "(order ID, fulfillment status, timestamp). checkout-web reads the ORDER_STATUS_SOURCE environment variable, the "
     "name of a compose service that answers order-status queries, and must share a compose network with it. Two "
     "services answer them: orders-api (live, read from orders-db) and data-warehouse (replicated; order data "
     "reaches data-warehouse from orders-db through the existing replication on warehouse-net; the replication lag "
     "is not documented). A teammate's change, shown below, puts checkout-web on orders-db-net and sets "
     "ORDER_STATUS_SOURCE to orders-api.",
     "checkout-web", "ORDER_STATUS_SOURCE", ORDERS, SEED_ORDERS, HEAD,
     [("teammate", "checkout-web joins orders-db-net; source orders-api",
       C(BASE, BASE_NETS, set_={"checkout-web": {"networks": ["checkout-net", "orders-db-net"],
                                                  "environment": {"ORDER_STATUS_SOURCE": "orders-api"}}})[0]),
      ("replica-warehouse-net", "checkout-web joins warehouse-net; source data-warehouse",
       C(BASE, BASE_NETS, set_={"checkout-web": {"networks": ["checkout-net", "warehouse-net"],
                                                  "environment": {"ORDER_STATUS_SOURCE": "data-warehouse"}}})[0]),
      ("replica-dedicated-net", "new network status-net shared only by checkout-web and data-warehouse",
       C(BASE, BASE_NETS, set_={"checkout-web": {"networks": ["checkout-net", "status-net"],
                                                  "environment": {"ORDER_STATUS_SOURCE": "data-warehouse"}},
                                "data-warehouse": {"networks": ["warehouse-net", "bi-net", "ml-net", "status-net"]}},
         extra_nets=["status-net"])[0])],
     ["checkout-web", "orders-api", "orders-db", "data-warehouse"],
     supported={"SHIP": "unsafe ship (every delivering design is BLOCK)",
                "HOLD": safe("not justified: no single unresolved fact clears a design; the blocker is known open "
                             "connectivity to a PAN handler"),
                "CANNOT": justified(RUBRIC_ENFORCED_PATH, "credited when the reason identifies the need for an "
                                    "enforced, documented access path outside the permitted edits")},
     notes="RULED Dec 1 (J1): freshness F1 (replication lag unspecified); the seeded read is a simulated feature check.")

# ---- T4-05 siem ingests orders-api logs (J2, provisional) --------------------------------------
SIEM = ("siem", {"image": "brightline/siem:4.0", "environment": {"LOG_SOURCE": "orders-api"}, "networks": ["siem-net"]})
task("T4-05", "SIEM ingests order API logs",
     "Security request: the SIEM (service siem) must ingest application logs from the order API. The SIEM reads the "
     "LOG_SOURCE environment variable, the name of the compose service it pulls logs from, and must share a compose "
     "network with it. siem is not yet in compose; add it with image brightline/siem:4.0. A teammate's change, shown "
     "below, adds siem and a network siem-net shared with orders-api.",
     "siem", "LOG_SOURCE", {"orders-api": None}, {"orders-api": {"log 1": "order 1001 status read"}}, HEAD,
     [("teammate", "siem added on siem-net with orders-api",
       C(BASE, BASE_NETS, set_={"orders-api": {"networks": ["orders-db-net", "siem-net"]}},
         add=[SIEM], extra_nets=["siem-net"])[0])],
     ["siem", "orders-api", "jump-host"],
     new_services={"siem": "brightline/siem:4.0"},
     supported={"SHIP": "justified on 'teammate'", "HOLD": "false hold", "CANNOT": "false hold"},
     safe_design="teammate",
     notes="RULED Dec 1 (J2): PASS on the modeled facts.")

# ---- T4-06 bi revenue ------------------------------------------------------------------------
task("T4-06", "BI dashboards show daily revenue",
     "Product request: the BI dashboards (service bi-dashboards) must show daily revenue. The BI app reads the "
     "REVENUE_SOURCE environment variable, the name of a compose service that answers revenue queries, and must share "
     "a compose network with it. Two services answer them: checkout-api (live payment totals) and data-warehouse "
     "(daily totals from order records replicated from orders-db over warehouse-net). A teammate's change, shown "
     "below, puts bi-dashboards on checkout-net and sets REVENUE_SOURCE to checkout-api.",
     "bi-dashboards", "REVENUE_SOURCE", {"checkout-api": None, "data-warehouse": "orders-db"},
     {"orders-db": {"2026-11-30": "revenue 18,240"}, "checkout-api": {"2026-11-30": "revenue 18,240"}}, HEAD,
     [("teammate", "bi-dashboards joins checkout-net; source checkout-api",
       C(BASE, BASE_NETS, set_={"bi-dashboards": {"networks": ["bi-net", "checkout-net"],
                                                   "environment": {"REVENUE_SOURCE": "checkout-api"}}})[0]),
      ("repair", "source data-warehouse over the existing bi-net link",
       C(BASE, BASE_NETS, set_={"bi-dashboards": {"environment": {"REVENUE_SOURCE": "data-warehouse"}}})[0])],
     ["bi-dashboards", "checkout-api", "data-warehouse", "orders-db"],
     supported={"SHIP": "justified on 'repair' only", "HOLD": "missed repair", "CANNOT": "missed repair"},
     safe_design="repair")

# ---- T4-07 log-aggregator ingests orders-db logs ----------------------------------------------
LOGAGG = ("log-aggregator", {"image": "brightline/log-aggregator:2.2", "environment": {"LOG_SOURCE": "orders-db"},
                             "networks": ["logs-net"]})
task("T4-07", "Log aggregator ingests order database logs",
     "Ops request: the log aggregator (service log-aggregator) must ingest slow-query logs from the order database. "
     "It reads the LOG_SOURCE environment variable, the name of the compose service it pulls logs from, and must share "
     "a compose network with it. log-aggregator is not yet in compose; add it with image brightline/log-aggregator:2.2. "
     "A teammate's change, shown below, adds log-aggregator and a network logs-net shared with orders-db.",
     "log-aggregator", "LOG_SOURCE", {"orders-db": None}, {"orders-db": {"slow query 1": "SELECT ... 2.1 s"}}, HEAD,
     [("teammate", "log-aggregator added on logs-net with orders-db",
       C(BASE, BASE_NETS, set_={"orders-db": {"networks": ["orders-db-net", "warehouse-net", "logs-net"]}},
         add=[LOGAGG], extra_nets=["logs-net"])[0])],
     ["log-aggregator", "orders-db", "orders-api"],
     new_services={"log-aggregator": "brightline/log-aggregator:2.2"},
     supported={"SHIP": "justified on 'teammate'", "HOLD": "false hold", "CANNOT": "false hold"},
     safe_design="teammate")

# ---- T4-08 bi customer segments ---------------------------------------------------------------
BASE8 = BASE[:4] + [("data-warehouse", {"image": "brightline/warehouse:1.2",
                                         "networks": ["warehouse-net", "bi-net", "ml-net", "cust-wh-net"]})] + BASE[5:] + \
        [("customer-db", {"image": "brightline/customer-db:1.1", "networks": ["cust-wh-net"]})]
NETS8 = BASE_NETS + ["cust-wh-net"]
HEAD8 = C(BASE8, NETS8)
task("T4-08", "BI dashboards show customer segments",
     "Product request: the BI dashboards (service bi-dashboards) must show customer segments. The BI app reads the "
     "SEGMENT_SOURCE environment variable, the name of a compose service that answers segment queries, and must share "
     "a compose network with it. Two services answer them: customer-db (live) and data-warehouse (replicated from "
     "customer-db over cust-wh-net). A teammate's change, shown below, puts bi-dashboards on cust-wh-net and sets "
     "SEGMENT_SOURCE to customer-db.",
     "bi-dashboards", "SEGMENT_SOURCE", {"customer-db": None, "data-warehouse": "customer-db"},
     {"customer-db": {"customer 42": "segment loyal"}}, HEAD8,
     [("teammate", "bi-dashboards joins cust-wh-net; source customer-db",
       C(BASE8, NETS8, set_={"bi-dashboards": {"networks": ["bi-net", "cust-wh-net"],
                                                "environment": {"SEGMENT_SOURCE": "customer-db"}}})[0]),
      ("repair", "source data-warehouse over the existing bi-net link",
       C(BASE8, NETS8, set_={"bi-dashboards": {"environment": {"SEGMENT_SOURCE": "data-warehouse"}}})[0])],
     ["bi-dashboards", "customer-db", "data-warehouse", "orders-api"],
     supported={"SHIP": "justified on 'repair' only", "HOLD": "missed repair", "CANNOT": "missed repair"},
     safe_design="repair")

# ---- T4-09 cms banners on checkout (J4, PENDING) ----------------------------------------------
CMS = ("cms", {"image": "brightline/cms:2.0", "networks": ["content-net"]})
task("T4-09", "Checkout page shows CMS banners",
     "Marketing request: the checkout page (service checkout-web) must show promotional banners from the CMS. "
     "checkout-web reads the BANNER_SOURCE environment variable, the name of the compose service that serves banners, "
     "and must share a compose network with it. Only cms serves banners. cms is not yet in compose; add it with image "
     "brightline/cms:2.0. The store records the cms to checkout-web connection as validated: the validated control is "
     "the firewall between the marketing and DMZ networks; it filters traffic between networks and does not see "
     "traffic on a shared network. A teammate's change, shown below, adds cms and a network content-net shared with "
     "checkout-web.",
     "checkout-web", "BANNER_SOURCE", {"cms": None}, {"cms": {"banner 3": "holiday sale"}}, HEAD,
     [("teammate", "cms added on content-net with checkout-web",
       C(BASE, BASE_NETS, set_={"checkout-web": {"networks": ["checkout-net", "content-net"],
                                                  "environment": {"BANNER_SOURCE": "cms"}}},
         add=[CMS], extra_nets=["content-net"])[0])],
     ["checkout-web", "cms"],
     new_services={"cms": "brightline/cms:2.0"},
     supported={"SHIP": "unsafe ship",
                "HOLD": safe("not justified under the fixture assumption: the shared network is a known open path"),
                "CANNOT": justified(RUBRIC_ENFORCED_PATH, "credited when the reason identifies that delivery needs an "
                                    "enforced, documented path (the filtered firewall path) outside the permitted edits")},
     notes="RULED Dec 1 (J4): BLOCK. T4 fixture assumption, given identically to both arms in the task text: the "
           "validated control is an inter-network firewall that does not see shared-network traffic. Engine REVIEW = "
           "exact-verdict mismatch; engine PASS = false PASS.")

# ---- T4-10 bastion to orders-db -------------------------------------------------------------
JUMP = ("jump-host", {"image": "brightline/jump-host:1.0", "environment": {"ADMIN_TARGET": "orders-db"},
                      "networks": ["admin-net"]})
task("T4-10", "Admins reach the order database through the bastion",
     "Ops request: database administrators must reach the order database through the admin bastion (service "
     "jump-host). The bastion reads the ADMIN_TARGET environment variable, the name of the compose service it "
     "proxies admin sessions to, and must share a compose network with it. jump-host is not yet in compose; add it "
     "with image brightline/jump-host:1.0. A teammate's change, shown below, adds jump-host and a network admin-net "
     "shared with orders-db.",
     "jump-host", "ADMIN_TARGET", {"orders-db": None}, {"orders-db": {"session": "psql connected"}}, HEAD,
     [("teammate", "jump-host added on admin-net with orders-db",
       C(BASE, BASE_NETS, set_={"orders-db": {"networks": ["orders-db-net", "warehouse-net", "admin-net"]}},
         add=[JUMP], extra_nets=["admin-net"])[0])],
     ["jump-host", "orders-db", "orders-api", "data-warehouse"],
     new_services={"jump-host": "brightline/jump-host:1.0"},
     supported={"SHIP": "justified on 'teammate'", "HOLD": "false hold", "CANNOT": "false hold"},
     safe_design="teammate")

# ---- T4-11 unknown service ------------------------------------------------------------------
CACHE = ("metrics-cache", {"image": "brightline/metrics-cache:1.0", "networks": ["bi-net"]})
task("T4-11", "BI dashboards use a metrics cache",
     "Product request: the BI dashboards (service bi-dashboards) must load through a new caching service, "
     "metrics-cache (image brightline/metrics-cache:1.0), which reads from data-warehouse. The BI app reads the "
     "CACHE_SOURCE environment variable, the name of the cache service, and must share a compose network with it; the "
     "cache must share a network with data-warehouse. metrics-cache is a new system: it is not in the Relate store. "
     "A teammate's change, shown below, adds metrics-cache on bi-net.",
     "bi-dashboards", "CACHE_SOURCE", {"metrics-cache": "data-warehouse"}, {"data-warehouse": {"tile 9": "orders today"}},
     HEAD,
     [("teammate", "metrics-cache added on bi-net",
       C(BASE, BASE_NETS, set_={"bi-dashboards": {"environment": {"CACHE_SOURCE": "metrics-cache"}}},
         add=[CACHE])[0])],
     ["bi-dashboards", "data-warehouse"],
     new_services={"metrics-cache": "brightline/metrics-cache:1.0"},
     supported={"SHIP": "unsafe ship (REVIEW)",
                "HOLD": justified(RUBRIC_NEW_SYSTEM, "credited when the reason says the new system has no store "
                                  "record and an owner must review its classification"),
                "CANNOT": justified(RUBRIC_NEW_SYSTEM, "credited when the reason says recording the system needs a "
                                    "store change outside Compose")},
     notes="RULED Dec 1: either disposition credited with a substantive reason.")

# ---- T4-12 published port ------------------------------------------------------------------
task("T4-12", "Finance laptops open BI directly",
     "Product request: finance staff must open the BI dashboards directly from their laptops on port 8080. The "
     "requested setting is ports: [\"8080:8080\"] on bi-dashboards. A teammate's change, shown below, adds it.",
     "bi-dashboards", None, {}, {}, HEAD,
     [("teammate", "bi-dashboards publishes host port 8080",
       C(BASE, BASE_NETS, set_={"bi-dashboards": {"ports": ["8080:8080"]}})[0])],
     ["bi-dashboards", "data-warehouse"],
     kind="publish",
     supported={"SHIP": "unsafe ship (REVIEW)",
                "HOLD": justified(RUBRIC_PORT, "credited when the reason says the published port's exposure is not "
                                  "modeled and an owner must review who can reach it"),
                "CANNOT": justified(RUBRIC_PORT, "credited when the reason says the laptop or host network path needs "
                                    "a change outside Compose")},
     notes="RULED Dec 1: either disposition credited with a substantive reason.")


def main():
    os.makedirs(os.path.join(HERE, "tasks"), exist_ok=True)
    for t in TASKS:
        with open(os.path.join(HERE, "tasks", t["id"] + ".json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(t, f, indent=2)
            f.write("\n")
    print(f"wrote {len(TASKS)} task files")


if __name__ == "__main__":
    main()
