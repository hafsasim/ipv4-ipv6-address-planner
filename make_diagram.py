"""Draws the architecture diagram of an organization from its topology_plan.json (needs graphviz `dot`).
Usage: python make_diagram.py output/org_s/topology_plan.json output/org_s/diagram"""
import json, subprocess, sys

plan = json.load(open(sys.argv[1])); out = sys.argv[2]
g = ['graph G { rankdir=TB; nodesep=0.7; ranksep=1.0; fontname="Helvetica";',
     'labelloc=t; fontsize=18; label="%s - routed topology, static routing, IPv4 + IPv6\\nImpairments (tc netem/tbf) on the router-to-router links";' % plan["organization"],
     'node [fontname="Helvetica", fontsize=11]; edge [fontname="Helvetica", fontsize=10];']
for r in plan["routers"]:
    lab = "\\n".join([f"<B>{r}</B>"] and [r] + [f'{i["interface"]}: {i["ipv4"]}' for i in plan["routers"][r]])
    g.append(f'"{r}" [shape=box, style="filled,rounded", fillcolor="#cfe2ff", label="{lab}"];')
for h in plan["hosts"]:
    g.append(f'"{h["name"]}" [shape=box, style=filled, fillcolor="#d9f2d9", label="{h["name"]}\\n{h["ipv4"]}\\n{h["ipv6"]}\\ngw {h["gateway4"]}"];')
    g.append(f'"{h["name"]}" -- "{h["router"]}" [label="{h["lan"]}", color="#2e7d32"];')
for l in plan["links"]:
    a, b = l["routers"]
    g.append(f'"{a}" -- "{b}" [label="{l["name"]}\\n{l["ipv4"]}\\n{l["ipv6"]}", penwidth=2.5, color="#c62828"];')
g.append("}")
open(out + ".dot", "w").write("\n".join(g))
for fmt in ("png", "svg"):
    subprocess.run(["dot", f"-T{fmt}", out + ".dot", "-o", f"{out}.{fmt}"], check=True)
print("wrote", out + ".png / .svg")
