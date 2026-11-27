"""Utilization / waste for VLSM and the fixed-length (FLSM) baseline, plus allocation timing."""
import ipaddress
import time

from . import allocator


def vlsm_metrics(subnets):
    required = sum(s.required for s in subnets)
    allocated = sum(s.v4.num_addresses for s in subnets)
    return dict(required=required, allocated=allocated, wasted=allocated - required,
                utilization=round(100 * required / allocated, 1), fits=True)


def flsm_metrics(org, subnets):
    """Every subnet gets the prefix of the largest requirement. May not fit the block."""
    plen = min(s.prefixlen for s in subnets)
    size = 2 ** (32 - plen)
    allocated = size * len(subnets)
    required = sum(s.required for s in subnets)
    block = ipaddress.IPv4Network(org["ipv4_block"]).num_addresses
    fits = allocated <= block
    return dict(prefixlen=plen, required=required, allocated=allocated, wasted=allocated - required,
                utilization=round(100 * required / allocated, 1), fits=fits,
                block_size=block, shortfall=0 if fits else allocated - block)


def time_allocation(org, repeats=200):
    t0 = time.perf_counter()
    for _ in range(repeats):
        allocator.plan(org)
    return round((time.perf_counter() - t0) / repeats * 1000, 3)   # ms per allocation
