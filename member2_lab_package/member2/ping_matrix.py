#!/usr/bin/env python3
"""
Member 2 - automated reachability matrix + evidence collection (Containerlab / FRR).
Run AFTER `sudo containerlab deploy -t out/vlsm-lab.clab.yml`.

  python3 ping_matrix.py --hosts out/hosts.json --count 5
Outputs: evidence/ping_matrix.csv, evidence/summary.txt, evidence/<router>_*.txt
"""
import argparse
import csv
import json
import re
import subprocess
import time
from pathlib import Path


def dexec(lab, node, cmd, timeout=60):
    full = ["docker", "exec", f"clab-{lab}-{node}"] + cmd
    p = subprocess.run(full, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout + p.stderr


def vtysh(lab, node, command):
    return dexec(lab, node, ["vtysh", "-c", command])[1]


def wait_for_ospf(lab, routers, limit):
    """Poll until every router reports an OSPFv2 and OSPFv3 neighbor in state Full."""
    start = time.time()
    while time.time() - start < limit:
        ok = all("Full" in vtysh(lab, r, "show ip ospf neighbor") and
                 "Full" in vtysh(lab, r, "show ipv6 ospf6 neighbor") for r in routers)
        if ok:
            print(f"OSPF converged after {time.time() - start:.0f}s")
            return True
        time.sleep(3)
    print("WARNING: OSPF neighbors not Full after", limit, "s - continuing anyway "
          "(if configs did not load, try: docker exec clab-%s-r1 vtysh -b)" % lab)
    return False


def ping(lab, src, dst, count, v6):
    cmd = ["ping", "-6" if v6 else "-4", "-c", str(count), "-W", "2", dst]
    _, out = dexec(lab, src, cmd, timeout=count * 3 + 10)
    m = re.search(r"(\d+) packets transmitted, (\d+) (?:packets )?received", out)
    sent, rcv = (int(m.group(1)), int(m.group(2))) if m else (count, 0)
    return sent, rcv


def count_routes(text):
    n = 0
    for line in text.splitlines():
        m = re.match(r"^([A-Z][>*A-Z]*)\s+(\S+/\d+)\s", line)
        # only FIB-installed routes (code contains '*'); skip link-local fe80::/64
        if m and "*" in m.group(1) and not m.group(2).lower().startswith("fe80"):
            n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hosts", default="out/hosts.json")
    ap.add_argument("--count", type=int, default=5)
    ap.add_argument("--wait", type=int, default=90, help="max seconds to wait for OSPF")
    ap.add_argument("--evidence", default="evidence")
    a = ap.parse_args()

    meta = json.load(open(a.hosts))
    lab, hosts, routers = meta["lab"], meta["hosts"], meta["routers"]
    rnodes = [r["node"] for r in routers]
    ev = Path(a.evidence)
    ev.mkdir(parents=True, exist_ok=True)

    if meta["routing"] == "ospf":
        wait_for_ospf(lab, rnodes, a.wait)

    rows = []
    for fam, v6 in (("IPv4", False), ("IPv6", True)):
        key = "ipv6" if v6 else "ipv4"
        for h in hosts:
            targets = [(o["node"], o[key]) for o in hosts if o["node"] != h["node"]]
            for r in routers:
                targets += [(r["node"], ip) for ip in r["addrs6" if v6 else "addrs4"]]
            for tname, tip in targets:
                sent, rcv = ping(lab, h["node"], tip, a.count, v6)
                rows.append([fam, h["node"], tname, tip, sent, rcv, "PASS" if rcv == sent else "FAIL"])
                print(f"{fam} {h['node']:>5} -> {tname:>5} {tip:<26} {rcv}/{sent}")

    with open(ev / "ping_matrix.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["family", "src", "dst", "dst_ip", "sent", "received", "result"])
        w.writerows(rows)

    sent_t, rcv_t = sum(r[4] for r in rows), sum(r[5] for r in rows)
    lines = [f"Routing mode: {meta['routing']}", f"Tests: {len(rows)} (x{a.count} ICMP each)",
             f"Packets sent/received: {sent_t}/{rcv_t}",
             f"End-to-end reachability rate: {100 * rcv_t / sent_t:.2f}%"]
    for fam in ("IPv4", "IPv6"):
        fr = [r for r in rows if r[0] == fam]
        lines.append(f"  {fam}: {sum(r[5] for r in fr)}/{sum(r[4] for r in fr)} "
                     f"({sum(r[6] == 'PASS' for r in fr)}/{len(fr)} pairs passed)")

    for rn in rnodes:   # evidence + route-table sizes
        r4, r6 = vtysh(lab, rn, "show ip route"), vtysh(lab, rn, "show ipv6 route")
        (ev / f"{rn}_ip_route.txt").write_text(r4)
        (ev / f"{rn}_ipv6_route.txt").write_text(r6)
        (ev / f"{rn}_running_config.txt").write_text(vtysh(lab, rn, "show running-config"))
        if meta["routing"] == "ospf":
            (ev / f"{rn}_ospf_neighbors.txt").write_text(
                vtysh(lab, rn, "show ip ospf neighbor") + vtysh(lab, rn, "show ipv6 ospf6 neighbor"))
        lines.append(f"Route entries on {rn}: IPv4={count_routes(r4)}  IPv6={count_routes(r6)}")

    (ev / "summary.txt").write_text("\n".join(lines) + "\n")
    print("\n" + "\n".join(lines))


if __name__ == "__main__":
    main()
