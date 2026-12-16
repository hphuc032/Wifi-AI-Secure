"""Bounded, aggregate-only capture review. No model, API or capture dependencies."""
from collections import Counter
from struct import unpack_from

LIMIT = 32 << 20
MAX_RECORDS = 100_000
MAGIC = {b"\xd4\xc3\xb2\xa1": ("<", 10**6), b"\xa1\xb2\xc3\xd4": (">", 10**6),
         b"\x4d\x3c\xb2\xa1": ("<", 10**9), b"\xa1\xb2\x3c\x4d": (">", 10**9)}
SHB = b"\x0a\x0d\x0d\x0a"
FIELDS = ("frame.len", "wlan.duration", "wlan.fc.type", "wlan.fc.subtype",
          "wlan.fc.frag", "wlan.fc.moredata", "wlan.fc.protected",
          "wlan.fc.pwrmgt", "wlan.fc.retry")


class InvalidCapture(ValueError):
    pass


def require(condition, message="Cấu trúc tệp bị thiếu hoặc không nhất quán."):
    if not condition:
        raise InvalidCapture(message)


def classic(buf, magic):
    order, scale = MAGIC[magic]
    require(len(buf) >= 24)
    major, minor, _, _, snap, link = unpack_from(order+"HHIIII", buf, 4)
    require((major, minor) == (2, 4) and snap and not link & 0x0bff0000)
    pos = 24
    while pos < len(buf):
        require(len(buf)-pos >= 16)
        _, frac, size, wire = unpack_from(order+"IIII", buf, pos)
        pos += 16
        require(frac < scale and size <= snap and size <= len(buf)-pos)
        yield link & 65535, wire, buf[pos:pos+size]
        pos += size


def options(buf, order):
    pos = 0
    for _ in range(1024):
        if pos == len(buf):
            return
        require(pos+4 <= len(buf))
        code, size = unpack_from(order+"HH", buf, pos)
        pos += 4
        if code == 0:
            require(size == 0 and pos == len(buf))
            return
        pos += (size+3) & ~3
        require(pos <= len(buf))
    raise InvalidCapture("Quá nhiều tùy chọn trong một khối.")


def nextgen(buf):
    pos = blocks = 0
    end = None
    interfaces = []
    while pos < len(buf):
        blocks += 1
        require(blocks <= 150_000 and len(buf)-pos >= 12)
        if buf[pos:pos+4] == SHB:
            require(end is None or pos == end)
            bom = bytes(buf[pos+8:pos+12])
            require(bom in (b"\x4d\x3c\x2b\x1a", b"\x1a\x2b\x3c\x4d"))
            order = "<" if bom[0] == 77 else ">"
            interfaces.clear()
            end = None
        kind, length = unpack_from(order+"II", buf, pos)
        require(12 <= length <= len(buf)-pos and length % 4 == 0)
        require(end is None or pos+length <= end)
        require(unpack_from(order+"I", buf, pos+length-4)[0] == length)
        body = buf[pos+8:pos+length-4]
        pos += length
        if kind == 0x0a0d0d0a:
            require(len(body) >= 16)
            major, minor, span = unpack_from(order+"HHq", body, 4)
            require((major, minor) == (1, 0) and -1 <= span <= len(buf)-pos)
            end = None if span == -1 else pos+span
            options(body[16:], order)
        elif kind == 1:
            require(len(body) >= 8 and len(interfaces) < 256)
            link, _, snap = unpack_from(order+"HHI", body)
            interfaces.append((link, snap))
            options(body[8:], order)
        elif kind in (6, 3):
            start = 20 if kind == 6 else 4
            require(len(body) >= start)
            idx = unpack_from(order+"I", body)[0] if kind == 6 else 0
            require(idx < len(interfaces), "Thiếu mô tả giao diện PCAPNG.")
            link, snap = interfaces[idx]
            if kind == 6:
                size, wire = unpack_from(order+"II", body, 12)
                require(not snap or size <= snap)
            else:
                wire = unpack_from(order+"I", body)[0]
                size = min(wire, snap or wire)
            after = start + ((size+3) & ~3)
            require(after <= len(body))
            if kind == 3:
                require(after == len(body))
            else:
                options(body[after:], order)
            yield link, wire, body[start:start+size]
        elif kind not in (4, 5, 10, 0xbad, 0x40000bad):
            raise InvalidCapture("Khối PCAPNG chưa được hỗ trợ.")
    require(end is None or end == pos)


def inspect_header(link, wire, packet, seen):
    # Return only a reason, never a feature vector or packet bytes.
    if not wire or not len(packet) or len(packet) > wire:
        return "Độ dài không hợp lệ"
    if len(packet) < wire:
        return "Bản ghi bị cắt"
    seen[FIELDS[0]] += 1
    if link not in (105, 127):
        return "Ethernet không có tiêu đề Wi-Fi" if link == 1 else "Kiểu liên kết chưa hỗ trợ"
    if link == 127:
        if len(packet) < 8 or packet[0] != 0:
            return "Radiotap không hợp lệ"
        offset, present = unpack_from("<HI", packet, 2)
        if not 8 <= offset <= len(packet):
            return "Độ dài Radiotap sai"
        cursor, word = 8, present
        while word & 0x80000000:
            if cursor+4 > min(offset, 512):
                return "Bitmap Radiotap không hợp lệ"
            word = unpack_from("<I", packet, cursor)[0]
            cursor += 4
        if present & 1:
            cursor = ((cursor+7) & ~7) + 8
        if cursor + bool(present & 2) > offset:
            return "Thiếu trường Radiotap"
        flags = packet[cursor] if present & 2 else None
        if flags is None:
            return "Thiếu cờ FCS và padding Radiotap"
        if flags & 0x40:
            return "FCS báo lỗi"
        if flags & 0x20:
            return "Padding chưa xác minh"
        packet = packet[offset:-4] if flags & 0x10 else packet[offset:]
    if len(packet) < 4:
        return "Thiếu Frame Control hoặc Duration/ID"
    fc, duration = unpack_from("<HH", packet)
    family, subtype = (fc >> 2) & 3, (fc >> 4) & 15
    if fc & 3 or family == 3:
        return "Phiên bản hoặc kiểu mở rộng chưa hỗ trợ"
    if (family, subtype) == (1, 10):
        return "PS-Poll dùng ID"
    if duration & 0x8000:
        return "Duration/ID chưa rõ"
    if family == 1:
        return "Khung điều khiển ngoài phạm vi"
    if family == 0 and (subtype in (7, 15) or fc & 0x300):
        return "Khung quản lý ngoài phạm vi"
    if family == 2 and subtype == 13:
        return "Subtype dữ liệu chưa hỗ trợ"
    needed = 24
    if family == 2:
        if fc & 0x300 == 0x300:
            needed += 6
        if subtype & 8:
            needed += 2 + (4 if fc & 0x8000 else 0)
    elif fc & 0x8000:
        needed += 4
    if len(packet) < needed:
        return "Tiêu đề 802.11 quá ngắn"
    # Count candidate slots only. D01, D02 and applicability remain unresolved.
    seen.update(FIELDS[1:])
    return None


def audit(data, suffix):
    require(4 <= len(data) <= LIMIT, "Tệp quá ngắn hoặc vượt 32 MiB.")
    buf = memoryview(data)
    magic = bytes(buf[:4])
    require(magic in MAGIC or magic == SHB, "Không nhận dạng được PCAP hoặc PCAPNG.")
    kind = "pcapng" if magic == SHB else "pcap"
    require(suffix.lower() == "."+kind, "Phần mở rộng không khớp định dạng.")
    records = nextgen(buf) if magic == SHB else classic(buf, magic)
    links, seen, reasons = Counter(), Counter(), Counter()
    total = 0
    for total, (link, wire, packet) in enumerate(records, 1):
        require(total <= MAX_RECORDS, "Vượt 100.000 bản ghi. Không xuất kết quả một phần.")
        links[{105:"802.11", 127:"Radiotap", 1:"Ethernet"}.get(link, "Khác")] += 1
        reason = inspect_header(link, wire, packet, seen)
        if reason:
            reasons[reason] += 1
    require(total, "Không có bản ghi để kiểm tra.")
    rejected = sum(reasons.values())
    return dict(version="0.3.0", format=kind, records=total, links=dict(links),
                ACCEPT=0, HOLD=total-rejected, REJECT=rejected, rejected_by_reason=dict(reasons),
                hold_reason="D01/D02 UNKNOWN · 7 CONDITIONAL", ai_prediction=False,
                fields=[dict(field=f, candidate_records=seen[f],
                             mapping="UNKNOWN" if i < 2 else "CONDITIONAL")
                        for i, f in enumerate(FIELDS)])


def render():
    import json
    import streamlit as st
    st.subheader("Kiểm tra PCAP · Raw 9")
    st.info("Chỉ kiểm tra cấu trúc trên máy. AI cho PCAP đang khóa vì D01 và D02 chưa xác minh.")
    st.caption("PCAP / PCAPNG · tối đa 32 MiB và 100.000 bản ghi. "
               "Chỉ dùng tệp được phép. Bỏ chọn tệp hoặc đóng phiên khi xong.")
    if not st.checkbox("Tôi có quyền kiểm tra tệp này"):
        return
    upload = st.file_uploader("Chọn tệp PCAP hoặc PCAPNG", type=["pcap", "pcapng"], max_upload_size=32)
    if not upload or not st.button("Kiểm tra Raw 9", type="primary"):
        return
    try:
        with st.spinner("Đang kiểm tra tiêu đề…"):
            report = audit(upload.getvalue(), "." + upload.name.split(".")[-1])
    except InvalidCapture as error:
        st.error(str(error))
        report = dict(version="0.3.0", file_status="REJECT", reason=str(error), ai_prediction=False)
    st.download_button("Tải báo cáo JSON", json.dumps(report, ensure_ascii=False, indent=2),
                       "P2D-PCAP-review.json", "application/json", on_click="ignore")
    if "records" not in report:
        return
    for col, key in zip(st.columns(4), ("records", "ACCEPT", "HOLD", "REJECT")):
        col.metric("Bản ghi" if key == "records" else key, report[key])
    st.write(" · ".join(f"{name} ({n})" for name,n in report["links"].items()))
    st.caption("HOLD chỉ có đủ vị trí trường sơ bộ. Chưa xác nhận cách tính độ dài, Duration/ID hoặc vai trò từng cờ.")
    for reason, n in report["rejected_by_reason"].items():
        st.write(f"{reason} · {n}")
    st.dataframe(report["fields"], hide_index=True, width="stretch", column_config={
        "field":"Trường", "candidate_records":"Bản ghi ứng viên", "mapping":"Trạng thái"})
