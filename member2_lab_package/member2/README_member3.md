# Running the Member 2 lab on your PC (Windows + WSL2)

You only need to do this once. The lab builds a small virtual network (2 routers, 3 PCs),
loads the generated configs, and tests reachability with ping. When it finishes, the lab
stays running so you can capture packets / run experiments on it.

## Step 1 - Install WSL (Windows, one time)
1. Make sure virtualization is enabled (Task Manager > Performance > CPU > "Virtualization: Enabled").
   If it says Disabled, turn it on in BIOS/UEFI, then continue.
2. Open **PowerShell as Administrator** and run:
   ```powershell
   wsl --install
   ```
3. Restart the PC. Ubuntu opens and asks you to create a username and password. Remember the password: you need it for `sudo`.
4. Check it is WSL2:  `wsl -l -v`  (VERSION should be 2).

## Step 2 - Get the folder into Ubuntu
Download `member2_lab_package.zip` in Windows, then open **Ubuntu** from the Start menu and run
(replace `<WindowsUsername>`; `ls /mnt/c/Users` shows the folder names):
```bash
cp /mnt/c/Users/<WindowsUsername>/Downloads/member2_lab_package.zip ~/
sudo apt-get update && sudo apt-get install -y unzip
cd ~ && unzip member2_lab_package.zip && cd member2
```
Work inside your Linux home folder (`~`), not under `/mnt/c`.

## Step 3 - Run everything
```bash
bash run_lab.sh
```
It installs Docker and Containerlab, downloads the images, generates the configs, deploys the lab
and runs the ping test. First run takes several minutes (downloads). It asks for your Ubuntu password for `sudo`.

**Success looks like:** `End-to-end reachability rate: 100.00%` at the end.

Results are saved in `evidence-ospf/` (`summary.txt`, `ping_matrix.csv`, router outputs) and `ping_output_ospf.txt`.

Other routing variants (for the route-summarization comparison):
```bash
bash run_lab.sh static
bash run_lab.sh static-summary
```

## Working with the running lab
```bash
sudo docker ps                                        # the 5 containers: r1, r2, pc-a, pc-b, pc-c
sudo docker exec -it clab-vlsm-lab-r1 vtysh           # router shell (try: show ip route)
sudo docker exec -it clab-vlsm-lab-pc-a ping -c 4 10.100.0.194
```
Routers' WAN link is `eth1` on `clab-vlsm-lab-r1` and `clab-vlsm-lab-r2`.

## Shut it down
```bash
bash run_lab.sh destroy
```

## If something goes wrong
- **"Docker is not running"**: run `sudo service docker start`, then `bash run_lab.sh` again.
- **`wsl --install` fails or Ubuntu won't start**: virtualization is usually off in BIOS (Step 1).
- **Script stopped halfway (network drop etc.)**: just run `bash run_lab.sh` again, it skips finished steps.
- **A warning about `/etc/frr/vtysh.conf` or `frr.conf processing failure`** shows up on router commands; it did not stop OSPF or the pings in testing.
- **Anything else**: copy the last ~30 lines of terminal output and send them to Member 2.
