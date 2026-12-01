# AI Use Disclosure Statement

**Project:** Automated IPv4/IPv6 Address Planner: Dynamic VLSM Allocation with Simulator-Verified Configurations (Project 16)

In accordance with academic integrity and course transparency policies, this document discloses how generative AI tools were utilized during the development, testing, and documentation of this project.

## Summary of AI Assistance

| Project Phase | Human Contribution | AI Assistance & Verification |
| :--- | :--- | :--- |
| **Algorithm & Core Logic (`VLSM.py`)** | Designed the largest-first VLSM sorting algorithm, IPv6 `/64` nibble-alignment math, overlap validation logic, and utilization formulas. | Assisted with Python `ipaddress` API syntax formatting and CLI table alignment; all subnet calculations were verified manually and against unit test cases. |
| **Configuration Templates & Lab Automation** | Architected the 2-router, 4-subnet enterprise topology (`topology.json`), FRRouting daemon requirements, and multi-mode routing architecture (`ospf`, `static`, `static-summary`). | Assisted in structuring Jinja2 loops (`frr_router.cfg.j2`, `ios_router.cfg.j2`, `clab.yml.j2`) and bash error handling in `run_lab.sh`. All generated configurations were validated in live Containerlab instances. |
| **Testing, Benchmarking & Packet Analysis** | Executed all live Containerlab deployments on WSL2 Ubuntu, performed `nsenter`/`tcpdump` packet captures (`wan_trace_ospf.pcapng`), ran `tc netem` link impairment trials, and inspected router FIB tables (`vtysh`). | Assisted in drafting shell automation loops for running the 9-trial `tc netem` benchmark and formatting raw terminal outputs into structured Markdown tables. |
| **Documentation & Technical Reporting** | Defined project scope, experimental methodology, and analytical conclusions based on empirical lab artifacts. | Assisted in editing prose, structuring the `README.md`, and organizing raw experimental measurements into the final technical report. All numerical values, IP prefixes, TTL/Hop Limit observations, and latency metrics are taken directly from authentic lab execution logs. |