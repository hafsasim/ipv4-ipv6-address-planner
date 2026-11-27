"""Routed lab in Mininet where each router runs FRRouting and loads the planner's config.

Run inside Ubuntu/WSL, from the project folder (topo.py must be in the same folder):
    sudo python3 simulation/topo_frr.py --dir output/org_s
    sudo python3 simulation/topo_frr.py --dir output/org_s --variant summary
    sudo python3 simulation/topo_frr.py --dir output/org_s --cli
If a run crashes, clean up with:  sudo mn -c

Unlike topo.py, router addresses and static routes are NOT added with Linux commands here.
mgmtd, zebra and staticd run on every router, and vtysh loads R1.conf / R2.conf / R3.conf into them."""
import argparse
import os
import re
import shutil
import sys
import time

from topo import load_plan, read_routes

FRR_BIN = "/usr/lib/frr"
DAEMONS = ("mgmtd", "zebra", "staticd")          # start order matters


def run_dir(router):
    return f"/var/run/frr/{router}"


def start_frr(node, router, conf_path):
    """Start FRR in the router's namespace (own pathspace) and load the planner config."""
    for d in (run_dir(router), f"/etc/frr/{router}", f"/var/lib/frr/{router}"):
        os.makedirs(d, exist_ok=True)
        shutil.chown(d, "frr", "frr")
    open(f"/etc/frr/{router}/vtysh.conf", "w").close()
    for daemon in DAEMONS:
        pid = f"{run_dir(router)}/{daemon}.pid"
        log = f"{run_dir(router)}/{daemon}.log"
        res = node.cmd(f"{FRR_BIN}/{daemon} -d -N {router} -i {pid} --log file:{log}; echo EXIT=$?")
        if "EXIT=0" not in res:
            raise RuntimeError(f"{router}: {daemon} did not start:\n{res}")
        time.sleep(1)
    tmp = f"{run_dir(router)}/load.conf"        # copy where the frr user can read it
    shutil.copyfile(conf_path, tmp)
    os.chmod(tmp, 0o644)
    res = node.cmd(f"vtysh -N {router} -f {tmp}; echo EXIT=$?")
    if "EXIT=0" not in res:
        raise RuntimeError(f"{router}: loading {conf_path} failed:\n{res}")


def stop_frr(router):
    """Stop this router's daemons using their pid files."""
    for daemon in reversed(DAEMONS):
        pid = f"{run_dir(router)}/{daemon}.pid"
        try:
            with open(pid) as f:
                number = int(f.read().strip())
            with open(f"/proc/{number}/comm") as f:
                if f.read().strip() == daemon:    # do not kill an unrelated, reused pid
                    os.kill(number, 15)
        except (OSError, ValueError):
            pass
    time.sleep(0.5)
    shutil.rmtree(run_dir(router), ignore_errors=True)


def missing_routes(node, routes4, routes6):
    """Configured prefixes that FRR has not yet installed in the router's kernel table.
    Routers get no routes from Linux commands, so any "via" route here was installed by FRR.
    (FRR routes may show as "proto 196" instead of "proto static", so do not filter on that.)"""
    missing = []
    for command, routes in (("ip route show", routes4), ("ip -6 route show", routes6)):
        table = re.sub(r"\x1b\[[0-9;]*m", "", node.cmd(command))      # remove colour codes
        installed = {line.split()[0] for line in table.splitlines() if " via " in line}
        missing += [prefix for prefix, _ in routes if prefix not in installed]
    return missing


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

    setLogLevel("info")
    plan = load_plan(os.path.join(args.dir, "topology_plan.json"))
    suffix = "_summary" if args.variant == "summary" else ""
    for r in plan["routers"]:                     # leftovers from an interrupted run
        stop_frr(r)

    net = Mininet(controller=None, autoSetMacs=True)
    try:
        routers = {r: net.addHost(r, cls=LinuxRouter, ip=None) for r in plan["routers"]}
        hosts = {h["name"]: net.addHost(h["name"], ip=None) for h in plan["hosts"]}
        done_links = set()
        for r, ifaces in plan["routers"].items():
            for i in ifaces:
                if i["peer"] is None:
                    host = next(h for h in plan["hosts"] if h["lan"] == i["subnet"])
                    net.addLink(hosts[host["name"]], routers[r], intfName1=f'{host["name"]}-eth0',
                                intfName2=i["interface"])
                elif i["subnet"] not in done_links:
                    done_links.add(i["subnet"])
                    other = i["peer"]
                    other_if = next(x["interface"] for x in plan["routers"][other]
                                    if x["subnet"] == i["subnet"])
                    net.addLink(routers[r], routers[other], intfName1=i["interface"], intfName2=other_if)
        net.start()

        expected = {}
        for r, ifaces in plan["routers"].items():
            for i in ifaces:
                routers[r].cmd(f'ip link set dev {i["interface"]} up')
            conf = os.path.join(args.dir, f"{r}{suffix}.conf")
            expected[r] = read_routes(conf)
            print(f"Starting FRR on {r} and loading {conf}")
            start_frr(routers[r], r, conf)

        for h in plan["hosts"]:
            node, dev = hosts[h["name"]], f'{h["name"]}-eth0'
            node.cmd(f"ip link set dev {dev} up")
            node.cmd(f'ip addr add {h["ipv4"]} dev {dev}')
            node.cmd(f'ip -6 addr add {h["ipv6"]} dev {dev} nodad')
            node.cmd(f'ip route add default via {h["gateway4"]}')
            node.cmd(f'ip -6 route add default via {h["gateway6"]}')

        for _ in range(30):                       # wait up to 30 s for FRR to install routes
            missing = {r: missing_routes(routers[r], *expected[r]) for r in routers}
            if not any(missing.values()):
                break
            time.sleep(1)
        if any(missing.values()):
            for r, node in routers.items():
                for command in ("show ip route", "show ipv6 route"):
                    print(f"--- {r}: {command} ---\n" + node.cmd(f'vtysh -N {r} -c "{command}"'))
                print(f"--- {r}: kernel ---\n" + node.cmd("ip route") + node.cmd("ip -6 route"))
            raise RuntimeError(f"FRR did not install these routes: {missing}")
        time.sleep(3)                             # let IPv6 addresses finish duplicate detection

        out = [f"=== FRR routing tables ({args.variant} routes) ==="]
        for r, node in routers.items():
            for command in ("show ip route", "show ipv6 route"):
                out.append(f"--- {r}: {command} ---\n" + node.cmd(f'vtysh -N {r} -c "{command}"'))

        out.append("=== Reachability: every host to every host and router interface, 3 pings each ===")
        router_addrs = [(r, i["ipv4"].split("/")[0], i["ipv6"].split("/")[0])
                        for r, ifs in plan["routers"].items() for i in ifs]
        ok = total = 0
        for h in plan["hosts"]:
            targets = [(g["name"], g["ipv4"].split("/")[0], g["ipv6"].split("/")[0])
                       for g in plan["hosts"] if g["name"] != h["name"]] + router_addrs
            for name, a4, a6 in targets:
                for fam, addr in (("IPv4", a4), ("IPv6", a6)):
                    res = hosts[h["name"]].cmd(
                        f"ping {'-6 ' if fam == 'IPv6' else ''}-c 3 -W 2 -q {addr}")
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
        path = f"output/results/frr_check_{plan['organization']}_{args.variant}.txt"
        with open(path, "w") as f:
            f.write(text)
        print(f"\nSaved to {path}")
        if args.cli:
            print("FRR shell example:  mininet> R1 vtysh -N R1 -c 'show ip route'")
            CLI(net)
    finally:
        for r in plan["routers"]:
            stop_frr(r)
        net.stop()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="output/org_s", help="planner output folder")
    ap.add_argument("--variant", choices=["specific", "summary"], default="specific")
    ap.add_argument("--cli", action="store_true", help="open the Mininet prompt at the end")
    a = ap.parse_args()
    if os.geteuid() != 0:
        sys.exit("Run with sudo:  sudo python3 simulation/topo_frr.py --dir output/org_s")
    if not os.path.exists(f"{FRR_BIN}/zebra"):
        sys.exit("FRR is not installed:  sudo apt install -y frr")
    build_and_run(a)