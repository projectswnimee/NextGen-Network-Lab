# Final hardware integration — pending equipment

This is a preparation checklist. No final subnet or hotspot is operational yet. The intended controller is a fourth Pi 4, replacing the unavailable Pi 5.

Three Wi-Fi clients are the generator Pis: they join a hotspot as ordinary stations. The controller creates that hotspot and routes packets between its Wi-Fi interface and built-in Ethernet. The laptop is a receiver on the Ethernet side. Two subnets let us force traffic through the controller and measure/control that routed path.

Proposed addressing, subject to overlap checks:

| Network | Controller | Other devices |
|---|---|---|
| Wi-Fi 10.77.10.0/24 | wlan0: 10.77.10.1 | G1/G2/G3 via DHCP .100–.150; record actual leases |
| Ethernet 10.77.20.0/24 | eth0: 10.77.20.1 | Laptop: 10.77.20.2 |

The laptop needs a route to 10.77.10.0/24 via 10.77.20.1 on Ethernet. Keep its ordinary Internet default gateway on Wi-Fi if needed. The Pi clients use the controller as gateway. No NAT or Internet sharing is required for this isolated experiment. Workload receiver_host becomes 10.77.20.2 and report_host becomes 10.77.10.1. AP activation disconnects the controller from university/home Wi-Fi, so wired management must work first.

1. Verify C1 hostname/account, model, OS, `nmcli device status`, `ip -br addr`, `ip route`, and `iw list` AP capability. Verify the third generator separately. Do not assume boot labels match physical boards.
2. Install required controller packages through its existing Internet connection: NetworkManager, dnsmasq, nftables, iproute2, Python and iperf2 as applicable. Inspect existing DHCP/firewall services before adding anything.
3. Deploy source to C1. `python3 -m lab.network plan` only prints the proposal. `sudo python3 -m lab.network prepare-wired` creates an inactive dedicated Ethernet profile; it refuses a generator hostname. Preparation/activation code has not been verified on C1 hardware.
4. Attach the laptop Ethernet cable to C1. Set the laptop's Ethernet IPv4 to 10.77.20.2/24, no default gateway; explicitly activate controller profile `nextgen-lab-wired-v1`. Prove ping and SSH to 10.77.20.1. On Windows, add the specific return route and scoped inbound rules for Ethernet and the new client subnet; the pilot Wi-Fi rules alone are insufficient.
5. Through the proven Ethernet SSH session, run the guarded `activate-ap` step. Preserve SSH_CONNECTION when using sudo (for example `sudo --preserve-env=SSH_CONNECTION python3 -m lab.network activate-ap`). It requires client 10.77.20.2 -> server 10.77.20.1, checks subnet overlap, refuses existing nftables/dnsmasq conflicts and asks privately for a new hotspot password. It creates a non-autoconnect WPA hotspot and dedicated DHCP service, enabling IPv4 forwarding only for the session. It intentionally does not enable persistent forwarding or autostart before reboot/recovery checks.
6. Join generator Pis to NextGen-Lab using `nmcli --ask device wifi connect NextGen-Lab`; do one at a time and record actual DHCP addresses. Reconnect SSH through the wired laptop route. Existing Wi-Fi profiles remain available for recovery.
7. Check client->controller ping; laptop->client ping; client->laptop ping; SSH; route tables; then each traffic service. Verify traffic at C1 wlan0 and eth0 with packet capture/counters. Recheck after reboot only after making persistence intentional. Record failures as failures.
8. Integrate `lab.shaper` and controller actuation on C1 Ethernet egress. Current helper restricts live apply to isolated test veth devices; do not remove that guard without implementing ownership, verified interface selection, rollback and management protection. Run fixed/reactive scenarios with actual tc class counters before comparing performance.

Recovery: remain on wired SSH. Stop `nextgen-lab-dhcp`; bring `nextgen-lab-hotspot-v1` down; restore previous forwarding from `/var/lib/nextgen-lab/previous-forwarding`; reactivate the previous known Wi-Fi profile by its recorded name. Remove only the lab profiles/services after inspection. If AP setup fails partway, inspect created profiles/files instead of rerunning blindly. The script refuses to overwrite existing named resources.

Final acceptance requires measured routing, classification, controller application, recovery and reproducible repeated workloads. An inactive config or a namespace test alone does not satisfy these checks.
