# Hardware and network checklist — 5 December 2026

This inventory records the working setup, including the controller change from Pi 5 to Pi 4. LEDs alone were not treated as proof of a successful boot or stable power.

| Check | Observed result / evidence |
|---|---|
| Three Wi-Fi generators | SSH hostnames nextgen-pi1, nextgen-pi2 and nextgen-pi3 verified by the routed launcher |
| Controller | nextgen-pi4 is the fourth Pi 4; hotspot, DHCP, routing and controller run here |
| Four powered boards with bootable microSDs | All four reachable simultaneously; Debian 13 images previously identified; user supplied four-board power setup |
| Pi2 power correction | Earlier active undervoltage/throttling retained in health evidence; preflight at 09:03:07 UTC read 0x0, and the subsequent simultaneous acceptance run observed no active flags |
| Pi1 / controller power | Both 0x0 in that preflight and acceptance samples |
| Pi3 power | 0x50000 at baseline: previous undervoltage/throttling, no active flags; retained rather than hidden |
| Laptop OS / wired adapter | Windows 11; Realtek PCIe GbE Family Controller; wired link previously verified at 1 Gbit/s |
| Ethernet cable | Laptop directly connected to controller built-in Ethernet; two-way routed traffic and bulk byte reconciliation passed |
| Wi-Fi clients | Pi1 .110, Pi2 .124, Pi3 .142 on 10.77.10.0/24, gateway 10.77.10.1 |
| Hotspot | NextGen-Lab on controller wlan0 10.77.10.1/24; not the university/home AP |
| Wired subnet | Controller eth0 10.77.20.1/24; Windows Ethernet 10.77.20.2/24 |
| Simultaneous acceptance | ROUTED_FIXED_20261205T090336Z: traffic, controller and sampled-health validations all passed |
| Software | iPerf2 2.2.1 on Windows/Pis; Python traffic services, controller and raw logs; application code deployed through SSH |
| Saved diagram | topology-four-pi.svg in this directory |

Acceptance evidence is local under `results/raw/ROUTED_FIXED_20261205T090336Z` and `results/controller/ROUTED_FIXED_20261205T090336Z`. Earlier power failures remain under `results/health/`. Research collection has its own per-run health evidence; do not assume an earlier pass proves every later run healthy.

A **Wi-Fi client** joins an existing hotspot, like a phone joining Wi-Fi. The controller's **hotspot** is the access point the three generators join. It also supplies their lab addresses using DHCP. Its **router** function forwards traffic between two separate IPv4 subnets: the wireless 10.77.10.0/24 network and wired 10.77.20.0/24 network. The laptop needs a return route through 10.77.20.1 so replies can reach the generators. The wired 1 Gbit/s link speed is distinct from the experimental 10 Mbit/s software cap.

Before repeating work: power all four, connect controller Ethernet, check current DHCP leases/SSH hostnames, run `lab.health`, confirm the laptop return route, then launch a uniquely named bounded test. Expected checks are identity, real command outcomes, sensor accounting, sender/receiver bulk byte equality, controller class counters, shaper cleanup, and absence of new observed power/reboot failures. None of these checks establishes 5G radio behaviour or proves the ML policy improves performance.
