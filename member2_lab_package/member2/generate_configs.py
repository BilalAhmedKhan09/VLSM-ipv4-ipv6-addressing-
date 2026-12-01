#!/usr/bin/env python3
"""
Member 2 - config generator.
Reads vlsm_plan.json (Member 1's VLSM.py output) + topology.json (which subnet sits on
which router interface) and renders Jinja2 templates into router configs, a Containerlab
topology and a hosts.json file used by ping_matrix.py.

  python3 generate_configs.py --plan vlsm_plan.json --platform frr --routing ospf
  python3 generate_configs.py --plan vlsm_plan.json --platform ios --routing static-summary

routing: ospf | static | static-summary
"""
import argparse
import ipaddress
import json
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

HERE = Path(__file__).resolve().parent


def die(msg):
    sys.exit("ERROR: " + msg)


def supernet_of(nets):
    """Smallest single prefix covering every network in `nets` (route summarization)."""
    sup = nets[0]
    while not all(n.subnet_of(sup) for n in nets):
        sup = sup.supernet()
    return sup


def host_addr(net, index):
    """index-th address inside a network (v4 or v6)."""
    return type(net.network_address)(int(net.network_address) + index)


def build_model(plan, topo, routing):
    subnets = {s["name"]: s for s in plan["subnets"]}
    routers, hosts, links = {}, [], []

    for rname, rdef in topo["routers"].items():
        ifaces = []
        for idef in rdef["interfaces"]:
            if idef["subnet"] not in subnets:
                die(f"topology.json uses subnet '{idef['subnet']}' but the plan only has: "
                    + ", ".join(subnets) + ". Edit topology.json to match Member 1's names.")
            s = subnets[idef["subnet"]]
            v4 = ipaddress.ip_network(s["ipv4_network"])
            v6 = ipaddress.ip_network(s["ipv6_network"])
            a4, a6 = host_addr(v4, idef["host_index"]), host_addr(v6, idef["host_index"])
            if a4 not in v4 or a4 in (v4.network_address, v4.broadcast_address):
                die(f"{rname} {idef['frr']}: {a4} is not a usable host in {v4}")
            ifaces.append({
                "name": idef["frr"], "ios_name": idef["ios"],
                "descr": idef["subnet"] + (" (transit)" if idef.get("transit") else ""),
                "ipv4": str(a4), "prefixlen": v4.prefixlen, "netmask": str(v4.netmask),
                "network": str(v4), "network_addr": str(v4.network_address),
                "wildcard": str(v4.hostmask), "ipv6": str(a6),
                "transit": bool(idef.get("transit")), "v4net": v4, "v6net": v6,
                "peer_host": idef.get("peer_host"),
            })
            if idef.get("peer_host"):
                node = idef["peer_host"].lower()
                hosts.append({
                    "node": node, "ipv4": str(host_addr(v4, 2)), "prefixlen": v4.prefixlen,
                    "gw4": str(a4), "ipv6": str(host_addr(v6, 2)), "gw6": str(a6),
                    "subnet": idef["subnet"],
                })
                links.append((f"{rname.lower()}:{idef['frr']}", f"{node}:eth1"))
        routers[rname] = {"hostname": rname, "router_id": rdef["router_id"],
                          "interfaces": ifaces, "static_v4": [], "static_v6": []}

    # transit link: same subnet on both routers -> one link line
    seen = {}
    for rname, r in routers.items():
        for i in r["interfaces"]:
            if i["transit"]:
                seen.setdefault(i["network"], []).append((rname, i))
    for net, ends in seen.items():
        if len(ends) != 2:
            die(f"transit subnet {net} must be on exactly 2 routers (found {len(ends)}).")
        (ra, ia), (rb, ib) = ends
        links.insert(0, (f"{ra.lower()}:{ia['name']}", f"{rb.lower()}:{ib['name']}"))
        ia["peer_ip4"], ib["peer_ip4"] = ib["ipv4"], ia["ipv4"]
        ia["peer_ip6"], ib["peer_ip6"] = ib["ipv6"], ia["ipv6"]

    # static routes: every plan subnet not directly attached -> via the peer on the transit link
    if routing in ("static", "static-summary"):
        for rname, r in routers.items():
            attached = {str(i["v4net"]) for i in r["interfaces"]}
            transit = next(i for i in r["interfaces"] if i["transit"])
            remote4 = [ipaddress.ip_network(s["ipv4_network"]) for s in plan["subnets"]
                       if s["ipv4_network"] not in attached]
            remote6 = [ipaddress.ip_network(s["ipv6_network"]) for s in plan["subnets"]
                       if s["ipv4_network"] not in attached]
            if routing == "static-summary" and remote4:
                remote4, remote6 = [supernet_of(remote4)], [supernet_of(remote6)]
            r["static_v4"] = [{"dest": str(n), "dest_ios": f"{n.network_address} {n.netmask}",
                               "nexthop": transit["peer_ip4"]} for n in remote4]
            r["static_v6"] = [{"dest": str(n), "nexthop": transit["peer_ip6"]} for n in remote6]
    return routers, hosts, links


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--plan", default="vlsm_plan.json")
    ap.add_argument("--topology", default=str(HERE / "topology.json"))
    ap.add_argument("--platform", choices=["frr", "ios"], default="frr")
    ap.add_argument("--routing", choices=["ospf", "static", "static-summary"], default="ospf")
    ap.add_argument("--out", default="out")
    a = ap.parse_args()

    plan = json.load(open(a.plan))
    topo = json.load(open(a.topology))
    routers, hosts, links = build_model(plan, topo, a.routing)

    env = Environment(loader=FileSystemLoader(HERE / "templates"), undefined=StrictUndefined,
                      trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    tpl = env.get_template("frr_router.cfg.j2" if a.platform == "frr" else "ios_router.cfg.j2")
    for rname, r in routers.items():
        (out / f"router_{rname}.cfg").write_text(tpl.render(r=r, routing=a.routing))

    if a.platform == "frr":
        (out / "daemons").write_text(env.get_template("daemons.j2").render())
        (out / f"{topo['lab_name']}.clab.yml").write_text(env.get_template("clab.yml.j2").render(
            lab=topo["lab_name"], routers=routers, hosts=hosts, links=links,
            frr_image=topo["frr_image"], host_image=topo["host_image"],
            base_v4=plan["base_ipv4"], base_v6=plan["base_ipv6"]))

    meta = {"lab": topo["lab_name"], "routing": a.routing, "platform": a.platform,
            "hosts": [{k: h[k] for k in ("node", "ipv4", "ipv6", "subnet")} for h in hosts],
            "routers": [{"node": rn.lower(),
                         "addrs4": [i["ipv4"] for i in r["interfaces"]],
                         "addrs6": [i["ipv6"] for i in r["interfaces"]]}
                        for rn, r in routers.items()]}
    (out / "hosts.json").write_text(json.dumps(meta, indent=2))
    print(f"Generated {a.platform}/{a.routing} files in {out}/: " + ", ".join(sorted(p.name for p in out.iterdir())))


if __name__ == "__main__":
    main()
