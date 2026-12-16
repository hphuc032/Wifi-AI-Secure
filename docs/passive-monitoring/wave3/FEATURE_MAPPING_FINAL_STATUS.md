# Feature mapping | acceptance pending

Confidence describes evidence for transferring semantics to the new domain. It is not a model score. Names and positions are VERIFIED. None of the nine meanings is accepted for real observations.

| Feature | Semantic status | Evidence | Confidence | Remaining blocker |
|---|---|---|---|---|
| frame.len | UNKNOWN | native 100, radio 109, FCS variant 113, padded 104, snap 24 saved and 100 displayed | Low | Original vs captured length, wrapper, FCS, padding and snap convention |
| wlan.duration | UNKNOWN | 73 and 0x8049 both display 73. PS-Poll has AID 1 and no duration | Low | Original word, subtype and exporter branch |
| wlan.fc.type | CONDITIONAL | Type 2 data and 1 control in fixtures | Limited | Protocol version and alternate layouts |
| wlan.fc.subtype | CONDITIONAL | Data 0 and control 10 | Limited | Valid subtype set within each type |
| wlan.fc.frag | CONDITIONAL | More Fragments 1 with fragment number 3 | Limited | Eligible fragmentation role and family |
| wlan.fc.moredata | CONDITIONAL | Opposite flag fixtures at 2/0 | Limited | AP/STA direction and power saving |
| wlan.fc.protected | CONDITIONAL | Protection bit toggled | Limited | Family-specific meaning, never infer decryption |
| wlan.fc.pwrmgt | CONDITIONAL | Opposite flag fixtures | Limited | Sender role and reserved states |
| wlan.fc.retry | CONDITIONAL | Explicit flag, not a retry count | Limited | Retransmission eligibility and layout |

VERIFIED comparison of nine names, semantic statuses and indices against AI matrix SHA-256 7967052c14fee8b13c07a9c947ecaff6ad19dd389d53308073235b87eacb25a4. The prior joint package at local 514e870d35d98ae1a3d7edced5be4ddd539dc9bc has 15 matching payload checksums under inventory SHA-256 d426e6d43e475f7b99ac975945d718e8fbe2fc445c3953d53fe8f20efe6d4a03. SUBTYPE_APPLICABILITY_MATRIX.csv has 448 distinct coordinates. It is a review grid, not 64 approved pairs. See [APP Raw validation](../../app/wave2/RAW9_VALIDATION.md).

UNKNOWN source semantics. No matching AWID3 PCAP, paired CSV and exact export configuration located in reviewed project, Downloads or supplied archives. DATA needs immutable paired record IDs, original and captured lengths, link and wrapper accounting, original Duration/ID context, exact decoder profile and exported tokens. Never treat an AID as time or default missing flags to zero.

CONDITIONAL decision review against [APP gates](../../app/wave2/PASSIVE_ADAPTER_INTERFACE.md) and the joint PASSIVE_ADAPTER_FAIL_CLOSED_SPEC.md. Eleven recorded fixtures only. Native, radio, radio-fcs and other-bits stay HOLD pending evidence. Trailing-pad, snap, short, Ethernet, user-dlt, id and high-bit are REJECT. Reject missing fields, digest conflicts and client Prepared data. Neither HOLD nor REJECT releases a row. ACCEPT needs all nine gates and approved offline comparison scope. Actual runtime enforcement NOT RUN.
