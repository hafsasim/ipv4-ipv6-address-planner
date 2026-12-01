# IPv4/IPv6 Address Planner: VLSM Allocation with Simulator-Verified Configurations

**CS3001 Computer Networks, Fall 2026 | Project 16 | FAST School of Computing, NUCES Karachi**

| Member | ID |
|---|---|
| Hafsa Asim | 24K-0825 |
| Layqa Fatima | 23K-0572 |

- GitHub repository: [FILL IN: repo link]
- Demo video (Google Drive): [FILL IN: video link]
- Technical report: `Technical_Report.pdf` (5 pages) [FILL IN: confirm the file name]

---

## 1. What this project does

Subnet plans are usually worked out by hand, which leads to overlapping prefixes, over-sized blocks and typing mistakes in router configs. This project is a Python tool that:

1. Reads a JSON file describing an organization (sites, hosts per subnet, growth %, an IPv4 block and an IPv6 /48).
2. Allocates IPv4 subnets with **VLSM** (largest first) and IPv6 **nibble-aligned /64** subnets.
3. Checks for overlaps and insufficient space.
4. Generates **FRRouting** router configs (Jinja2) and a ping-matrix script.
5. Analyses **route summarization** (routes before and after).
6. Compares VLSM with a **fixed-length subnetting (FLSM)** baseline.

The generated plan is then loaded into a **Mininet + FRRouting** lab (3 routers, 5 subnets) and verified with ping, routing tables and traceroute. Delay, loss and bandwidth impairments are applied with `tc netem` and `tc tbf`, and packet captures (`.pcapng`) are taken.

### Functional features

| ID | Feature | Where |
|---|---|---|
| F1 | IPv4 VLSM allocation, largest-first, with growth-factor sizing | `planner/allocator.py` |
| F2 | IPv6 allocation of nibble-aligned /64 subnets from the /48 | `planner/allocator.py` |
| F3 | Overlap and insufficient-space detection | `planner/allocator.py` |
| F4 | Jinja2 generation of FRR router configs and the ping-matrix script | `planner/generator.py`, `planner/templates/frr.conf.j2` |
| F5 | Route summarization analysis (route count before and after) | `planner/summarizer.py` |
| F6 | Routed multi-router topology with generated configs and static routes | `simulation/topo_frr.py` |
| F7 | Impairment emulation with `tc netem` and `tc tbf` | `simulation/experiments.py` |
| F8 | Automated IPv4/IPv6 ping matrix and traceroute collection | `output/*/ping_matrix.sh`, `simulation/experiments.py`, `simulation/capture.py` |

---

## 2. Repository layout

```
.
├── README.md                     this file
├── ARCHITECTURE.md               topology, subnets, IPs, ports, devices, communication flows
├── AI_DISCLOSURE.md              AI-use disclosure
├── Project_Proposal.pdf          project proposal [FILL IN: confirm the file name]
├── Technical_Report.pdf          technical report [FILL IN: confirm the file name]
├── make_orgs.py                  writes configs_input/org_s|m|l.json
├── make_diagram.py               draws the topology diagram (needs Graphviz)
├── configs_input/                organization input files (Org-S, Org-M, Org-L)
├── planner/                      the planning engine
│   ├── allocator.py              VLSM, IPv6 /64, overlap and capacity checks
│   ├── topology.py               routers, interfaces, next hops
│   ├── summarizer.py             route summarization
│   ├── metrics.py                FLSM baseline, utilization, timing
│   ├── generator.py              renders configs and ping scripts
│   ├── cli.py                    command-line entry point
│   └── templates/frr.conf.j2     FRR config template
├── simulation/                   Mininet + FRR lab (Linux only)
│   ├── topo.py                   plain Linux-router lab (also holds shared helpers)
│   ├── topo_frr.py               lab where every router runs FRRouting
│   ├── experiments.py            3 conditions x 3 runs with netem/tbf
│   └── capture.py                writes the .pcapng captures
├── tests/test_planner.py         unit tests for the planner
├── output/
│   ├── org_s|org_m|org_l/        generated plans, configs, metrics, ping scripts
│   ├── captures/                 5 .pcapng files + a short .txt note for each
│   └── results/                  routing tables, ping results, experiment results
└── Screenshots/                  terminal screenshots
    └── annotated/                annotated Wireshark screenshots
```

---

## 3. Requirements

| Part | Needs | OS |
|---|---|---|
| Planner (F1-F5) | Python 3.9+, `jinja2`, `pytest` (tests only), Graphviz `dot` (diagram only) | Windows, macOS or Linux |
| Simulation (F6-F8) | Mininet, FRRouting, `tcpdump`, `tc` (iproute2), `traceroute`, Python 3, root access | Linux only: Ubuntu 22.04/24.04, or Ubuntu on WSL2 |
| Packet analysis | Wireshark | Any |

Versions used: Python [FILL IN: `python3 --version`], FRRouting [FILL IN: `vtysh -v`], Mininet [FILL IN: `mn --version`], Ubuntu [FILL IN: `lsb_release -d`].

`simulation/topo_frr.py` starts the `mgmtd`, `zebra` and `staticd` daemons from `/usr/lib/frr`, so it needs an FRRouting version that includes `mgmtd`.

---

## 4. Setup

### 4.1 Planner only (any OS)

```bash
git clone [FILL IN: repo link]
cd [FILL IN: repo folder name]
pip install jinja2 pytest
```

For the diagram, install Graphviz (for example `sudo apt install graphviz` on Ubuntu, or the Windows installer from graphviz.org) and make sure `dot` is on your PATH.

### 4.2 Simulation (Ubuntu or WSL2)

```bash
sudo apt update
sudo apt install -y mininet frr tcpdump iproute2 traceroute graphviz python3-pip
pip install jinja2 --break-system-packages    # or use a virtual environment
```

Check the tools:

```bash
sudo mn --version
vtysh -v
tc -V
```

If `tc` cannot load netem (common on WSL2), see [Troubleshooting](#9-troubleshooting).

---

## 5. Run the planner

Run all commands from the repository root.

```bash
# (Re)create the three organization input files
python make_orgs.py

# Allocate, check, generate configs and metrics for all three organizations
python -m planner.cli configs_input/org_s.json configs_input/org_m.json configs_input/org_l.json --out output

# Optional: only allocate and compute metrics, no config files
python -m planner.cli configs_input/org_s.json --out output --no-configs

# Topology diagram for Org-S (needs Graphviz)
python make_diagram.py output/org_s/topology_plan.json output/org_s/diagram

# Unit tests
python -m pytest -q
```

### Input format (`configs_input/*.json`)

| Field | Meaning |
|---|---|
| `name` | Organization name |
| `ipv4_block` | IPv4 block to allocate from |
| `ipv6_block` | IPv6 /48 |
| `growth` | Growth factor (0.2 means 20%) |
| `sites` | Sites, each with a name and a router |
| `subnets` | LAN: `{name, type: "lan", site, hosts}`. Router link: `{name, type: "p2p", between: [Ra, Rb]}` |

### Rules the planner follows

- LAN size = `ceil(hosts x (1 + growth)) + 2`, and the smallest prefix that fits is used. Router-to-router links are always /30 (IPv6 /64) with no growth.
- IPv4 allocation is **largest-first** inside the block.
- IPv6: LANs get `1, 2, 3, ...` and links get `f000, f001, ...` (nibble-aligned /64s).
- Utilization = required addresses / allocated addresses. Required = hosts x (1 + growth) for LANs, 2 per link.
- The FLSM baseline gives every subnet the largest prefix. If that does not fit in the block, it is reported as `DOES NOT FIT`.
- Routers use the first usable address of each LAN and hosts use the second.
- Summarized routes replace remote prefixes that share a next hop with one covering supernet. Longest-prefix match keeps the more specific and connected routes safe.

### Output per organization (`output/<org>/`)

| File | Content |
|---|---|
| `allocation.json`, `allocation.csv` | Subnet allocation table |
| `metrics.json` | Utilization, waste, FLSM comparison, route counts, allocation time |
| `R1.conf`, `R2.conf`, ... | FRR configs with specific static routes |
| `R1_summary.conf`, ... | FRR configs with summarized routes |
| `topology_plan.json` | Every interface IP and gateway |
| `ping_matrix.sh` | Ping script for the Mininet CLI |
| `diagram.png`, `.svg`, `.dot` | Topology diagram (Org-S) |

Org-M (4 routers) and Org-L (8 routers) are evaluated by the tool only. Org-S is also deployed and tested in Mininet.

---

## 6. Run the simulation (Ubuntu or WSL2)

Run these from the repository root. The scripts in `simulation/` import each other, so keep them in the same folder.

### 6.1 Start the FRR lab with the generated configs

```bash
# Specific static routes: builds the lab, loads configs, prints routing tables and checks reachability
sudo python3 simulation/topo_frr.py --dir output/org_s

# Summarized routes
sudo python3 simulation/topo_frr.py --dir output/org_s --variant summary

# Open the Mininet prompt at the end
sudo python3 simulation/topo_frr.py --dir output/org_s --cli
```

A plain Linux-router version without FRR is also available:

```bash
sudo python3 simulation/topo.py --dir output/org_s
sudo python3 simulation/topo.py --dir output/org_s --variant summary
```

### 6.2 Commands at the `mininet>` prompt

```
mininet> source output/org_s/ping_matrix.sh                 # IPv4 + IPv6 ping matrix, 20 pings each
mininet> R1 vtysh -N R1 -c 'show ip route'                  # routing table on R1 (also R2, R3)
mininet> R1 vtysh -N R1 -c 'show ipv6 route'
mininet> PC1 traceroute -n 192.168.1.98                     # IPv4 traceroute PC1 -> PC3
mininet> PC1 traceroute6 -n 2001:db8:1:3::2                 # IPv6 traceroute PC1 -> PC3
mininet> exit
```

### 6.3 Impairment experiments (3 conditions x 3 runs)

```bash
sudo python3 simulation/experiments.py --quick     # short trial: 1 run, 5 pings
sudo python3 simulation/experiments.py             # full: 3 runs, 20 pings per target
```

| Condition | One-way delay | One-way loss | Expected RTT per impaired link | Expected loss per impaired link |
|---|---|---|---|---|
| C1 | 0 ms | 0% | 0 ms | 0% |
| C2 | 25 ms | 1% | 50 ms | about 2% |
| C3 | 75 ms | 2.5% | 150 ms | about 5% |

Impairments are applied on both ends of Link-A and Link-B, and `tc tbf` limits them to 10 Mbit/s in all three conditions. Results are written to `output/results/experiments/` (`summary.txt`, `summary.csv`, `per_run.csv`, `raw_pings.csv`, `tc_C1.txt`, `tc_C2.txt`, `tc_C3.txt`). The `--quick` run writes to `output/results/experiments_quick/`.

### 6.4 Packet captures

```bash
sudo python3 simulation/capture.py
```

This writes five `.pcapng` files (and a `.txt` note for each) to `output/captures/`.

If any run crashes or you interrupt it, clean up before the next run:

```bash
sudo mn -c
```

---

## 7. Results

All numbers below are copied from `output/org_*/metrics.json` and `output/results/experiments/summary.txt`.

### 7.1 VLSM vs fixed-length subnetting

| Organization | Subnets | Required | VLSM allocated | VLSM utilization | FLSM allocated | FLSM utilization | FLSM fits? | Allocation time |
|---|---|---|---|---|---|---|---|---|
| Org-S (3 sites) | 5 | 100 | 120 | 83.3% | 320 | 31.2% | No (64 addresses short) | 0.112 ms |
| Org-M (4 sites) | 15 | 336 | 436 | 77.1% | 1920 | 17.5% | No (896 addresses short) | 0.265 ms |
| Org-L (8 sites) | 40 | 2024 | 2828 | 71.6% | 10240 | 19.8% | Yes | 2.085 ms |

### 7.2 Route summarization (Org-S, IPv4)

| Router | Routes before | Routes after |
|---|---|---|
| R1 | 2 | 2 |
| R2 | 3 | 1 |
| R3 | 3 | 1 |
| Outside router | 5 | 1 (192.168.1.0/25) |

R1 keeps its 2 specific routes because they use different next hops. For Org-L, a branch router goes from 35 routes to 1.

### 7.3 Network experiments (Org-S, mean +/- standard deviation over 3 runs, 20 pings per target)

Reachability was 100% in every condition for both IPv4 and IPv6.

| Condition | Links crossed | IPv4 loss % | IPv4 RTT (ms) | IPv6 loss % | IPv6 RTT (ms) |
|---|---|---|---|---|---|
| C1 | 0 | 0.00 +/- 0.00 | 0.09 +/- 0.06 | 0.00 +/- 0.00 | 0.07 +/- 0.01 |
| C1 | 1 | 0.00 +/- 0.00 | 0.28 +/- 0.35 | 0.00 +/- 0.00 | 0.08 +/- 0.01 |
| C1 | 2 | 0.00 +/- 0.00 | 0.11 +/- 0.04 | 0.00 +/- 0.00 | 0.10 +/- 0.01 |
| C2 | 0 | 0.00 +/- 0.00 | 0.06 +/- 0.01 | 0.00 +/- 0.00 | 0.07 +/- 0.01 |
| C2 | 1 | 1.67 +/- 0.90 | 50.53 +/- 0.06 | 2.14 +/- 0.62 | 50.54 +/- 0.05 |
| C2 | 2 | 4.17 +/- 1.44 | 100.95 +/- 0.06 | 3.06 +/- 1.27 | 100.99 +/- 0.14 |
| C3 | 0 | 0.00 +/- 0.00 | 0.06 +/- 0.00 | 0.00 +/- 0.00 | 0.07 +/- 0.01 |
| C3 | 1 | 4.29 +/- 1.79 | 150.56 +/- 0.13 | 3.81 +/- 0.74 | 150.56 +/- 0.02 |
| C3 | 2 | 11.11 +/- 1.73 | 301.04 +/- 0.33 | 10.00 +/- 0.83 | 301.16 +/- 0.26 |

Round-trip time follows the configured delay almost exactly and doubles on paths that cross both impaired links. Measured loss is close to the expected values but varies from run to run, because each run sends only 20 pings per target.

---

## 8. Evidence

### 8.1 Packet captures

| # | Capture file | Captured on | Shows | Annotated screenshot |
|---|---|---|---|---|
| 1 | `output/captures/1_ipv4_ping_arp.pcapng` | R1-eth1 (Link-A) | ARP request/reply, then ICMP echo PC1 to PC2, TTL 63 | `Screenshots/annotated/pcap_1_ipv4_ping_arp.png` |
| 2 | `output/captures/2_ipv6_ping_ndp.pcapng` | R1-eth1 (Link-A) | NDP Neighbor Solicitation/Advertisement, ICMPv6 echo, hop limit 63 | `Screenshots/annotated/pcap_2_ipv6_ping_ndp.png` |
| 3 | `output/captures/3_ipv4_traceroute.pcapng` | PC1-eth0 | UDP probes with rising TTL, ICMP Time Exceeded from R1 and R3, Port Unreachable from PC3 | `Screenshots/annotated/pcap_3_ipv4_traceroute.png` |
| 4 | `output/captures/4_ipv6_traceroute.pcapng` | PC1-eth0 | The same for IPv6 with hop limits | `Screenshots/annotated/pcap_4_ipv6_traceroute.png` |
| 5 | `output/captures/5_ipv4_ping_C2.pcapng` | PC1-eth0 | Ping under condition C2: about 50 ms RTT and lost echo requests | `Screenshots/annotated/pcap_5_ipv4_ping_C2.png` |

To view a capture in Wireshark, open the file and apply the display filter shown in its annotated screenshot (`arp or icmp`, `icmpv6`, `udp or icmp`, `udp or icmpv6`, `icmp`).

### 8.2 Terminal screenshots

The `Screenshots/` folder holds screenshots of the routing tables, ping results and traceroute for the Linux-router lab (`org_s_*`) and the FRR lab (`frr_*`). Text versions are in `output/results/`.

### 8.3 Architecture and addressing plan

See [ARCHITECTURE.md](ARCHITECTURE.md) for the topology, every subnet and interface address, ports, devices and communication flows.

---

## 9. Troubleshooting

| Problem | What to do |
|---|---|
| A run crashed or the lab is in a bad state | `sudo mn -c`, then run the script again |
| `ModuleNotFoundError: mininet` | Run with `sudo python3`, and install Mininet with `sudo apt install mininet` |
| `import topo` or `import experiments` fails | Run from the repository root with the path `simulation/<script>.py`, and keep all scripts in `simulation/` |
| FRR daemon does not start | Check that `/usr/lib/frr/mgmtd`, `zebra` and `staticd` exist (`ls /usr/lib/frr`). Install or upgrade `frr` if `mgmtd` is missing |
| `tc: RTNETLINK answers: No such file or directory` or netem not found | The kernel has no netem module. On WSL2, try `sudo modprobe sch_netem`. If that fails, use an Ubuntu VM instead of WSL2 |
| Leftover FRR processes | `sudo pkill -f /usr/lib/frr` then `sudo mn -c` |
| `make_diagram.py` cannot find `dot` | Install Graphviz and add it to PATH |
| Ping loss is slightly different from the table | Normal: each run sends only 20 pings per target, so loss varies between runs |

---

## 10. Reproducing the submitted results

1. Install the requirements (section 4).
2. `python make_orgs.py`
3. `python -m planner.cli configs_input/org_s.json configs_input/org_m.json configs_input/org_l.json --out output`
4. `python -m pytest -q`
5. `sudo python3 simulation/topo_frr.py --dir output/org_s` and `sudo python3 simulation/topo_frr.py --dir output/org_s --variant summary`
6. `sudo python3 simulation/experiments.py`
7. `sudo python3 simulation/capture.py`
8. Open the `.pcapng` files in Wireshark.

Allocation results are deterministic and will match section 7.1 exactly except for the allocation time, which depends on the machine. Network results (loss) vary slightly between runs.

---

## 11. Submission checklist

| Item | File or location |
|---|---|
| Project proposal (PDF) | `Project_Proposal.pdf` |
| Architecture diagram and addressing plan (.md) | `ARCHITECTURE.md` |
| Packet captures and annotated screenshots | `output/captures/`, `Screenshots/annotated/` |
| Experimental evaluation (3 conditions x 3 runs) | `output/results/experiments/` and the technical report |
| Technical report and README | `Technical_Report.pdf`, `README.md` |
| AI-use disclosure | `AI_DISCLOSURE.md` |
| Working proof of concept | Sections 5 and 6, demonstrated live |

---

## 12. AI-use disclosure

See [AI_DISCLOSURE.md](AI_DISCLOSURE.md).

## 13. References

1. J. F. Kurose and K. W. Ross, *Computer Networking: A Top-Down Approach*, 8th ed. Pearson, 2021.
2. V. Fuller and T. Li, "Classless Inter-domain Routing (CIDR)," RFC 4632, IETF, 2006.
3. R. Hinden and S. Deering, "IP Version 6 Addressing Architecture," RFC 4291, IETF, 2006.
4. FRRouting Project, "FRRouting Documentation," https://docs.frrouting.org/
5. Mininet Project, "Mininet Overview and Documentation," http://mininet.org/
6. Linux man pages, `tc-netem(8)` and `tc-tbf(8)`.
7. Python Software Foundation, `ipaddress` module documentation.
