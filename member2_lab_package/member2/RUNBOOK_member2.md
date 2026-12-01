# Member 2 runbook - Infrastructure & Simulation Lead

## 0. Agree with Member 1 first
`VLSM.py` defaults to **20 % growth**, which gives different addresses (Engineering = 10.100.0.0/24)
from the proposal table (Engineering = 10.100.0.0/25, i.e. 0 % growth). Decide ONE value and use it
everywhere (proposal table, configs, report). To reproduce the proposal table run VLSM.py with growth 0.
Also: subnet names in vlsm_plan.json must match `topology.json` ("HQ Engineering LAN" etc.).

## 1. Setup (Linux / WSL2 Ubuntu)
    pip install jinja2
    # Docker + Containerlab: https://containerlab.dev/install/
    docker pull quay.io/frrouting/frr:10.2.1
    docker pull ghcr.io/hellt/network-multitool

## 2. Generate
    python3 VLSM.py                      # Member 1's tool -> vlsm_plan.json
    python3 generate_configs.py --plan vlsm_plan.json --platform frr --routing ospf --out out
    # variants:  --routing static | static-summary   (for the route-summarization audit)
    # Packet Tracer text configs:  --platform ios

## 3. Deploy and verify
    cd out && sudo containerlab deploy -t vlsm-lab.clab.yml
    cd .. && python3 ping_matrix.py --hosts out/hosts.json --count 5
    sudo containerlab destroy -t out/vlsm-lab.clab.yml --cleanup     # when done

Manual checks (screenshots for the report):
    docker exec -it clab-vlsm-lab-r1 vtysh -c "show ip ospf neighbor"
    docker exec -it clab-vlsm-lab-r1 vtysh -c "show ip route"
    docker exec -it clab-vlsm-lab-pc-a ping -c 4 10.100.0.194
    docker exec -it clab-vlsm-lab-pc-a traceroute 10.100.0.194

## 4. Route-summarization audit (shared with Member 3's metrics)
Run steps 2-3 three times with `--routing ospf`, `static`, `static-summary` (use a different
--out and --evidence folder each time) and compare "Route entries on R1/R2" in evidence/summary.txt.

## 5. Hand-off to Member 3
Keep the lab running (or give them the out/ folder): they need `clab-vlsm-lab-r1` / `r2` eth1 for
`tc qdisc add dev eth1 root netem delay 50ms loss 2%` and for tcpdump/Wireshark captures.

## Troubleshooting
- Router interfaces have no IP after deploy: `docker exec clab-vlsm-lab-r1 vtysh -b`
- OSPF stuck in Init/ExStart: check `daemons` is mounted (ospfd=yes, ospf6d=yes)
- IPv6 ping fails: confirm `sysctl net.ipv6.conf.all.disable_ipv6` is 0 in the host containers
