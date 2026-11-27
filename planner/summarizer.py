"""F5: route summarization analysis.

For each router, remote prefixes that share a next hop are replaced by the smallest covering
supernet, provided no prefix reached through a DIFFERENT next hop lies inside it (longest-prefix
match keeps directly connected and more specific routes working)."""
import ipaddress


def covering_supernet(nets):
    nets = list(nets)
    if len(nets) == 1:
        return nets[0]
    lo = min(int(n.network_address) for n in nets)
    hi = max(int(n.broadcast_address) for n in nets)
    cls = type(nets[0])
    bits = nets[0].max_prefixlen
    plen = bits
    while plen > 0:
        cand = cls((lo, plen), strict=False)
        if int(cand.broadcast_address) >= hi:
            return cand
        plen -= 1
    return cls((0, 0))


def summarize_group(groups, family):
    """groups: {via: [networks]} -> {via: [summary networks]}"""
    out = {}
    for via, nets in groups.items():
        collapsed = list(ipaddress.collapse_addresses(nets))
        cand = covering_supernet(collapsed)
        others = [n for v, ns in groups.items() if v != via for n in ns]
        if len(collapsed) > 1 and not any(o.subnet_of(cand) for o in others):
            out[via] = [cand]
        else:
            out[via] = collapsed
    return out


def summarize_router(routes):
    """routes: list of dict(subnet, via, ...). Returns summary dict per family."""
    res = {}
    for fam, attr in (("ipv4", "v4"), ("ipv6", "v6")):
        groups = {}
        for r in routes:
            groups.setdefault(r["via"], []).append(getattr(r["subnet"], attr))
        summ = summarize_group(groups, fam)
        res[fam] = dict(before=sum(len(v) for v in groups.values()),
                        after=sum(len(v) for v in summ.values()), routes=summ)
    return res


def upstream_summary(subnets):
    """Routes an outside router would need to reach the whole organization."""
    out = {}
    for fam, attr in (("ipv4", "v4"), ("ipv6", "v6")):
        nets = [getattr(s, attr) for s in subnets]
        out[fam] = dict(before=len(nets), after=1, summary=str(covering_supernet(nets)))
    return out
