# Hardware eligibility | separate decisions

Read-only host inventory only. No radio mode was tested. [APP profile record](../../app/wave1/HARDWARE_COMPATIBILITY.md) is historical evidence for B, not a measurement on A.

| Item | A · Hoàng Phúc | B · Tiến Đạt |
|---|---|---|
| Source | VERIFIED local CIM, netsh wlan show drivers, service and file metadata | CONDITIONAL owner report, machine unavailable |
| OS | VERIFIED Windows 11 Home Single Language build 26300 | Windows reported, build UNKNOWN |
| Adapter | VERIFIED Killer Wi-Fi 6 AX1650i 160MHz (201NGW) | MediaTek RZ616 Wi-Fi 6E reported |
| Driver | VERIFIED Intel 24.10.0.4 | Provider, revision and firmware UNKNOWN |
| Advertised capabilities | VERIFIED b/g/n/a/ac/ax, two bands, management frame protection | UNKNOWN beyond managed-only mode list |
| Capture stack | VERIFIED Npcap service running, wpcap.dll 1.10.7 and WlanHelper present. Install options UNKNOWN | Npcap/WlanHelper reported. Exact versions and options UNKNOWN |
| Diagnostics | netsh present. Wireshark, TShark and dumpcap absent from PATH and normal installation folder | Tool inventory UNKNOWN |
| Native visibility | UNKNOWN. Standard radio capabilities do not establish raw frame visibility | BLOCKED by managed-only report on tested stack |
| Recommendation | BLOCKED · NO-GO | BLOCKED · NO-GO |

H01 concerns the tested RZ616 stack only. Do not assign a cause or extrapolate to other installations. For A obtain firmware and vendor evidence. For B request a dated, sanitized owner transcript and complete inventory. Record any changed setup as a new profile.

H02 remains BLOCKED. Require independent receiver isolation, no transmission capability available to the observer, documented channel/coverage limits, bounded header exposure and verified clock resolution, loss, link type, original and saved lengths, truncation, wrapper, FCS and padding metadata. Require local least privilege, no third-party exposure and signed [privacy controls](PREREQUISITES_AND_BLOCKERS.md). Any missing prerequisite leaves that profile ineligible.
