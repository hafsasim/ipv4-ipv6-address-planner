"""Delay / loss / bandwidth experiments on the FRR lab (3 conditions x 3 runs).

Run from the project folder (topo.py and topo_frr.py must be in the same folder as this file):
    sudo python3 simulation/experiments.py --quick     # short trial: 1 run, 5 pings
    sudo python3 simulation/experiments.py             # full: 3 runs, 20 pings
Impairments are set on BOTH ends of every router-to-router link, so "per direction" values apply once
each way: netem delay and loss, with tbf limiting the link to 10 Mbit/s in all three conditions.
The three PCs ping at the same time (one target at a time each), 0.2 s between echo requests."""
import argparse
import csv
import os
import re
import statistics
import sys
import threading
import time
from collections import deque

from topo import load_plan, read_routes
from topo_frr import missing_routes, start_frr, stop_frr

# name: (one-way delay in ms, one-way loss in %)
CONDITIONS = {"C1": (0, 0.0), "C2": (25, 1.0), "C3": (75, 2.5)}
RATE = "10mbit"


def link_distances(plan):
    """dist[a][b] = number of router-to-router links between routers a and b."""
    adj = {r: [i["peer"] for i in ifs if i["peer"]] for r, ifs in plan["routers"].items()}
    dist = {}
    for src in adj:
        d, queue = {src: 0}, deque([src])
        while queue:
            node = queue.popleft()
            for nb in adj[node]:
                if nb not in d:
                    d[nb] = d[node] + 1
                    queue.append(nb)
        dist[src] = d
    return dist


def targets_for(plan, host, dist):
    """(target name, family, address, impaired links crossed) for one source host."""
    found = [(g["name"], g, g["router"]) for g in plan["hosts"] if g["name"] != host["name"]]
    found += [(r, i, r) for r, ifs in plan["routers"].items() for i in ifs]
    return [(name, fam, item[key].split("/")[0], dist[host["router"]][router])
            for name, item, router in found
            for fam, key in (("IPv4", "ipv4"), ("IPv6", "ipv6"))]


def parse_ping(text):
    """Return (sent, received, average RTT in ms or None)."""
    counts = re.search(r"(\d+) packets transmitted, (\d+) received", text)
    if not counts:
        raise RuntimeError(f"could not read ping output:\n{text}")
    rtt = re.search(r"= [\d.]+/([\d.]+)/", text)
    return int(counts[1]), int(counts[2]), float(rtt[1]) if rtt else None


def checked(node, command):
    res = node.cmd(f"{command}; echo EXIT=$?")
    if "EXIT=0" not in res:
        raise RuntimeError(f"{node.name}: '{command}' failed:\n{res}")


def apply_condition(plan, routers, delay, loss):
    shown = []
    for r, ifs in plan["routers"].items():
        for i in ifs:
            if i["peer"] is None:
                continue
            dev, node = i["interface"], routers[r]
            node.cmd(f"tc qdisc del dev {dev} root 2>/dev/null")
            tbf = f"tbf rate {RATE} burst 32kbit latency 400ms"
            if delay or loss:
                checked(node, f"tc qdisc add dev {dev} root handle 1: netem delay {delay}ms loss {loss}%")
                checked(node, f"tc qdisc add dev {dev} parent 1: handle 10: {tbf}")
            else:
                checked(node, f"tc qdisc add dev {dev} root handle 10: {tbf}")
            shown.append(f"{r} {dev}:\n" + node.cmd(f"tc qdisc show dev {dev}"))
    return "\n".join(shown)


def ping_all(plan, hosts, dist, count):
    rows, errors = [], []

    def worker(h):
        try:
            for name, fam, addr, links in targets_for(plan, h, dist):
                command = ["ping", "-6" if fam == "IPv6" else "-4", "-c", str(count),
                           "-i", "0.2", "-W", "2", "-q", addr]
                out = hosts[h["name"]].popen(command).communicate()[0].decode()
                sent, received, rtt = parse_ping(out)
                rows.append(dict(source=h["name"], target=name, family=fam, address=addr,
                                 links=links, sent=sent, received=received, avg_rtt_ms=rtt))
        except Exception as e:                       # report thread errors to the main program
            errors.append(f'{h["name"]}: {e}')

    threads = [threading.Thread(target=worker, args=(h,)) for h in plan["hosts"]]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if errors:
        raise RuntimeError("\n".join(errors))
    return rows


def run_stats(rows):
    """One run -> {(family, links or 'all'): (reachability %, loss %, avg RTT ms)}."""
    out = {}
    for fam in ("IPv4", "IPv6"):
        for links in ["all"] + sorted({r["links"] for r in rows}):
            group = [r for r in rows if r["family"] == fam and links in ("all", r["links"])]
            sent = sum(r["sent"] for r in group)
            received = sum(r["received"] for r in group)
            rtt_sum = sum(r["avg_rtt_ms"] * r["received"] for r in group if r["received"])
            out[(fam, links)] = (100 * sum(r["received"] > 0 for r in group) / len(group),
                                 100 * (sent - received) / sent,
                                 rtt_sum / received if received else None)
    return out


def mean_sd(values):
    values = [v for v in values if v is not None]
    if not values:
        return "n/a"
    sd = statistics.stdev(values) if len(values) > 1 else 0.0
    return f"{statistics.mean(values):.2f} +/- {sd:.2f}"


def summarize(results):
    """results: {condition: [run_stats, ...]} -> list of table rows."""
    table = []
    for cond, runs in results.items():
        for fam, links in runs[0]:
            delay, loss = CONDITIONS[cond]
            n = None if links == "all" else links
            table.append(dict(
                condition=cond, family=fam, impaired_links=links, runs=len(runs),
                reachability_pct=mean_sd([x[(fam, links)][0] for x in runs]),
                loss_pct=mean_sd([x[(fam, links)][1] for x in runs]),
                expected_loss_pct="" if n is None else f"{100 * (1 - (1 - loss / 100) ** (2 * n)):.2f}",
                rtt_ms=mean_sd([x[(fam, links)][2] for x in runs]),
                added_rtt_ms="" if n is None else 2 * delay * n))
    return table


def format_table(table):
    columns = list(table[0])
    widths = {c: max(len(c), *(len(str(r[c])) for r in table)) for c in columns}
    lines = ["  ".join(c.ljust(widths[c]) for c in columns)]
    lines += ["  ".join(str(r[c]).ljust(widths[c]) for c in columns) for r in table]
    return "\n".join(lines) + "\n"


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(args):
    from mininet.net import Mininet
    from mininet.node import Node
    from mininet.log import setLogLevel

    class LinuxRouter(Node):
        def config(self, **params):
            super().config(**params)
            self.cmd("sysctl -w net.ipv4.ip_forward=1")
            self.cmd("sysctl -w net.ipv6.conf.all.forwarding=1")

    setLogLevel("warning")
    runs, count = (1, 5) if args.quick else (3, 20)
    outdir = "output/results/experiments" + ("_quick" if args.quick else "")
    os.makedirs(outdir, exist_ok=True)
    plan = load_plan(os.path.join(args.dir, "topology_plan.json"))
    dist = link_distances(plan)
    for r in plan["routers"]:
        stop_frr(r)

    net = Mininet(controller=None, autoSetMacs=True)
    try:
        routers = {r: net.addHost(r, cls=LinuxRouter, ip=None) for r in plan["routers"]}
        hosts = {h["name"]: net.addHost(h["name"], ip=None) for h in plan["hosts"]}
        done = set()
        for r, ifs in plan["routers"].items():
            for i in ifs:
                if i["peer"] is None:
                    h = next(h for h in plan["hosts"] if h["lan"] == i["subnet"])
                    net.addLink(hosts[h["name"]], routers[r], intfName1=f'{h["name"]}-eth0',
                                intfName2=i["interface"])
                elif i["subnet"] not in done:
                    done.add(i["subnet"])
                    other_if = next(x["interface"] for x in plan["routers"][i["peer"]]
                                    if x["subnet"] == i["subnet"])
                    net.addLink(routers[r], routers[i["peer"]], intfName1=i["interface"],
                                intfName2=other_if)
        net.start()
        expected = {}
        for r, ifs in plan["routers"].items():
            for i in ifs:
                routers[r].cmd(f'ip link set dev {i["interface"]} up')
            conf = os.path.join(args.dir, f"{r}.conf")
            expected[r] = read_routes(conf)
            print(f"Starting FRR on {r}", flush=True)
            start_frr(routers[r], r, conf)
        for h in plan["hosts"]:
            node, dev = hosts[h["name"]], f'{h["name"]}-eth0'
            node.cmd(f"ip link set dev {dev} up")
            node.cmd(f'ip addr add {h["ipv4"]} dev {dev}')
            node.cmd(f'ip -6 addr add {h["ipv6"]} dev {dev} nodad')
            node.cmd(f'ip route add default via {h["gateway4"]}')
            node.cmd(f'ip -6 route add default via {h["gateway6"]}')
        for _ in range(30):
            if not any(missing_routes(routers[r], *expected[r]) for r in routers):
                break
            time.sleep(1)
        else:
            raise RuntimeError("FRR did not install all routes")
        time.sleep(3)

        raw, per_run, results = [], [], {}
        for cond, (delay, loss) in CONDITIONS.items():
            settings = apply_condition(plan, routers, delay, loss)
            with open(f"{outdir}/tc_{cond}.txt", "w") as f:
                f.write(settings)
            print(f"\n{cond}: delay {delay} ms and loss {loss}% per direction, {RATE}\n{settings}")
            results[cond] = []
            for run in range(1, runs + 1):
                started = time.time()
                rows = ping_all(plan, hosts, dist, count)
                raw += [dict(condition=cond, run=run, **row) for row in rows]
                stats = run_stats(rows)
                results[cond].append(stats)
                per_run += [dict(condition=cond, run=run, family=fam, impaired_links=links,
                                 reachability_pct=round(v[0], 2), loss_pct=round(v[1], 2),
                                 avg_rtt_ms=None if v[2] is None else round(v[2], 3))
                            for (fam, links), v in stats.items()]
                write_csv(f"{outdir}/raw_pings.csv", raw)      # saved after every run
                write_csv(f"{outdir}/per_run.csv", per_run)
                print(f"  {cond} run {run}/{runs} finished in {time.time() - started:.0f} s", flush=True)

        table = summarize(results)
        write_csv(f"{outdir}/summary.csv", table)
        text = f"Mean +/- sample standard deviation over {runs} run(s), {count} pings per target\n\n"
        text += format_table(table)
        with open(f"{outdir}/summary.txt", "w") as f:
            f.write(text)
        print("\n" + text + f"\nSaved in {outdir}")
    finally:
        for r in plan["routers"]:
            stop_frr(r)
        net.stop()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="output/org_s", help="planner output folder")
    ap.add_argument("--quick", action="store_true", help="short trial: 1 run, 5 pings")
    a = ap.parse_args()
    if os.geteuid() != 0:
        sys.exit("Run with sudo:  sudo python3 simulation/experiments.py")
    main(a)