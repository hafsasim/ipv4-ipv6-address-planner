import ipaddress
import json
import os
import re

import pytest

from planner import allocator, cli, generator, metrics, summarizer, topology

ROOT = os.path.dirname(os.path.dirname(__file__))
ORGS = [os.path.join(ROOT, "configs_input", f) for f in ("org_s.json", "org_m.json", "org_l.json")]


def org_s():
    return allocator.load_org(ORGS[0])


def test_sizing_rule():
    assert allocator.size_subnet(50, 0.2) == (60, 62, 26)
    assert allocator.size_subnet(20, 0.2) == (24, 26, 27)
    assert allocator.size_subnet(10, 0.2) == (12, 14, 28)
    assert allocator.size_subnet(2, 0.2, "p2p") == (2, 4, 30)      # links ignore growth


def test_org_s_matches_proposal():
    got = {s.name: (str(s.v4), str(s.v6)) for s in allocator.plan(org_s())}
    assert got == {"LAN-HQ": ("192.168.1.0/26", "2001:db8:1:1::/64"),
                   "LAN-B1": ("192.168.1.64/27", "2001:db8:1:2::/64"),
                   "LAN-B2": ("192.168.1.96/28", "2001:db8:1:3::/64"),
                   "Link-A": ("192.168.1.112/30", "2001:db8:1:f000::/64"),
                   "Link-B": ("192.168.1.116/30", "2001:db8:1:f001::/64")}


@pytest.mark.parametrize("path", ORGS)
def test_no_overlap_aligned_and_inside_block(path):
    org = allocator.load_org(path)
    subs = allocator.plan(org)
    block = ipaddress.IPv4Network(org["ipv4_block"])
    for s in subs:
        assert s.v4.subnet_of(block)
        assert s.v4.num_addresses >= s.required + 2 or s.kind == "p2p"
        assert s.v6.prefixlen == 64
    allocator.check_overlaps(subs)


def test_largest_first_order():
    subs = allocator.plan(org_s())
    by_addr = sorted(subs, key=lambda s: s.v4.network_address)
    assert [s.prefixlen for s in by_addr] == sorted(s.prefixlen for s in subs)


def test_overlap_detected():
    subs = allocator.plan(org_s())
    subs[1].v4 = subs[0].v4
    with pytest.raises(allocator.AllocationError, match="overlap"):
        allocator.check_overlaps(subs)


def test_insufficient_space():
    org = org_s()
    org["ipv4_block"] = "192.168.1.0/26"
    with pytest.raises(allocator.AllocationError, match="insufficient"):
        allocator.plan(org)


def test_exact_fit_block():
    org = org_s()
    org["ipv4_block"] = "192.168.1.0/25"          # 120 of 128 addresses
    assert len(allocator.plan(org)) == 5


def test_metrics_org_s():
    org = org_s()
    subs = allocator.plan(org)
    v = metrics.vlsm_metrics(subs)
    assert (v["required"], v["allocated"], v["wasted"], v["utilization"]) == (100, 120, 20, 83.3)
    f = metrics.flsm_metrics(org, subs)
    assert f["allocated"] == 320 and f["fits"] is False and f["shortfall"] == 64


def test_summarization_org_s():
    org = org_s()
    subs = allocator.plan(org)
    routers, ifaces, adj, hosts = topology.build_topology(org, subs)
    routes = topology.remote_routes(org, subs, routers, adj)
    cnt = {r: summarizer.summarize_router(routes[r])["ipv4"] for r in routers}
    assert (cnt["R1"]["before"], cnt["R1"]["after"]) == (2, 2)
    assert (cnt["R2"]["before"], cnt["R2"]["after"]) == (3, 1)
    assert (cnt["R3"]["before"], cnt["R3"]["after"]) == (3, 1)
    assert summarizer.upstream_summary(subs)["ipv4"]["summary"] == "192.168.1.0/25"


def _parse(conf):
    ifs, r4, r6 = [], [], []
    for line in open(conf):
        if m := re.match(r" ip address (\S+)", line): ifs.append(ipaddress.ip_interface(m[1]))
        if m := re.match(r" ipv6 address (\S+)", line): ifs.append(ipaddress.ip_interface(m[1]))
        if m := re.match(r"ip route (\S+) (\S+)", line): r4.append((ipaddress.ip_network(m[1]), ipaddress.ip_address(m[2])))
        if m := re.match(r"ipv6 route (\S+) (\S+)", line): r6.append((ipaddress.ip_network(m[1]), ipaddress.ip_address(m[2])))
    return ifs, r4 + r6


def _forward(confs, src_router, dst):
    """Longest-prefix-match walk over the generated configs. Returns True if dst is reached."""
    node, seen = src_router, set()
    while True:
        ifs, routes = confs[node]
        if any(i.ip == dst for i in ifs):
            return True
        if any(dst in i.network for i in ifs if i.version == dst.version):
            return True                                   # directly connected subnet
        if node in seen:
            return False                                  # loop
        seen.add(node)
        cands = [(n, nh) for n, nh in routes if dst in n]
        if not cands:
            return False
        nh = max(cands, key=lambda c: c[0].prefixlen)[1]
        nxt = [r for r, (ifs2, _) in confs.items() if any(i.ip == nh for i in ifs2)]
        if not nxt:
            return False
        node = nxt[0]


@pytest.mark.parametrize("path", ORGS)
@pytest.mark.parametrize("variant", ["specific", "summarized"])
def test_generated_configs_give_full_reachability(path, variant, tmp_path):
    org, subs, _ = cli.run(path, str(tmp_path))
    routers = [s["router"] for s in org["sites"]]
    suffix = "" if variant == "specific" else "_summary"
    confs = {r: _parse(tmp_path / f"{r}{suffix}.conf") for r in routers}
    plan = json.load(open(tmp_path / "topology_plan.json"))
    targets = [ipaddress.ip_interface(h[k]).ip for h in plan["hosts"] for k in ("ipv4", "ipv6")]
    targets += [ipaddress.ip_interface(i[k]).ip for r in plan["routers"].values() for i in r for k in ("ipv4", "ipv6")]
    for r in routers:
        for t in targets:
            assert _forward(confs, r, t), f"{variant}: {r} cannot reach {t}"


def test_config_files_and_plan_written(tmp_path):
    cli.run(ORGS[0], str(tmp_path))
    for f in ("R1.conf", "R2.conf", "R3.conf", "R1_summary.conf", "R2_summary.conf", "R3_summary.conf",
              "topology_plan.json", "allocation.json", "allocation.csv", "ping_matrix.sh", "metrics.json"):
        assert (tmp_path / f).exists(), f
    plan = json.load(open(tmp_path / "topology_plan.json"))
    assert [h["name"] for h in plan["hosts"]] == ["PC1", "PC2", "PC3"]
    assert plan["hosts"][0]["gateway4"] == "192.168.1.1"
