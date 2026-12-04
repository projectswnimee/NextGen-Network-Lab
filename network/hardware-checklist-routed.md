# Routed-stage hardware checklist — 4 December 2026

- [x] G3 verified: nextgen-pi3, Pi4 B Rev1.4, Debian13.8, Python3.13.5, iperf2.2.1.
- [x] C1 verified: nextgen-pi4, Pi4 B Rev1.4, Debian13.8, Python3.13.5, iperf2.2.1.
- [x] C1 Wi-Fi AP capability reported by both iw and NetworkManager.
- [x] Both currently connected to USB-C power; user confirmed both remained powered.
- [x] C1 built-in Ethernet attached to laptop Realtek PCIe GbE adapter; link1Gbit/s.
- [x] G3 storage boot verified as /dev/mmcblk0p2; C1 root filesystem observed at /dev/sda2.
- [x] Wired management and separate Wi-Fi/Ethernet subnets actually exercised.
- [x] DHCP, client route, laptop return route, forwarding and scoped firewall checks passed.
- [x] Command/sensor/bulk traffic and RTT collection passed on the actual routed path.
- [x] Fixed shaping, reactive class changes, stale fallback and cleanup evidenced by kernel telemetry.
- [x] Controller reboot restored AP/DHCP/forwarding/Ethernet address.
- [x] Generator reboot rejoined AP and passed routed ping.
- [x] Both boards reported throttled=0x0 in checked snapshots; this is not a long-term electrical certification.
- [x] G1/G2 lab Wi-Fi profiles added, actual DHCP addresses recorded, individual routed traffic/reboot checks passed.
- [ ] Four suitable power supplies/cables available for all four boards simultaneously.
- [ ] Full three-generator/controller simultaneous acceptance and cold-start test.
- [ ] Sustained-load cooling/power checks for the full four-board arrangement.
- [ ] Team schema/protocol approval and repeated research measurement collection.

The Pi5 was replaced by a fourth Pi4. Laptop Wi-Fi Internet remains separate from the isolated experiment network. Keep USB-C connected: the tested Ethernet cable does not supply power.
