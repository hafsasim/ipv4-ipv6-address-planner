"""Derives routers, interfaces, hosts and next hops from an allocation (hub-and-spoke or any tree)."""
from collections import deque


def build_topology(org, subnets):
    routers = [s["router"] for s in org["sites"]]
    ifaces = {r: [] for r in routers}      # router -> list of interface dicts
    adj = {r: {} for r in routers}         # router -> {neighbour: (link subnet, my ip4, my ip6, peer ip4, peer ip6)}
    hosts = []
    for s in subnets:
        hosts4, hosts6 = list(s.v4.hosts()), [s.v6.network_address + i for i in (1, 2)]
        if s.kind == "lan":
            ifaces[s.router].append(dict(subnet=s, ip4=hosts4[0], ip6=hosts6[0], peer=None))
            hosts.append(dict(name=f"PC{len(hosts)+1}", lan=s, router=s.router,
                              ip4=hosts4[1], ip6=hosts6[1], gw4=hosts4[0], gw6=hosts6[0]))
        else:
            a, b = s.between
            ia = dict(subnet=s, ip4=hosts4[0], ip6=hosts6[0], peer=b)
            ib = dict(subnet=s, ip4=hosts4[1], ip6=hosts6[1], peer=a)
            ifaces[a].append(ia); ifaces[b].append(ib)
            adj[a][b] = (ia, ib); adj[b][a] = (ib, ia)
    for r in routers:                      # interface names follow Mininet style: R1-eth0 ...
        for n, i in enumerate(ifaces[r]):
            i["name"] = f"{r}-eth{n}"
    return routers, ifaces, adj, hosts


def next_hops(routers, adj):
    """first_hop[src][dst] = neighbour router to use on the shortest path (BFS)."""
    first = {}
    for src in routers:
        first[src] = {}
        q = deque([(src, None)])
        seen = {src}
        while q:
            node, via = q.popleft()
            for nb in adj[node]:
                if nb not in seen:
                    seen.add(nb)
                    first[src][nb] = via or nb
                    q.append((nb, via or nb))
    return first


def remote_routes(org, subnets, routers, adj):
    """For every router, list of (subnet, neighbour router, next-hop ip4, next-hop ip6)
    for all subnets that are not directly connected."""
    first = next_hops(routers, adj)
    dist = {}
    for src in routers:                    # hop counts via BFS
        d = {src: 0}; q = deque([src])
        while q:
            n = q.popleft()
            for nb in adj[n]:
                if nb not in d:
                    d[nb] = d[n] + 1; q.append(nb)
        dist[src] = d
    routes = {r: [] for r in routers}
    for r in routers:
        for s in subnets:
            owners = [s.router] if s.kind == "lan" else list(s.between)
            if r in owners:
                continue
            target = min(owners, key=lambda o: dist[r][o])
            nh = first[r][target]
            mine, peer = adj[r][nh]
            routes[r].append(dict(subnet=s, via=nh, nh4=peer["ip4"], nh6=peer["ip6"]))
    return routes
