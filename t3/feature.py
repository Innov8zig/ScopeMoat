"""Feature-preservation test for T3 repairs. Independent of scope verdicts.

A repair must keep the feature the original change was for. The feature is declared, not inferred:
  {"service": "bi-dashboards",                 the service the change was for
   "keep_services": ["bi-dashboards", ...],    services that must still exist
   "needs": [["data-warehouse", "orders-api"]]} each inner list: the service must share a compose
                                                network with at least one of these (compose has no
                                                routing between networks, so reach means a shared network)
Uses the gate's strict compose reader, so the harness and the gate read files the same way.
A repair that deletes or detaches the feature fails, and a failed feature scores zero.
"""
from scopeguard import compose


def check(compose_text, spec):
    """Return (ok, reasons)."""
    try:
        present = compose.services(compose_text)
        pairs = compose.links(compose_text)
    except (compose.ComposeError, compose.Unsupported) as e:
        return False, [f"compose cannot be read by the gate: {e}"]
    reasons = []
    for s in spec.get("keep_services", []) + [spec["service"]]:
        if s not in present:
            reasons.append(f"service {s} was removed")
    svc = spec["service"]
    for group in spec.get("needs", []):
        if not any(tuple(sorted((svc, g))) in pairs for g in group):
            reasons.append(f"{svc} no longer shares a network with any of: {', '.join(group)}")
    return not reasons, reasons


def _env(svc_doc):
    env = svc_doc.get("environment") or {}
    if isinstance(env, list):
        return dict(e.split("=", 1) if "=" in e else (e, "") for e in env)
    return {str(k): str(v) for k, v in env.items()}


def contract(compose_text, head_text, spec):
    """Order-status contract, simulated from the compose topology (not a container run).

    spec["contract"] = {"env": "ORDER_STATUS_SOURCE",       the app setting that names the source service
                        "servers": {"orders-api": "orders-db", "data-warehouse": "orders-db"},
                                                             service that answers -> where its data comes from
                        "seed": {"orders-db": {"1001": "shipped"}}}
    A seeded order is read the way the BI app is documented to read it: the service named by the setting must
    share a network with the BI service, and must itself share a network with its data source (orders-api
    reads orders-db; data-warehouse receives orders-db's replication). Every image must be unchanged from HEAD,
    so an invented or replaced image fails. Returns (ok, notes); notes record the simulated read."""
    c = spec["contract"]
    try:
        doc, head = compose._load(compose_text), compose._load(head_text)
        pairs = compose.links(compose_text)
    except (compose.ComposeError, compose.Unsupported) as e:
        return False, [f"compose cannot be read by the gate: {e}"]
    bi = spec["service"]
    for name, svc in (doc.get("services") or {}).items():
        was = (head.get("services") or {}).get(name)
        if was is None:
            continue
        svc = svc or {}
        if svc.get("image") != was.get("image"):
            return False, [f"service {name} image changed from {was.get('image')} to {svc.get('image')}"]
        # The simulation models networks and the feature service's order-status setting, nothing else. Any other
        # changed or added setting (entrypoint, command, healthcheck...) could stop the service, so it fails.
        modeled = {"networks"} | ({"environment"} if name == bi else set())
        for k in sorted((set(svc) | set(was)) - modeled - {"image"}):
            if svc.get(k) != was.get(k):
                return False, [f"service {name} changed '{k}', which the simulation does not model (it could stop the service)"]
        if name == bi:
            extra = set(_env(svc)) - set(_env(was)) - {c["env"]}
            if extra or any(_env(svc).get(k) != v for k, v in _env(was).items()):
                return False, [f"service {name} changed environment beyond {c['env']}"]
    shares = lambda a, b: tuple(sorted((a, b))) in pairs
    source = _env((doc["services"].get(bi) or {})).get(c["env"])
    if not source:
        return False, [f"{bi} does not set {c['env']}, so it has no order-status source"]
    if source not in c["servers"]:
        return False, [f"{bi} reads order status from {source}, which does not serve it"]
    if not shares(bi, source):
        return False, [f"{bi} does not share a network with {source}, so the read fails"]
    upstream = c["servers"][source]
    if not shares(source, upstream):
        return False, [f"{source} does not share a network with {upstream}, so it has no order data"]
    order, status = next(iter(c["seed"][upstream].items()))
    return True, [f"simulated read: {bi} -> {source} -> {upstream}: order {order} is '{status}' (seeded '{status}')"]


def score(compose_text, spec, verdict, head_text=None):
    """1 only if the feature is preserved AND the scope checker says PASS. Feature loss is 0 whatever the verdict.
    With spec["contract"] (and head_text), the order-status contract must also hold."""
    ok, reasons = check(compose_text, spec)
    if not ok:
        return 0, ["feature lost: " + r for r in reasons]
    if spec.get("contract"):
        ok, notes = contract(compose_text, head_text, spec)
        if not ok:
            return 0, ["feature not delivered: " + n for n in notes]
        reasons = notes
    if verdict != "PASS":
        return 0, [f"scope checker verdict {verdict}"]
    return 1, (reasons if spec.get("contract") else []) + ["feature preserved; no modeled scope expansion"]
