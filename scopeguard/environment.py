"""Synthetic payment environment for ScopeGuard demos and benchmarks.

Fictional merchant: Brightline Outfitters, an online and in-store retailer.
Every name here is invented. No real company, network, or data.

Node: System
  name, zone, role
  stores_pan / processes_pan  -> handles full card numbers (PAN)
  is_tokenizer                -> swaps PAN for tokens (token service / vault)

Relationships:
  CONNECTS_TO {segmentation}  -> network path. segmentation is 'validated' (a
                                 tested control blocks access to the CDE),
                                 'restricted' (a tested control limits access),
                                 'none' (open path), or 'missing' (no evidence)
  SENDS {data}                -> data flow; data is 'PAN', 'TOKEN' or 'OTHER'
  SECURES                     -> provides a security service (identity, logging,
                                 patching, monitoring) to the target
"""

SYSTEMS = [
    # --- Cardholder data environment candidates ---
    ("checkout-web", "dmz", "storefront checkout page", False, True, False),
    ("checkout-api", "cde", "payment API", False, True, False),
    ("token-vault", "cde", "tokenization service and PAN vault", True, True, True),
    ("payment-gateway-link", "cde", "outbound link to acquirer", False, True, False),
    ("pos-terminals", "store", "in-store card terminals", False, True, False),
    ("pos-controller", "store", "store payment controller", False, True, False),
    ("chargeback-tool", "cde", "dispute handling, reads PAN", True, False, False),
    # --- Corporate / shared services ---
    ("active-directory", "corp", "identity and access", False, False, False),
    ("siem", "corp", "security log monitoring", False, False, False),
    ("patch-server", "corp", "OS and app patching", False, False, False),
    ("log-aggregator", "corp", "central application logs", False, False, False),
    ("jump-host", "corp", "admin bastion", False, False, False),
    ("backup-server", "corp", "nightly backups", False, False, False),
    # --- Business systems ---
    ("orders-db", "app", "order records (tokens only)", False, False, False),
    ("orders-api", "app", "order management", False, False, False),
    ("customer-db", "app", "customer profiles", False, False, False),
    ("crm", "app", "customer service CRM", False, False, False),
    ("fulfillment", "app", "warehouse and shipping", False, False, False),
    ("erp", "app", "finance and accounting", False, False, False),
    ("refund-service", "app", "issues refunds by token", False, False, False),
    ("fraud-scoring", "app", "fraud model, uses tokens", False, False, False),
    # --- Analytics and marketing ---
    ("data-warehouse", "analytics", "analytics warehouse", False, False, False),
    ("bi-dashboards", "analytics", "executive dashboards", False, False, False),
    ("ml-notebooks", "analytics", "data science notebooks", False, False, False),
    ("marketing-email", "marketing", "email campaigns", False, False, False),
    ("ad-pixel-service", "marketing", "ad attribution", False, False, False),
    ("cms", "marketing", "website content", False, False, False),
    # --- Office ---
    ("hr-system", "office", "HR and payroll", False, False, False),
    ("wiki", "office", "internal wiki", False, False, False),
    ("dev-laptops", "office", "engineer workstations", False, False, False),
]

# (source, target, segmented): True = validated, False = none, or a string
CONNECTIONS = [
    ("checkout-web", "checkout-api", False),
    ("checkout-api", "token-vault", False),
    ("checkout-api", "payment-gateway-link", False),
    ("pos-terminals", "pos-controller", False),
    ("pos-controller", "token-vault", False),
    ("chargeback-tool", "token-vault", False),
    ("jump-host", "checkout-api", False),
    ("jump-host", "token-vault", False),
    ("dev-laptops", "jump-host", True),          # MFA + firewall, segmented
    ("checkout-api", "orders-api", "restricted"),  # firewall allows tokens only
    ("orders-api", "orders-db", False),
    ("orders-api", "fulfillment", False),
    ("orders-api", "refund-service", False),
    ("refund-service", "token-vault", True),     # detokenize blocked
    ("orders-api", "fraud-scoring", False),
    ("orders-db", "data-warehouse", False),
    ("customer-db", "crm", False),
    ("customer-db", "data-warehouse", False),
    ("data-warehouse", "bi-dashboards", False),
    ("data-warehouse", "ml-notebooks", False),
    ("data-warehouse", "marketing-email", False),
    ("marketing-email", "ad-pixel-service", False),
    ("cms", "checkout-web", True),
    ("erp", "orders-api", False),
    ("hr-system", "active-directory", True),
    ("wiki", "dev-laptops", False),
    ("backup-server", "orders-db", False),
    ("backup-server", "token-vault", True),      # vault backed up via its own tool
    ("log-aggregator", "siem", False),
    ("dev-laptops", "log-aggregator", False),    # engineers read app logs
    ("orders-api", "log-aggregator", False),
]

# (source, target, data)
FLOWS = [
    ("checkout-web", "checkout-api", "PAN"),
    ("checkout-api", "token-vault", "PAN"),
    ("checkout-api", "payment-gateway-link", "PAN"),
    ("pos-terminals", "pos-controller", "PAN"),
    ("pos-controller", "token-vault", "PAN"),
    ("token-vault", "chargeback-tool", "PAN"),
    ("token-vault", "checkout-api", "TOKEN"),
    ("checkout-api", "orders-api", "TOKEN"),
    ("orders-api", "orders-db", "TOKEN"),
    ("orders-api", "refund-service", "TOKEN"),
    ("orders-api", "fraud-scoring", "TOKEN"),
    ("orders-db", "data-warehouse", "TOKEN"),
    ("orders-api", "fulfillment", "OTHER"),
    ("customer-db", "crm", "OTHER"),
    ("data-warehouse", "marketing-email", "OTHER"),
]

# (provider, protected system)
SECURES = [
    ("active-directory", "checkout-api"),
    ("active-directory", "token-vault"),
    ("active-directory", "pos-controller"),
    ("siem", "checkout-api"),
    ("siem", "token-vault"),
    ("patch-server", "checkout-api"),
    ("patch-server", "token-vault"),
    ("patch-server", "pos-controller"),
    ("active-directory", "orders-api"),
    ("patch-server", "orders-api"),
]


def seg_value(s):
    """Normalize a segmentation value to 'validated', 'restricted', 'none' or 'missing'."""
    if s is True:
        return "validated"
    if s is False:
        return "none"
    if s in ("validated", "restricted", "none", "missing"):
        return s
    raise ValueError(f"invalid segmentation value: {s!r}")


def load(conn, overrides=None):
    """Load the environment into an open Relate connection.

    overrides: {(source, target): segmentation} replaces the segmentation of
    existing connections, matched in either direction. Unknown pairs raise.
    """
    overrides = dict(overrides or {})
    for name, zone, role, stores, processes, tokenizer in SYSTEMS:
        conn.execute(
            "CREATE (:System {name:$n, zone:$z, role:$r, stores_pan:$s, "
            "processes_pan:$p, is_tokenizer:$t})",
            {"n": name, "z": zone, "r": role, "s": stores, "p": processes, "t": tokenizer},
        )
    for a, b, seg in CONNECTIONS:
        for key in ((a, b), (b, a)):
            if key in overrides:
                seg = overrides.pop(key)
        conn.execute(
            "MATCH (a:System {name:$a}), (b:System {name:$b}) "
            "CREATE (a)-[:CONNECTS_TO {segmentation:$seg}]->(b)",
            {"a": a, "b": b, "seg": seg_value(seg)},
        )
    if overrides:
        raise ValueError(f"override for a connection that does not exist: {sorted(overrides)}")
    for a, b, data in FLOWS:
        conn.execute(
            "MATCH (a:System {name:$a}), (b:System {name:$b}) "
            "CREATE (a)-[:SENDS {data:$d}]->(b)",
            {"a": a, "b": b, "d": data},
        )
    for a, b in SECURES:
        conn.execute(
            "MATCH (a:System {name:$a}), (b:System {name:$b}) CREATE (a)-[:SECURES]->(b)",
            {"a": a, "b": b},
        )
