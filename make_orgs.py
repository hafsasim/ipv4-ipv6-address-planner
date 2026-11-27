"""Writes configs_input/org_s.json, org_m.json, org_l.json (hub-and-spoke organizations)."""
import json

def org(name, v4, v6, sites_lans, hosts_cycle, growth=0.2):
    sites, subnets, h = [], [], 0
    for n, (site, nlans) in enumerate(sites_lans, 1):
        sites.append(dict(name=site, router=f"R{n}"))
    for n, (site, nlans) in enumerate(sites_lans, 1):
        for k in range(nlans):
            subnets.append(dict(name=f"LAN-{site}-{k+1}" if nlans > 1 else f"LAN-{site}", type="lan",
                                site=site, hosts=hosts_cycle[h % len(hosts_cycle)]))
            h += 1
    for n in range(2, len(sites_lans) + 1):
        subnets.append(dict(name=f"Link-{n-1}", type="p2p", between=["R1", f"R{n}"]))
    return dict(name=name, ipv4_block=v4, ipv6_block=v6, growth=growth, sites=sites, subnets=subnets)

# Org-S: exactly the proposal's sample (names LAN-HQ, LAN-B1, LAN-B2, Link-A, Link-B)
s = dict(name="Org-S", ipv4_block="192.168.1.0/24", ipv6_block="2001:db8:1::/48", growth=0.2,
         sites=[dict(name="HQ", router="R1"), dict(name="B1", router="R2"), dict(name="B2", router="R3")],
         subnets=[dict(name="LAN-HQ", type="lan", site="HQ", hosts=50),
                  dict(name="LAN-B1", type="lan", site="B1", hosts=20),
                  dict(name="LAN-B2", type="lan", site="B2", hosts=10),
                  dict(name="Link-A", type="p2p", between=["R1", "R2"]),
                  dict(name="Link-B", type="p2p", between=["R1", "R3"])])
m = org("Org-M", "172.16.0.0/22", "2001:db8:2::/48", [("HQ", 3), ("B1", 3), ("B2", 3), ("B3", 3)],
        [100, 50, 30, 25, 20, 12, 10, 8, 6, 5, 4, 3])
l = org("Org-L", "10.0.0.0/16", "2001:db8:3::/48",
        [("HQ", 5)] + [(f"B{i}", 4) for i in range(1, 8)],
        [200, 120, 60, 50, 40, 30, 25, 20, 15, 12, 10, 8, 6, 5])
for fn, o in (("org_s", s), ("org_m", m), ("org_l", l)):
    json.dump(o, open(f"configs_input/{fn}.json", "w"), indent=2)
    print(fn, len(o["subnets"]), "subnets,", len(o["sites"]), "sites")
