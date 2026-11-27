"""F4: Jinja2 generation of FRR configs, topology_plan.json and the ping-matrix script."""
import json
import os

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from . import summarizer, topology

TEMPLATES = os.path.join(os.path.dirname(__file__), "templates")
env = Environment(loader=FileSystemLoader(TEMPLATES), undefined=StrictUndefined,
                  trim_blocks=False, keep_trailing_newline=True)


def _route_lists(router_routes, variant):
    """Return (routes4, routes6) as lists of dict(prefix, nh) for one router."""
    nh = {r["via"]: (r["nh4"], r["nh6"]) for r in router_routes}
    if variant == "specific":
        r4 = [dict(prefix=str(r["subnet"].v4), nh=r["nh4"]) for r in router_routes]
        r6 = [dict(prefix=str(r["subnet"].v6), nh=r["nh6"]) for r in router_routes]
        return r4, r6
    summ = summarizer.summarize_router(router_routes)
    r4 = [dict(prefix=str(n), nh=nh[v][0]) for v, ns in summ["ipv4"]["routes"].items() for n in ns]
    r6 = [dict(prefix=str(n), nh=nh[v][1]) for v, ns in summ["ipv6"]["routes"].items() for n in ns]
    return r4, r6


def generate(org, subnets, outdir):
    os.makedirs(outdir, exist_ok=True)
    routers, ifaces, adj, hosts = topology.build_topology(org, subnets)
    routes = topology.remote_routes(org, subnets, routers, adj)
    tpl = env.get_template("frr.conf.j2")
    files = []
    for variant, suffix in (("specific", ""), ("summarized", "_summary")):
        for r in routers:
            r4, r6 = _route_lists(routes[r], variant)
            text = tpl.render(router=r, org=org["name"], variant=variant, routes4=r4, routes6=r6,
                              interfaces=[dict(name=i["name"], subnet=i["subnet"].name, peer=i["peer"],
                                               ip4=i["ip4"], plen4=i["subnet"].v4.prefixlen, ip6=i["ip6"])
                                          for i in ifaces[r]])
            path = os.path.join(outdir, f"{r}{suffix}.conf")
            open(path, "w").write(text)
            files.append(path)

    plan = dict(
        organization=org["name"],
        routers={r: [dict(interface=i["name"], subnet=i["subnet"].name, peer=i["peer"],
                          ipv4=f'{i["ip4"]}/{i["subnet"].v4.prefixlen}', ipv6=f'{i["ip6"]}/64')
                     for i in ifaces[r]] for r in routers},
        hosts=[dict(name=h["name"], lan=h["lan"].name, router=h["router"],
                    ipv4=f'{h["ip4"]}/{h["lan"].v4.prefixlen}', ipv6=f'{h["ip6"]}/64',
                    gateway4=str(h["gw4"]), gateway6=str(h["gw6"])) for h in hosts],
        links=[dict(name=s.name, routers=list(s.between), ipv4=str(s.v4), ipv6=str(s.v6))
               for s in subnets if s.kind == "p2p"])
    json.dump(plan, open(os.path.join(outdir, "topology_plan.json"), "w"), indent=2)

    # Ping matrix in Mininet CLI syntax:  mininet> source ping_matrix.sh
    lines = ["# Ping matrix (Mininet CLI). Usage: mininet> source ping_matrix.sh",
             "# Host-to-host and host-to-router-interface, IPv4 then IPv6, 20 echo requests each."]
    router_ips4 = [(r, i["ip4"], i["ip6"]) for r in routers for i in ifaces[r]]
    for h in hosts:
        for g in hosts:
            if g is not h:
                lines.append(f"{h['name']} ping -c 20 -q {g['ip4']}")
                lines.append(f"{h['name']} ping6 -c 20 -q {g['ip6']}")
        for r, a4, a6 in router_ips4:
            lines.append(f"{h['name']} ping -c 20 -q {a4}")
            lines.append(f"{h['name']} ping6 -c 20 -q {a6}")
    open(os.path.join(outdir, "ping_matrix.sh"), "w").write("\n".join(lines) + "\n")
    return files, plan
