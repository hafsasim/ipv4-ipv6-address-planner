# Project 16 - IPv4/IPv6 Address Planner: VLSM Allocation with Simulator-Verified Configurations

CS3001 Computer Networks (Fall 2026). A Python tool that allocates IPv4 VLSM and IPv6 /64 subnets for an
organization, validates them (zero overlap), analyses route summarization, and generates FRRouting (FRR)
configs that are then loaded and verified in a Mininet lab with `tc netem` impairments.

## Deliverables in this repository

| File / folder | Content |
|---|---|
| `Technical_Report.pdf` | 5-page technical report |
| `CN_Proposal.pdf` | Project proposal |
| `ARCHITECTURE.md` | Architecture diagram and addressing plan (Org-S) |
| `planner/` | Allocator, summarizer, metrics, topology, FRR config generator (Jinja2) |
| `simulation/` | Mininet + FRR lab (`topo_frr.py`), experiments (`experiments.py`), capture script |
| `output/` | Generated plans, configs, results (`output/results/experiments/` = 3-run C1/C2/C3 data) |
| `captures/` | Wireshark/tshark `.pcapng` evidence |
| `Screenshots/` | CLI and Wireshark screenshots |
| `tests/` | 18 unit/integration tests |

## Prerequisites
* Ubuntu 22.04 / 24.04 or WSL2 (Ubuntu) for the simulation part. The planner alone runs on any OS.
* Python 3.9+, `pip install jinja2 pytest`
* Graphviz (`dot`) for the diagram: `sudo apt install -y graphviz`
* Simulation only: `sudo apt install -y mininet frr traceroute iperf3 tshark`

## 1. Run the planner
```bash
python make_orgs.py                  # (re)writes configs_input/org_s|m|l.json
python -m planner.cli configs_input/org_s.json configs_input/org_m.json configs_input/org_l.json --out output
python make_diagram.py output/org_s/topology_plan.json output/org_s/diagram
python -m pytest -q                  # 18 tests
```

## 2. Run the FRR + Mininet lab (Org-S)
Run from the repository root with sudo. If a run crashes, clean up with `sudo mn -c`.
```bash
sudo python3 simulation/topo_frr.py --dir output/org_s                      # specific static routes
sudo python3 simulation/topo_frr.py --dir output/org_s --variant summary    # summarized routes
sudo python3 simulation/topo_frr.py --dir output/org_s --cli                # leave the Mininet prompt open
```
Results are saved to `output/results/frr_check_Org-S_<variant>.txt` (54 reachability checks, FRR routing tables, traceroute).
Inside the CLI: `R1 vtysh -N R1 -c 'show ip route'`.

## 3. Experiments (C1 / C2 / C3, 3 runs x 20 pings)
```bash
sudo python3 simulation/experiments.py            # full run -> output/results/experiments/
sudo python3 simulation/experiments.py --quick    # short trial (1 run, 5 pings); writes to a separate folder, not used in the report
```
| Condition | One-way delay | One-way loss | Rate |
|---|---|---|---|
| C1 | 0 ms | 0 % | 10 Mbit/s |
| C2 | 25 ms | 1 % | 10 Mbit/s |
| C3 | 75 ms | 2.5 % | 10 Mbit/s |

## 4. Packet captures
```bash
mkdir -p captures
sudo python3 simulation/topo_frr.py --dir output/org_s --cli
mininet> source simulation/capture_evidence.mn
```
Creates six files in `captures/`:

| File | Interface | Content |
|---|---|---|
| `icmp_v4.pcapng` | R1-eth1 | IPv4 ping PC1 to PC2 (10 echoes) |
| `icmp_v6_ndp.pcapng` | R2-eth0 | ICMPv6 echo plus Neighbor Solicitation/Advertisement |
| `traceroute_v4.pcapng` | R1-eth0 | UDP probes, Time Exceeded, Port Unreachable |
| `arp_resolution.pcapng` | R1-eth0 | ARP request and reply on LAN-HQ |
| `impairment_c2.pcapng` | R1-eth0 | 20 pings under condition C2 |
| `impairment_c2_loss.pcapng` | R1-eth0 | 200 pings under condition C2 (loss figure) |

Screenshots of these files are in `Screenshots/` (`pcap_*.png`).

Check the results afterwards (new terminal, repo root): `bash simulation/verify_captures.sh`.

## Input format (configs_input/*.json)
`name`, `ipv4_block`, `ipv6_block` (/48), `growth` (0.2 = 20%), `sites` (name + router),
`subnets`: LAN = `{name, type:"lan", site, hosts}`; router link = `{name, type:"p2p", between:[Ra, Rb]}`.

## Rules
* LAN size = ceil(hosts x (1+growth)) + 2 -> smallest prefix that fits. Router links: always /30 (IPv6 /64), no growth.
* Allocation is largest-first inside the block. IPv6: LANs 1, 2, 3 ...; links f000, f001 ... (nibble-aligned /64s).
* required = hosts x (1+growth) + 2 per link; allocated = subnet sizes; utilization = required / allocated.
* Fixed-length baseline (FLSM): every subnet gets the largest prefix; if it exceeds the block it is reported "DOES NOT FIT".
* Routers use the first usable address of each LAN; hosts (PC1, PC2 ...) use the second.
* Summarized routes: remote prefixes with the same next hop are replaced by one covering supernet
  (safe because longest-prefix match keeps more specific / connected routes).

## Key results
| Organization | VLSM utilization | FLSM utilization |
|---|---|---|
| Org-S | 83.3 % | 31.2 % (does not fit /24) |
| Org-M | 77.1 % | 17.5 % (does not fit) |
| Org-L | 71.6 % | 19.8 % |

Org-S route summarization: R2 and R3 go from 3 to 1 route per family. Full tables: `output/results/experiments/summary.txt`.

## Code map
`planner/allocator.py` (allocation) - `planner/generator.py` + `templates/frr.conf.j2` (FRR configs) -
`planner/summarizer.py` (route summarization) - `planner/metrics.py` (baseline, timing) -
`planner/topology.py` (routers, next hops) - `planner/cli.py`.

## AI-use disclosure
AI assistants (Claude) were used for: Jinja2 template boilerplate, `tc netem`
troubleshooting, and structuring the documentation/report. The VLSM allocation logic, FRR verification,
Mininet runs, packet captures and experiments were engineered, run and checked by the author; all numbers in the
report come from files in `output/`. 
