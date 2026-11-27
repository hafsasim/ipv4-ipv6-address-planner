"""Builds the routed lab in Mininet from the planner's output and checks it.

Run (inside Ubuntu/WSL, from the project folder):
    sudo python3 simulation/topo.py --dir output/org_s
    sudo python3 simulation/topo.py --dir output/org_s --variant summary
    sudo python3 simulation/topo.py --dir output/org_s --cli        # opens the Mininet prompt
If a run crashes, clean up with:  sudo mn -c

Routers are Mininet nodes with IP forwarding. Addresses come from topology_plan.json and the static
routes are read from the planner's R1.conf / R2.conf / R3.conf (or *_summary.conf) files."""
import argparse
import json
import os
import re
import sys


def read_routes(conf_path):
    """Return (ipv4_routes, ipv6_routes) as lists of (prefix, next_hop) from a generated FRR config."""
    r4, r6 = [], []
    for line in open(conf_path):
        m = re.match(r"^ip route (\S+) (\S+)", line)
        if m:
            r4.append((m.group(1), m.group(2)))
        m = re.match(r"^ipv6 route (\S+) (\S+)", line)
        if m:
            r6.append((m.group(1), m.group(2)))
    return r4, r6


def load_plan(plan_path):
    return json.load(open(plan_path))


def build_and_run(args):
    from mininet.net import Mininet
    from mininet.node import Node
    from mininet.log import setLogLevel
    from mininet.cli import CLI

    class LinuxRouter(Node):
        def config(self, **params):
            super().config(**params)
            self.cmd("sysctl -w net.ipv4.ip_forward=1")
            self.cmd("sysctl -w net.ipv6.conf.all.forwarding=1")

        def terminate(self):
            self.cmd("sysctl -w net.ipv4.ip_forward=0")
            self.cmd("sysctl -w net.ipv6.conf.all.forwarding=0")
            super().terminate()

    setLogLevel("info")
    plan = load_plan(os.path.join(args.dir, "topology_plan.json"))
    suffix = "_summary" if args.variant == "summary" else ""
    net = Mininet(controller=None, autoSetMacs=True)

    routers = {r: net.addHost(r, cls=LinuxRouter, ip=None) for r in plan["routers"]}
    hosts = {h["name"]: net.addHost(h["name"], ip=None) for h in plan["hosts"]}

    # LAN links (host <-> router) and router-router links, using the interface names from the plan
    done_links = set()
    for r, ifaces in plan["routers"].items():
        for i in ifaces:
            if i["peer"] is None:                          # LAN interface: find the host on that LAN
                host = next(h for h in plan["hosts"] if h["lan"] == i["subnet"])
                net.addLink(hosts[host["name"]], routers[r], intfName1=f'{host["name"]}-eth0',
                            intfName2=i["interface"])
            elif i["subnet"] not in done_links:            # router-router link: create once
                done_links.add(i["subnet"])
                other = i["peer"]
                other_if = next(x["interface"] for x in plan["routers"][other] if x["subnet"] == i["subnet"])
                net.addLink(routers[r], routers[other], intfName1=i["interface"], intfName2=other_if)
    net.start()

    # Addresses, forwarding and static routes
    for r, ifaces in plan["routers"].items():
        node = routers[r]
        for i in ifaces:
            node.cmd(f'ip link set dev {i["interface"]} up')
            node.cmd(f'ip addr add {i["ipv4"]} dev {i["interface"]}')
            node.cmd(f'ip -6 addr add {i["ipv6"]} dev {i["interface"]} nodad')
        r4, r6 = read_routes(os.path.join(args.dir, f"{r}{suffix}.conf"))
        for prefix, nh in r4:
            node.cmd(f"ip route add {prefix} via {nh}")
        for prefix, nh in r6:
            node.cmd(f"ip -6 route add {prefix} via {nh}")
    for h in plan["hosts"]:
        node = hosts[h["name"]]
        node.cmd(f'ip link set dev {h["name"]}-eth0 up')
        node.cmd(f'ip addr add {h["ipv4"]} dev {h["name"]}-eth0')
        node.cmd(f'ip -6 addr add {h["ipv6"]} dev {h["name"]}-eth0 nodad')
        node.cmd(f'ip route add default via {h["gateway4"]}')
        node.cmd(f'ip -6 route add default via {h["gateway6"]}')

    out = []
    out.append(f"=== Routing tables ({args.variant} routes) ===")
    for r, node in routers.items():
        out.append(f"--- {r}: ip route ---\n" + node.cmd("ip route"))
        out.append(f"--- {r}: ip -6 route ---\n" + node.cmd("ip -6 route"))

    out.append("=== Reachability: every host to every host and router interface, 3 pings each ===")
    router_addrs = [(r, i["ipv4"].split("/")[0], i["ipv6"].split("/")[0])
                    for r, ifs in plan["routers"].items() for i in ifs]
    ok = total = 0
    for h in plan["hosts"]:
        node = hosts[h["name"]]
        targets = [(g["name"], g["ipv4"].split("/")[0], g["ipv6"].split("/")[0])
                   for g in plan["hosts"] if g["name"] != h["name"]] + \
                  [(f"{r}", a4, a6) for r, a4, a6 in router_addrs]
        for name, a4, a6 in targets:
            for fam, addr in (("IPv4", a4), ("IPv6", a6)):
                res = node.cmd(f"ping {'-6 ' if fam == 'IPv6' else ''}-c 3 -W 2 -q {addr}")
                passed = " 0% packet loss" in res
                total += 1
                ok += passed
                out.append(f'{h["name"]} -> {name} {fam} {addr}: {"PASS" if passed else "FAIL"}')
    out.append(f"Reachability pass rate: {ok}/{total} = {100 * ok / total:.1f}%")

    first, last = plan["hosts"][0], plan["hosts"][-1]
    out.append(f'=== traceroute {first["name"]} -> {last["name"]} ===')
    out.append(hosts[first["name"]].cmd(f'traceroute -n {last["ipv4"].split("/")[0]}'))
    out.append(hosts[first["name"]].cmd(f'traceroute6 -n {last["ipv6"].split("/")[0]}'))

    text = "\n".join(out)
    print(text)
    os.makedirs("output/results", exist_ok=True)
    path = f"output/results/lab_check_{plan['organization']}_{args.variant}.txt"
    open(path, "w").write(text)
    print(f"\nSaved to {path}")
    if args.cli:
        CLI(net)
    net.stop()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="output/org_s", help="planner output folder")
    ap.add_argument("--variant", choices=["specific", "summary"], default="specific")
    ap.add_argument("--cli", action="store_true", help="open the Mininet prompt at the end")
    a = ap.parse_args()
    if os.geteuid() != 0:
        sys.exit("Run with sudo:  sudo python3 simulation/topo.py --dir output/org_s")
    build_and_run(a)