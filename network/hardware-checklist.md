# Hardware checklist — 4 December 2026

## Verified in this session

- [x] Two powered Pi 4s reachable by SSH over Wi-Fi.
- [x] G1 nextgen-pi1, Pi 4 B Rev 1.5, Debian 13.7, Python 3.13.5, iPerf2 2.2.1.
- [x] G2 nextgen-pi2, Pi 4 B Rev 1.4, Debian 13.7, Python 3.13.5, iPerf2 2.2.1.
- [x] OS storage boots on both available boards; no write/reimage required.
- [x] Nimesha Windows 11 laptop reaches both Pis and receives their test traffic.
- [x] Actual software test logs saved; two-Pi run reconciled.
- [x] Board labels recoverable from verified SSH hostnames and hardware model output.

## Previously reported, requiring physical confirmation later

- [ ] G3 nextgen-pi3 powered, identity and current address checked in this session.
- [ ] C1 fourth Pi 4 present, correct model/account/hostname/OS and AP capability checked.
- [ ] Four compatible, bootable storage cards physically labelled and tested together.
- [ ] Separate suitable power supplies/cables for all four boards; stability checked under sustained load.
- [ ] Cooling, temperatures and undervoltage/throttle history checked under sustained load.
- [ ] Cat6 patch cable connected from C1 built-in Ethernet to laptop Realtek GbE adapter.
- [ ] Ethernet carrier and negotiated rate verified on both ends after connection.
- [ ] Hotspot clients join C1, receive addresses, and reach the wired laptop across both subnets.
- [ ] Reboot/recovery test completed on the final physical setup.

Power LED state alone does not prove a correct boot or sustained power quality. This checklist records SSH and traffic evidence; it does not infer electrical measurements. Pi5 has been replaced in the intended design by a fourth Pi4.
