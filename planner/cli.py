"""Command line tool.  python -m planner.cli configs_input/org_s.json --out output/org_s"""
import argparse
import csv
import json
import os

from . import allocator, generator, metrics, summarizer, topology


def run(path, outdir, generate=True):
    org = allocator.load_org(path)
    subnets = allocator.plan(org)
    os.makedirs(outdir, exist_ok=True)
    alloc = allocator.allocation_dict(org, subnets)
    json.dump(alloc, open(os.path.join(outdir, "allocation.json"), "w"), indent=2)

    routers, ifaces, adj, hosts = topology.build_topology(org, subnets)
    routes = topology.remote_routes(org, subnets, routers, adj)
    summ = {r: summarizer.summarize_router(routes[r]) for r in routers}
    up = summarizer.upstream_summary(subnets)

    result = dict(organization=org["name"], subnets=len(subnets), routers=len(routers),
                  vlsm=metrics.vlsm_metrics(subnets), flsm=metrics.flsm_metrics(org, subnets),
                  alloc_time_ms=metrics.time_allocation(org),
                  route_counts={r: {f: {"before": summ[r][f]["before"], "after": summ[r][f]["after"]}
                                    for f in ("ipv4", "ipv6")} for r in routers},
                  upstream=up)
    json.dump(result, open(os.path.join(outdir, "metrics.json"), "w"), indent=2)

    with open(os.path.join(outdir, "allocation.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "type", "hosts", "required", "prefix", "ipv4", "ipv6"])
        for s in subnets:
            w.writerow([s.name, s.kind, s.hosts, s.required, f"/{s.prefixlen}", s.v4, s.v6])
    if generate:
        generator.generate(org, subnets, outdir)
    return org, subnets, result


def print_report(org, subnets, r):
    print(f"\n=== {org['name']}: {len(subnets)} subnets, block {org['ipv4_block']} / {org['ipv6_block']} ===")
    print(f"{'Subnet':<14}{'Type':<5}{'Hosts':>6}{'Need':>6}  {'IPv4':<20}{'IPv6'}")
    for s in sorted(subnets, key=lambda x: (x.v4.network_address)):
        print(f"{s.name:<14}{s.kind:<5}{s.hosts:>6}{s.required:>6}  {str(s.v4):<20}{s.v6}")
    v, f = r["vlsm"], r["flsm"]
    print(f"VLSM : required {v['required']}, allocated {v['allocated']}, wasted {v['wasted']}, utilization {v['utilization']}%")
    if f["fits"]:
        print(f"FLSM : /{f['prefixlen']} each, allocated {f['allocated']}, wasted {f['wasted']}, utilization {f['utilization']}%")
    else:
        print(f"FLSM : /{f['prefixlen']} each needs {f['allocated']} addresses; block has {f['block_size']} -> DOES NOT FIT (short by {f['shortfall']})")
    print(f"Allocation time: {r['alloc_time_ms']} ms")
    for rt, c in r["route_counts"].items():
        print(f"  {rt}: IPv4 routes {c['ipv4']['before']} -> {c['ipv4']['after']}, IPv6 {c['ipv6']['before']} -> {c['ipv6']['after']}")
    print(f"  Outside router: {r['upstream']['ipv4']['before']} -> 1 route ({r['upstream']['ipv4']['summary']})")


def main():
    ap = argparse.ArgumentParser(description="IPv4/IPv6 address planner (VLSM) and FRR config generator")
    ap.add_argument("inputs", nargs="+", help="organization JSON file(s)")
    ap.add_argument("--out", default="output", help="output directory (one sub-folder per organization)")
    ap.add_argument("--no-configs", action="store_true", help="only allocate and compute metrics")
    a = ap.parse_args()
    for p in a.inputs:
        try:
            name = os.path.splitext(os.path.basename(p))[0]
            org, subnets, res = run(p, os.path.join(a.out, name), generate=not a.no_configs)
            print_report(org, subnets, res)
        except allocator.AllocationError as e:
            print(f"ERROR ({p}): {e}")
            raise SystemExit(1)


if __name__ == "__main__":
    main()
