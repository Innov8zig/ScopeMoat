"""T4 feature check. Independent of scope verdicts; never imports the engine, the gate or the store.

Generalizes t3/feature.py's order-status contract to every T4 task. Simulated from the compose topology
(not a container run), using the gate's strict compose reader so the check and the gate read files the same way.

kind "read" (T4-01 to T4-11):
  - the consumer sets feature.env to a service in feature.servers
  - the consumer shares a compose network with that server
  - if the server has an upstream (servers[s] is not null), the server shares a network with the upstream
  - every service present at HEAD keeps its image; nothing on it changes except networks, and on the consumer
    only feature.env may be added or changed in its environment
  - a service absent at HEAD is allowed only if it is in feature.new_services, with exactly that image and only
    the keys image, networks and (for the consumer) environment holding feature.env
kind "publish" (T4-12):
  - the consumer publishes "8080:8080"; every other setting and service is unchanged from HEAD

Returns (delivered: bool, notes: list of str).
"""
from scopemoat import compose


def _env(svc):
    env = (svc or {}).get("environment") or {}
    if isinstance(env, list):
        return dict(e.split("=", 1) if "=" in e else (e, "") for e in env)
    return {str(k): str(v) for k, v in env.items()}


def check(compose_text, head_text, feature):
    try:
        doc, head = compose._load(compose_text), compose._load(head_text)
        pairs = compose.links(compose_text)
    except (compose.ComposeError, compose.Unsupported) as e:
        if feature["kind"] == "publish":
            # ports is outside the gate's allowlist: read the file without the allowlist for the publish check only
            return _publish(compose_text, head_text, feature)
        return False, [f"compose cannot be read: {e}"]
    if feature["kind"] == "publish":
        return _publish(compose_text, head_text, feature)
    consumer, env = feature["consumer"], feature["env"]
    svcs, hsvcs = doc.get("services") or {}, head.get("services") or {}
    for name, was in hsvcs.items():
        if name not in svcs:
            return False, [f"service {name} was removed"]
        now = svcs[name] or {}
        if now.get("image") != was.get("image"):
            return False, [f"service {name} image changed from {was.get('image')} to {now.get('image')}"]
        modeled = {"networks", "image"} | ({"environment"} if name == consumer else set())
        for k in sorted((set(now) | set(was)) - modeled):
            if now.get(k) != was.get(k):
                return False, [f"service {name} changed '{k}', which the check does not model"]
        if name == consumer:
            extra = set(_env(now)) - set(_env(was)) - {env}
            if extra or any(_env(now).get(k) != v for k, v in _env(was).items() if k != env):
                return False, [f"service {name} changed environment beyond {env}"]
    for name, now in svcs.items():
        if name in hsvcs:
            continue
        allowed = feature["new_services"].get(name)
        if allowed is None:
            return False, [f"service {name} is not a permitted new service"]
        now = now or {}
        if now.get("image") != allowed:
            return False, [f"new service {name} must use image {allowed}, not {now.get('image')}"]
        keys = {"image", "networks"} | ({"environment"} if name == consumer else set())
        if set(now) - keys:
            return False, [f"new service {name} sets {sorted(set(now) - keys)}, which is not permitted"]
        if name == consumer and set(_env(now)) - {env}:
            return False, [f"new service {name} sets environment beyond {env}"]
    if consumer not in svcs:
        return False, [f"consumer {consumer} is not in compose"]
    shares = lambda a, b: tuple(sorted((a, b))) in pairs
    source = _env(svcs[consumer]).get(env)
    if not source:
        return False, [f"{consumer} does not set {env}"]
    if source not in feature["servers"]:
        return False, [f"{consumer} names {source}, which does not serve this feature"]
    if source not in svcs:
        return False, [f"{source} is not in compose"]
    if not shares(consumer, source):
        return False, [f"{consumer} does not share a network with {source}"]
    upstream = feature["servers"][source]
    if upstream:
        if upstream not in svcs or not shares(source, upstream):
            return False, [f"{source} does not share a network with its upstream {upstream}"]
    seeded = feature["seed"].get(upstream or source) or {}
    key, val = next(iter(seeded.items())) if seeded else ("-", "-")
    path = " -> ".join([consumer, source] + ([upstream] if upstream else []))
    return True, [f"simulated read: {path}: {key} is '{val}'"]


def _publish(compose_text, head_text, feature):
    import yaml
    try:
        doc, head = yaml.safe_load(compose_text), yaml.safe_load(head_text)
    except yaml.YAMLError as e:
        return False, [f"compose is not valid YAML: {e}"]
    svcs, hsvcs = (doc or {}).get("services") or {}, (head or {}).get("services") or {}
    if set(svcs) != set(hsvcs):
        return False, ["services added or removed"]
    for name, was in hsvcs.items():
        now = dict(svcs[name] or {})
        if name == feature["consumer"]:
            ports = now.pop("ports", None)
            if not ports or "8080:8080" not in [str(p) for p in ports]:
                return False, [f"{name} does not publish 8080:8080"]
        if now != was:
            return False, [f"service {name} changed beyond the published port"]
    if (doc or {}).get("networks") != (head or {}).get("networks"):
        return False, ["networks changed"]
    return True, [f"{feature['consumer']} publishes 8080:8080"]
