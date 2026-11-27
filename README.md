# Project 16 - IPv4/IPv6 Address Planner (Half 1: planning engine)

Python tool that allocates IPv4 VLSM and IPv6 /64 subnets for an organization, checks them,
analyses route summarization, and generates FRRouting configs for the Mininet lab (Half 2).

## Run
    pip install jinja2 pytest            # Python 3.9+
    python make_orgs.py                  # (re)writes configs_input/org_s|m|l.json
    python -m planner.cli configs_input/org_s.json configs_input/org_m.json configs_input/org_l.json --out output
    python make_diagram.py output/org_s/topology_plan.json output/org_s/diagram   # needs graphviz `dot`
    python -m pytest -q                  # 18 tests

## Input format (configs_input/*.json)
`name`, `ipv4_block`, `ipv6_block` (/48), `growth` (0.2 = 20%), `sites` (name + router),
`subnets`: LAN = `{name, type:"lan", site, hosts}`; router link = `{name, type:"p2p", between:[Ra, Rb]}`.

## Rules
- LAN size = ceil(hosts x (1+growth)) + 2 -> smallest prefix that fits. Router links: always /30 (IPv6 /64), no growth.
- Allocation is largest-first inside the block. IPv6: LANs 1, 2, 3 ... ; links f000, f001 ... (nibble-aligned /64s).
- required = hosts x (1+growth) (no +2) + 2 per link; allocated = subnet sizes; utilization = required / allocated.
- Fixed-length baseline (FLSM): every subnet gets the largest prefix; if it exceeds the block it is reported "DOES NOT FIT".
- Routers use the first usable address of each LAN; hosts (PC1, PC2 ...) use the second.
- Summarized routes: remote prefixes with the same next hop are replaced by one covering supernet
  (safe because longest-prefix match keeps more specific / connected routes).

## Output per organization (output/<org>/)
allocation.json/.csv, metrics.json (utilization, waste, route counts, allocation time),
R1.conf R2.conf R3.conf (specific static routes), R1_summary.conf ... (summarized routes),
topology_plan.json (every interface IP, gateways), ping_matrix.sh (Mininet CLI `source`), diagram.png/.svg (Org-S).
Org-M and Org-L produce one config per site router (R1..R4 / R1..R8) but are evaluated by the tool only.

## Hand-off to Half 2 (Member 2)
Load RN.conf into FRR on each Mininet router (interface names are `RN-ethK`, in the order of topology_plan.json),
set host addresses/gateways from topology_plan.json, run `source ping_matrix.sh`; repeat with the *_summary.conf files.

## Code map
planner/allocator.py (F1-F3) - planner/generator.py + templates/frr.conf.j2 (F4) - planner/summarizer.py (F5) -
planner/metrics.py (baseline, timing) - planner/topology.py (routers, next hops) - planner/cli.py.
