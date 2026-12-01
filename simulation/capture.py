"""Packet captures (.pcapng) of the key protocol exchanges on the FRR lab.

Run from the project folder (topo.py, topo_frr.py and experiments.py must be next to this file):
    sudo python3 simulation/capture.py
Results are written to output/captures/."""
import argparse
import os
import struct
import sys
import time

from experiments import apply_condition
from topo import load_plan, read_routes
from topo_frr import missing_routes, start_frr, stop_frr

TMP = "/tmp/cn_captures"


def pcap_to_pcapng(src, dst):
    """Convert a classic pcap file (as written by tcpdump) to pcapng. Returns the packet count."""
    with open(src, "rb") as f:
        data = f.read()
    magics = {b"\xd4\xc3\xb2\xa1": ("<", 6), b"\xa1\xb2\xc3\xd4": (">", 6),
              b"\x4d\x3c\xb2\xa1": ("<", 9), b"\xa1\xb2\x3c\x4d": (">", 9)}
    if data[:4] not in magics:
        raise RuntimeError(f"{src} is not a pcap file")
    order, digits = magics[data[:4]]
    snaplen, linktype = struct.unpack(order + "II", data[16:24])

    def block(kind, body):
        size = len(body) + 12
        return struct.pack("<II", kind, size) + body + struct.pack("<I", size)

    out = [block(0x0A0D0D0A, struct.pack("<IHHq", 0x1A2B3C4D, 1, 0, -1))]      # section header
    tsresol = struct.pack("<HHB3xHH", 9, 1, digits, 0, 0)                       # time resolution
    out.append(block(1, struct.pack("<HHI", linktype & 0xFFFF, 0, snaplen) + tsresol))
    pos, count = 24, 0
    while pos + 16 <= len(data):
        sec, frac, caplen, length = struct.unpack(order + "IIII", data[pos:pos + 16])
        packet = data[pos + 16:pos + 16 + caplen]
        if len(packet) < caplen:
            break
        stamp = sec * 10 ** digits + frac
        body = struct.pack("<IIIII", 0, stamp >> 32, stamp & 0xFFFFFFFF, caplen, length)
        out.append(block(6, body + packet + b"\0" * (-caplen % 4)))             # packet block
        pos += 16 + caplen
        count += 1
    with open(dst, "wb") as f:
        f.write(b"".join(out))
    return count


def capture(name, node, dev, expression, traffic_node, command, outdir):
    """Run tcpdump on node/dev while traffic_node runs command; save a .pcapng and the command output."""
    raw = f"{TMP}/{name}.pcap"
    for n in capture.nodes:                       # empty ARP / neighbour caches so they show up
        n.cmd("ip neigh flush all")
    proc = node.popen(["tcpdump", "-i", dev, "-n", "-U", "-Z", "root", "-w", raw, expression])
    try:
        time.sleep(2)
        if proc.poll() is not None:
            raise RuntimeError(f"tcpdump stopped early: {proc.communicate()[1].decode()}")
        result = traffic_node.cmd(command)
        time.sleep(1)
    finally:
        if proc.poll() is None:
            proc.terminate()
        err = proc.communicate()[1].decode()
    if not os.path.exists(raw):
        raise RuntimeError(f"no capture file for {name}:\n{err}")
    count = pcap_to_pcapng(raw, f"{outdir}/{name}.pcapng")
    with open(f"{outdir}/{name}.txt", "w") as f:
        f.write(f"capture on {node.name} {dev}\n{traffic_node.name}$ {command}\n{result}")
    print(f"{name}.pcapng: {count} packets (captured on {node.name} {dev})")
    if count == 0:
        raise RuntimeError(f"{name} captured no packets:\n{err}\n{result}")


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
    outdir = "output/captures"
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(TMP, exist_ok=True)
    plan = load_plan(os.path.join(args.dir, "topology_plan.json"))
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

        addr = {h["name"]: (h["ipv4"].split("/")[0], h["ipv6"].split("/")[0]) for h in plan["hosts"]}
        pc1, r1 = hosts["PC1"], routers["R1"]
        capture.nodes = list(routers.values()) + list(hosts.values())
        pc1.cmd(f"ping -c 1 {addr['PC2'][0]}; ping -6 -c 1 {addr['PC2'][1]}")

        capture("1_ipv4_ping_arp", r1, "R1-eth1", "arp or icmp",
                pc1, f"ping -4 -c 4 {addr['PC2'][0]}", outdir)
        capture("2_ipv6_ping_ndp", r1, "R1-eth1", "icmp6",
                pc1, f"ping -6 -c 4 {addr['PC2'][1]}", outdir)
        capture("3_ipv4_traceroute", pc1, "PC1-eth0", "udp or icmp",
                pc1, f"traceroute -n {addr['PC3'][0]}", outdir)
        capture("4_ipv6_traceroute", pc1, "PC1-eth0", "udp or icmp6",
                pc1, f"traceroute6 -n {addr['PC3'][1]}", outdir)
        apply_condition(plan, routers, 25, 1.0)                     # condition C2
        capture("5_ipv4_ping_C2", pc1, "PC1-eth0", "icmp",
                pc1, f"ping -4 -c 20 -i 0.2 {addr['PC2'][0]}", outdir)
        print(f"\nSaved in {outdir}")
    finally:
        for r in plan["routers"]:
            stop_frr(r)
        net.stop()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="output/org_s", help="planner output folder")
    a = ap.parse_args()
    if os.geteuid() != 0:
        sys.exit("Run with sudo:  sudo python3 simulation/capture.py")
    main(a)