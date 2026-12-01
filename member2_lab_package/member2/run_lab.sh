#!/usr/bin/env bash
# One-command setup + run for the Member 2 lab (WSL2 Ubuntu / Ubuntu).
#
#   bash run_lab.sh            # build + deploy + ping test, OSPF routing
#   bash run_lab.sh static     # same, static routes
#   bash run_lab.sh static-summary
#   bash run_lab.sh destroy    # tear the lab down
#
# Safe to re-run: it skips installs that are already done and rebuilds the lab.
set -euo pipefail
cd "$(dirname "$0")"

MODE="${1:-ospf}"
LAB="vlsm-lab"
FRR_IMAGE="quay.io/frrouting/frr:10.2.1"
HOST_IMAGE="ghcr.io/hellt/network-multitool"

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
die() { printf '\n\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" -ne 0 ] || die "Run this as your normal user (not root / not with sudo). It asks for sudo itself."
[ "$(uname -s)" = "Linux" ] || die "This must run inside Linux (WSL2 Ubuntu), not Windows PowerShell."

destroy_lab() {
  sudo containerlab destroy --name "$LAB" --cleanup >/dev/null 2>&1 || true
  for f in out*/"$LAB.clab.yml"; do
    [ -f "$f" ] && sudo containerlab destroy -t "$f" --cleanup >/dev/null 2>&1 || true
  done
}

if [ "$MODE" = "destroy" ]; then
  say "Destroying lab $LAB"
  destroy_lab
  echo "Done."
  exit 0
fi
case "$MODE" in ospf|static|static-summary) ;; *) die "Unknown mode '$MODE' (use: ospf | static | static-summary | destroy)";; esac

OUT="out-$MODE"
EV="evidence-$MODE"

say "1/6  Installing system packages (Docker, Jinja2) if missing"
need_apt=0
command -v docker >/dev/null 2>&1 || need_apt=1
python3 -c "import jinja2" >/dev/null 2>&1 || need_apt=1
command -v curl >/dev/null 2>&1 || need_apt=1
if [ "$need_apt" -eq 1 ]; then
  sudo apt-get update -y
  sudo apt-get install -y docker.io python3-jinja2 curl ca-certificates
else
  echo "already installed"
fi

say "2/6  Making sure the Docker service is running"
if ! sudo docker info >/dev/null 2>&1; then
  sudo service docker start || true
  sleep 5
fi
sudo docker info >/dev/null 2>&1 || die "Docker is not running. Try:  sudo service docker start   then run this script again."

say "3/6  Installing Containerlab if missing"
if ! command -v containerlab >/dev/null 2>&1; then
  bash -c "$(curl -sL https://get.containerlab.dev)"
else
  echo "already installed: $(containerlab version 2>/dev/null | grep -m1 version || echo ok)"
fi
sudo usermod -aG docker "$USER" 2>/dev/null || true
getent group clab_admins >/dev/null 2>&1 && sudo usermod -aG clab_admins "$USER" 2>/dev/null || true

say "4/6  Pulling container images (first time only, a few minutes)"
for img in "$FRR_IMAGE" "$HOST_IMAGE"; do
  if sudo docker image inspect "$img" >/dev/null 2>&1; then
    echo "have $img"
  else
    sudo docker pull "$img"
  fi
done

say "5/6  Generating configs ($MODE) and deploying the lab"
[ -f vlsm_plan.json ] || die "vlsm_plan.json is missing (it should be in this folder)."
python3 generate_configs.py --plan vlsm_plan.json --platform frr --routing "$MODE" --out "$OUT"
destroy_lab
sudo containerlab deploy -t "$OUT/$LAB.clab.yml"

say "6/6  Running the ping matrix (waits for OSPF, then tests every pair)"
set +e
sudo python3 ping_matrix.py --hosts "$OUT/hosts.json" --count 5 --evidence "$EV" | tee "ping_output_$MODE.txt"
rc=${PIPESTATUS[0]}
set -e
sudo chown -R "$USER": "$EV" "$OUT" "ping_output_$MODE.txt" 2>/dev/null || true

say "Finished (ping test exit code: $rc)"
echo "Results:   $EV/summary.txt   $EV/ping_matrix.csv   ping_output_$MODE.txt"
echo "Lab is still RUNNING. Look inside a router:"
echo "  sudo docker exec -it clab-$LAB-r1 vtysh"
echo "Tear it down when finished:  bash run_lab.sh destroy"
exit "$rc"
