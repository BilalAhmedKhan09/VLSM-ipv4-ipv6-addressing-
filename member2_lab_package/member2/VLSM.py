# This code takes input for Base address or assigns one by default, and takes names of all departments storing them in a list form along with host number.
# Then calcualtes VLSM for each department (largest request first)
# Also produces a json file for implementation within the network

import ipaddress
import os
import json
import math

# Taking input

def ask_number(question, default=None):
    while True:
        hint = " [" + str(default) + "]" if default is not None else ""
        answer = input(question + hint + ": ").strip()
        if answer == "" and default is not None:
            return default
        if answer.isdigit():
            return int(answer)
        print("  Please type a whole number.")


def ask_network(question, default, version):
    while True:
        raw = input(question + " [" + default + "]: ").strip() or default
        try:
            net = ipaddress.ip_network(raw, strict=True)
            if net.version != version:
                print("  Please enter a valid IPv" + str(version) + " network.")
                continue
            return str(net)
        except ValueError as err:
            print("Invalid network (", err, " ).")


def get_input():
    base_v4 = ask_network("Base IPv4 network", "10.100.0.0/20", 4)
    base_v6 = ask_network("Base IPv6 prefix ", "2001:db8:acad::/48", 6)
    growth = ask_number("Future growth % to reserve", 20)
    wan_links = ask_number("Number of point-to-point WAN links", 1)
    print("\nEnter departments. Press Enter on an empty name to finish")
    print("(leave the first one empty to use the proposal's example).")

    departments = []
    while True:
        name = input("Department name: ").strip()
        if name == "":
            break
        hosts = ask_number("  Hosts needed in " + name)
        departments.append((name, hosts))

    # Takes a default list of departments if none entered    
    if not departments:
        departments = [("HQ Engineering LAN", 120),
                       ("HQ Operations LAN", 55),
                       ("Branch Office LAN", 28)]
    return base_v4, base_v6, growth, wan_links, departments


# VLSM allocation for IP v4

def vlsm_ipv4(departments, growth, wan_links, base_v4):
    base = ipaddress.ip_network(base_v4)
    requests = []
    for name, hosts in departments:
        planned = math.ceil(hosts * (1 + growth / 100))   # add growth headroom
        requests.append({"name": name, "hosts": hosts, "planned": planned, "wan": False})

    for i in range(wan_links):
        requests.append({"name": "WAN link " + str(i + 1), "hosts": 2, "planned": 2, "wan": True})

    for r in requests:
        r["host_bits"] = math.ceil(math.log2(r["planned"] + 2))

    requests.sort(key=lambda r: r["host_bits"], reverse=True)
    next_free = int(base.network_address)
    end_of_pool = int(base.broadcast_address) + 1

    for r in requests:
        size = 2 ** r["host_bits"]
        if next_free + size > end_of_pool:
            raise SystemExit("ERROR: ", str(base)," is too small. No further allocation possible.")

        subnet = ipaddress.ip_network((next_free, 32 - r["host_bits"]))
        r["ipv4"] = subnet
        r["gateway"] = None if r["wan"] else subnet.network_address + 1
        next_free += size
    return requests


# IPv6 allocation

def vlsm_ipv6(requests, base_v6):
    base = ipaddress.ip_network(base_v6)
    if base.prefixlen != 48:
        raise SystemExit("ERROR: the IPv6 base prefix must be a /48.")
    if len(requests) > 65535:
        raise SystemExit("ERROR: a /48 only holds 65,535 usable /64 subnets.")
    
    for number, r in enumerate(requests, start=1):
        start = int(base.network_address) + (number << 64)
        r["ipv6"] = ipaddress.ip_network((start, 64))


# Overlap checks

def checkOverlap(requests):
    for i in range(len(requests)):
        for j in range(i + 1, len(requests)):
            a = requests[i]
            b = requests[j]
            if a["ipv4"].overlaps(b["ipv4"]):
                raise SystemExit("ERROR: IPv4 overlap between " + a["name"] + " and " + b["name"])
            if a["ipv6"].overlaps(b["ipv6"]):
                raise SystemExit("ERROR: IPv6 overlap between " + a["name"] + " and " + b["name"])


# Metric Calculation

def calculate_metrics(requests):
    requested = sum(r["hosts"] for r in requests)
    vlsm_slots = sum(r["ipv4"].num_addresses - 2 for r in requests)
    vlsm_wasted = vlsm_slots - requested
    biggest_bits = max(r["host_bits"] for r in requests)
    flsm_slots = len(requests) * (2 ** biggest_bits - 2)
    flsm_wasted = flsm_slots - requested
    return {
        "requested_hosts": requested,
        "vlsm_assigned_slots": vlsm_slots,
        "vlsm_wasted": vlsm_wasted,
        "vlsm_utilization_percent": round(requested / vlsm_slots * 100, 2),
        "flsm_assigned_slots": flsm_slots,
        "flsm_wasted": flsm_wasted,
        "flsm_utilization_percent": round(requested / flsm_slots * 100, 2),
        "wasted_reduction_percent": round((flsm_wasted - vlsm_wasted) / flsm_wasted * 100, 2),
    }


# ---------------------------------------------------------------
# Output: table + JSON
# ---------------------------------------------------------------
def print_table(requests):
    header = (
        "Subnet".ljust(22)
        + "Hosts".rjust(6)
        + "+Growth".rjust(9)
        + "  "
        + "IPv4 Prefix".ljust(18)
        + "Mask".ljust(17)
        + "Usable Range".ljust(30)
        + "Gateway".ljust(15)
        + "IPv6 /64"
    )
    print("\n" + header)
    print("-" * len(header))
    for r in requests:
        net = r["ipv4"]
        usable = str(net.network_address + 1) + " - " + str(net.broadcast_address - 1)
        gateway = str(r["gateway"]) if r["gateway"] else "N/A"
        print(
            r["name"].ljust(22)
            + str(r["hosts"]).rjust(6)
            + str(r["planned"]).rjust(9)
            + "  "
            + str(net).ljust(18)
            + str(net.netmask).ljust(17)
            + usable.ljust(30)
            + gateway.ljust(15)
            + str(r["ipv6"])
        )

def print_metrics(m):
    print("\nMETRICS")
    print("  Requested hosts            :", m["requested_hosts"])
    print("  VLSM  assigned / wasted    :", m["vlsm_assigned_slots"], "/", m["vlsm_wasted"], "  (utilization", str(m["vlsm_utilization_percent"]) + "%)")
    print("  FLSM  assigned / wasted    :", m["flsm_assigned_slots"], "/", m["flsm_wasted"], "  (utilization", str(m["flsm_utilization_percent"]) + "%)")
    print("  Wasted addresses saved     :", str(m["wasted_reduction_percent"]) + "%")


def save_json(requests, metrics, base_v4, base_v6, growth, filename="vlsm_plan.json"):
    subnets = []
    for r in requests:
        net = r["ipv4"]
        subnets.append({
            "name": r["name"],
            "required_hosts": r["hosts"],
            "planned_hosts_with_growth": r["planned"],
            "ipv4_network": str(net),
            "prefix_length": net.prefixlen,
            "subnet_mask": str(net.netmask),
            "first_host": str(net.network_address + 1),
            "last_host": str(net.broadcast_address - 1),
            "broadcast": str(net.broadcast_address),
            "gateway": str(r["gateway"]) if r["gateway"] else None,
            "ipv6_network": str(r["ipv6"]),
        })

    plan = {
        "base_ipv4": base_v4,
        "base_ipv6": base_v6,
        "growth_percent": growth,
        "subnets": subnets,
        "metrics": metrics,
    }
    with open(filename, "w") as f:
        json.dump(plan, f, indent=2)
    print("\nSaved plan to", filename)

    # to accept any 3 custom departments
    path = "topology.json"
    if os.path.exists(path):
        with open(path, "r") as tf:
            topo = json.load(tf)

        new_lans = [s["name"] for s in subnets if not s["name"].lower().startswith("wan")]
        if len(new_lans) == 3:
            topo["routers"]["R1"]["interfaces"][1]["subnet"] = new_lans[0] 
            topo["routers"]["R1"]["interfaces"][2]["subnet"] = new_lans[1]  
            topo["routers"]["R2"]["interfaces"][1]["subnet"] = new_lans[2]  
            with open(path, "w") as tf:
                json.dump(topo, tf, indent=2)
            print("Synced topology.json with:", new_lans)


# MAIN

base_v4, base_v6, growth, wan_links, departments = get_input()
requests = vlsm_ipv4(departments, growth, wan_links, base_v4)
vlsm_ipv6(requests, base_v6)
checkOverlap(requests)
print("\nNo overlaps found.")
metrics = calculate_metrics(requests)
print_table(requests)
print_metrics(metrics)
save_json(requests, metrics, base_v4, base_v6, growth)