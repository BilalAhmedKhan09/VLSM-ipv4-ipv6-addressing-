# Automated IPv4/IPv6 Address Planner: Dynamic VLSM Allocation with Simulator-Verified Configurations (Project 16)

A deterministic Python-based IPv4 Variable-Length Subnet Masking (VLSM) and nibble-aligned IPv6 `/64` allocation engine paired with Jinja2 router configuration generation and automated Containerlab (FRRouting) verification.

## Repository Structure

```text
member2/
├── VLSM.py                     # Member 1: Core IPv4 VLSM & IPv6 /64 allocation engine + efficiency metrics
├── vlsm_plan.json              # Generated JSON addressing plan (0% and 20% growth variants)
├── generate_configs.py         # Member 2: Jinja2 configuration & Containerlab topology generator
├── topology.json               # Logical 2-router, 4-subnet enterprise topology definition
├── run_lab.sh                  # End-to-end deployment, routing mode switcher, and ping matrix runner
├── ping_matrix.py              # Automated full-mesh IPv4/IPv6 ICMP reachability validator
├── templates/                  # Jinja2 templates for FRRouting, Cisco IOS, and Containerlab YAML
│   ├── clab.yml.j2
│   ├── daemons.j2
│   ├── frr_router.cfg.j2
│   └── ios_router.cfg.j2
├── evidence-ospf/              # Reachability matrix and route count logs for OSPFv2/OSPFv3
├── evidence-static-summary/    # Reachability matrix and route count logs for summarized static routing
└── member3_artifacts/          # Member 3: Packet captures (.pcapng), decoded traces, routing tables, & tc netem logs
    ├── wan_trace_ospf.pcapng
    ├── pcap_decoded.txt
    ├── netem_results.txt
    ├── r1_routes_ospf.txt
    ├── r1_ipv6_routes_ospf.txt
    ├── r2_routes_ospf.txt
    └── r2_routes_summary.txt
```

## Prerequisites

- **OS:** Linux (Ubuntu 22.04+ / WSL2 Ubuntu on Windows 10/11)
- **Runtime & Tools:** Python 3.10+, `python3-jinja2`, Docker Engine, Containerlab (`v0.83.0+`), `tcpdump`, `iproute2` (`tc netem`)
- **Container Images (auto-pulled by `run_lab.sh`):**
  - `quay.io/frrouting/frr:10.2.1`
  - `ghcr.io/hellt/network-multitool`

## Step-by-Step Reproduction Guide

### 1. Calculate VLSM & IPv6 Addressing Plan
Run `VLSM.py` to generate a subnet allocation plan and utilization metrics (press Enter at prompts to use the baseline enterprise parameters: `10.100.0.0/20`, `2001:db8:acad::/48`, `20%` growth, `1` WAN link, and default departments):
```bash
python3 VLSM.py
```
To reproduce the exact `0%` growth baseline used in the topology deployment (`example_output/vlsm_plan_growth0.json`), enter `0` when prompted for `Future growth % to reserve`.

### 2. Deploy Topology & Verify Reachability (OSPFv2 / OSPFv3)
Launch the Containerlab topology (`r1`, `r2`, `pc-a`, `pc-b`, `pc-c`), apply generated FRRouting configurations, and run the 42-pair (210-packet) IPv4/IPv6 ICMP reachability matrix:
```bash
bash run_lab.sh ospf
```
Expected result: `End-to-end reachability rate: 100.00%` (`105/105` IPv4, `105/105` IPv6).

### 3. Capture Live Packets on the R1–R2 WAN Link (`eth1`)
With the OSPF lab running, capture live OSPFv2/OSPFv3 Hellos, ARP exchanges, and cross-subnet ICMPv4/ICMPv6 traffic into a `.pcapng` trace:
```bash
mkdir -p member3_artifacts
R1_PID=$(sudo docker inspect -f '{{.State.Pid}}' clab-vlsm-lab-r1)
sudo nsenter -t "$R1_PID" -n tcpdump -i eth1 -w member3_artifacts/wan_trace_ospf.pcapng -c 35 &
sleep 2
sudo docker exec clab-vlsm-lab-pc-a ping -c 5 10.100.0.194
sudo docker exec clab-vlsm-lab-pc-a ping6 -c 5 2001:db8:acad:3::2
wait
tcpdump -nn -vvv -r member3_artifacts/wan_trace_ospf.pcapng > member3_artifacts/pcap_decoded.txt
```

### 4. Execute `tc netem` Link Impairment Benchmarks
Subject the `r1:eth1` WAN interface to three controlled latency/loss profiles (`0ms / 0%`, `50ms / 2%`, `100ms / 5%`), running 3 trials of 100 ICMP packets per condition:
```bash
R1_PID=$(sudo docker inspect -f '{{.State.Pid}}' clab-vlsm-lab-r1)
for COND in "0ms:0%" "50ms:2%" "100ms:5%"; do
  DELAY="${COND%%:*}"
  LOSS="${COND##*:}"
  sudo nsenter -t "$R1_PID" -n tc qdisc del dev eth1 root 2>/dev/null || true
  [ "$DELAY" != "0ms" ] || [ "$LOSS" != "0%" ] && \
    sudo nsenter -t "$R1_PID" -n tc qdisc add dev eth1 root netem delay "$DELAY" loss "$LOSS"
  for RUN in 1 2 3; do
    sudo docker exec clab-vlsm-lab-pc-a ping -c 100 -i 0.02 10.100.0.194 | tail -n 3
  done
done
sudo nsenter -t "$R1_PID" -n tc qdisc del dev eth1 root 2>/dev/null || true
```

### 5. Compare Summarized Routing & Tear Down Lab
Deploy the CIDR-summarized static routing variant to audit routing table compression, then destroy the virtual lab:
```bash
bash run_lab.sh static-summary
sudo docker exec clab-vlsm-lab-r2 vtysh -c "show ip route"
bash run_lab.sh destroy
```