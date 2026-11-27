"""F1-F3: IPv4 VLSM allocation, IPv6 /64 allocation, overlap / capacity checks."""
import ipaddress
import json
import math
from dataclasses import dataclass, field


class AllocationError(Exception):
    """Raised for overlaps, bad input or insufficient address space."""


@dataclass
class Subnet:
    name: str
    kind: str                      # "lan" or "p2p"
    hosts: int                     # hosts asked for (2 for p2p)
    required: int = 0              # addresses needed, growth applied, without +2
    needed: int = 0                # addresses needed incl. network + broadcast
    prefixlen: int = 0
    v4: ipaddress.IPv4Network = None
    v6: ipaddress.IPv6Network = None
    site: str = ""                 # LAN: site name
    router: str = ""               # LAN: owning router
    between: tuple = ()            # p2p: (router_a, router_b)


def size_subnet(hosts, growth, kind="lan"):
    """Return (required, needed, prefixlen). p2p links are always /30 with no growth."""
    if kind == "p2p":
        return 2, 4, 30
    if hosts < 1:
        raise AllocationError("hosts must be >= 1")
    required = math.ceil(hosts * (1 + growth))
    needed = required + 2                      # network + broadcast
    host_bits = max(2, math.ceil(math.log2(needed)))
    return required, needed, 32 - host_bits


def load_org(path_or_dict):
    org = path_or_dict if isinstance(path_or_dict, dict) else json.load(open(path_or_dict))
    for key in ("name", "ipv4_block", "ipv6_block", "growth", "sites", "subnets"):
        if key not in org:
            raise AllocationError(f"input missing field: {key}")
    return org


def build_subnets(org):
    growth = org["growth"]
    site_router = {s["name"]: s["router"] for s in org["sites"]}
    out = []
    for s in org["subnets"]:
        kind = s.get("type", "lan")
        if kind == "p2p":
            req, need, plen = size_subnet(2, growth, "p2p")
            out.append(Subnet(s["name"], kind, 2, req, need, plen, between=tuple(s["between"])))
        else:
            req, need, plen = size_subnet(s["hosts"], growth)
            out.append(Subnet(s["name"], kind, s["hosts"], req, need, plen,
                              site=s["site"], router=site_router[s["site"]]))
    return out


def check_overlaps(subnets):
    """Raise AllocationError if any two IPv4 or IPv6 prefixes overlap."""
    for i, a in enumerate(subnets):
        for b in subnets[i + 1:]:
            if a.v4 and b.v4 and a.v4.overlaps(b.v4):
                raise AllocationError(f"IPv4 overlap: {a.name} {a.v4} <-> {b.name} {b.v4}")
            if a.v6 and b.v6 and a.v6.overlaps(b.v6):
                raise AllocationError(f"IPv6 overlap: {a.name} {a.v6} <-> {b.name} {b.v6}")


def allocate_ipv4(subnets, block):
    """Largest-first VLSM inside block. Stable for equal sizes (input order kept)."""
    block = ipaddress.IPv4Network(block)
    total_needed = sum(2 ** (32 - s.prefixlen) for s in subnets)
    if total_needed > block.num_addresses:
        raise AllocationError(
            f"insufficient space: need {total_needed} addresses, {block} has {block.num_addresses}")
    cursor = int(block.network_address)
    end = int(block.broadcast_address)
    for s in sorted(subnets, key=lambda x: x.prefixlen):     # smaller prefixlen = larger subnet
        size = 2 ** (32 - s.prefixlen)
        if cursor % size:                                    # keep prefix boundary aligned
            cursor += size - cursor % size
        if cursor + size - 1 > end:
            raise AllocationError(f"insufficient space for {s.name} (/{s.prefixlen}) in {block}")
        s.v4 = ipaddress.IPv4Network((cursor, s.prefixlen))
        cursor += size


def allocate_ipv6(subnets, block):
    """Nibble-aligned /64s from a /48: LANs 0001, 0002 ... ; p2p links f000, f001 ..."""
    block = ipaddress.IPv6Network(block)
    if block.prefixlen > 48:
        raise AllocationError("IPv6 block must be /48 or larger")
    lan_id, link_id = 1, 0xF000
    for s in subnets:                                        # input order = stable numbering
        if s.kind == "p2p":
            sid, link_id = link_id, link_id + 1
        else:
            sid, lan_id = lan_id, lan_id + 1
            if sid >= 0xF000:
                raise AllocationError("too many LAN subnets for the /48 plan")
        s.v6 = ipaddress.IPv6Network((int(block.network_address) + (sid << 64), 64))


def plan(org):
    """Full allocation for one organization. Returns list of Subnet in input order."""
    org = load_org(org)
    subnets = build_subnets(org)
    allocate_ipv4(subnets, org["ipv4_block"])
    allocate_ipv6(subnets, org["ipv6_block"])
    check_overlaps(subnets)
    return subnets


def allocation_dict(org, subnets):
    return {
        "organization": org["name"], "ipv4_block": org["ipv4_block"], "ipv6_block": org["ipv6_block"],
        "growth": org["growth"],
        "subnets": [{"name": s.name, "type": s.kind, "hosts": s.hosts, "required": s.required,
                     "prefixlen": s.prefixlen, "ipv4": str(s.v4), "ipv6": str(s.v6),
                     "router": s.router, "between": list(s.between)} for s in subnets]}
