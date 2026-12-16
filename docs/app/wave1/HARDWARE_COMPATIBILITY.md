# Hardware compatibility | Capture admission

| Configuration | Evidence | Decision | Next owner |
|---|---|---|---|
| APP Owner Windows machine, MediaTek RZ616 Wi-Fi 6E, tested Npcap/WlanHelper stack | Owner reports available modes contained only `managed` | BLOCKED for native raw 802.11 monitor capture on this configuration | Tiến Đạt records sanitized configuration evidence |
| Same adapter with another OS, driver or Npcap installation | No measurements available | NOT VERIFIED. Treat as a new combination | APP |
| Dedicated receive-only lab sensor or external adapter | Candidate only, no device qualified | NOT VERIFIED. No implied procurement recommendation | APP and lab custodian |

The reported list concerns **available modes**. It is stronger evidence than
a currently selected mode, but the exact Windows build, driver, firmware,
Npcap version/options, tool transcript and date of that check are unavailable.
No cause has been established. Never generalize to all RZ616 systems.

[Npcap raw 802.11 documentation](https://npcap.com/guide/npcap-devguide.html)
describes the raw option, driver dependence and differences between Ethernet
presentation and Radiotap plus 802.11. A working Wi-Fi connection, an adapter
marketing name, administrator privileges or promiscuous Ethernet visibility
cannot demonstrate the required frame-control fields. Do not infer a new
monitor-mode list from a driver update. No mode change is part of Wave 1.

## Evidence card for a future authorized lab

APP records a non-identifying setup ID, exact adapter revision, OS build,
driver/firmware, capture library and options, helper and dissector versions,
supported versus selected modes, permitted band/channel, link-layer type,
FCS handling, original versus captured length and truncation indicators.
Record the authorization reference, witness, UTC window, result and limitations.
Redact device IDs, usernames and network identifiers. Requalify after any change.

1. Review existing documentation and sanitized capability evidence first.
   An unavailable monitor path ends assessment for that profile.
2. Only after project and lab authorization, a witness must verify raw 802.11
   delivery, a supported wrapper, sufficient header completeness, fixed scope
   and receive-only operation. Record aggregate integrity and drop counters.
3. If the host or firmware can initiate association, scans or transmissions
   and isolation cannot be demonstrated, stop. Do not disrupt the owner's
   connectivity or use managed traffic as a substitute.
4. A pass qualifies the specific capture path only. Single-channel visibility,
   loss, receiver sensitivity and firmware filtering can bias the sample.
   Missing frame families remain unverified. No extrapolation to all traffic.

For field definitions see Wireshark's [frame reference](https://www.wireshark.org/docs/dfref/f/frame.html)
and [WLAN reference](https://www.wireshark.org/docs/dfref/w/wlan.html).
Field availability in documentation is distinct from evidence produced by a
device. See [H01 and H02](BLOCKER_REGISTER.md) and the [test strategy](TEST_STRATEGY.md).
