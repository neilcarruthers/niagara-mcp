"""Pull device identity out of BACnet captures, for field reports.

Reads .pcap/.pcapng files (BACnet/IP or MS/TP) with tshark, decodes I-Am, ReadProperty-ACK and
ReadPropertyMultiple-ACK, and prints one JSON line per device: vendor ID, vendor and model names, firmware and
software versions, max APDU and segmentation. Paste the lines into a "Field report" issue (remove anything that
identifies the site).

Needs tshark (Wireshark) on the PATH. Usage: python tools/pcap_identity.py capture.pcap [more.pcap ...]
"""
import json
import subprocess
import sys

PROPS = {120: "vendor-identifier", 121: "vendor-name", 70: "model-name", 44: "firmware-revision",
         12: "application-software-version", 77: "object-name", 62: "max-apdu-length-accepted",
         107: "segmentation-supported", 98: "protocol-version", 139: "protocol-revision",
         28: "description", 58: "location", 167: "max-segments-accepted", 64: "max-master",
         63: "max-info-frames", 11: "apdu-timeout"}
OBJ = {8: "device"}


def tag(b, i):
    t = b[i]
    num, cls, lvt = t >> 4, (t >> 3) & 1, t & 7
    i += 1
    if num == 15:
        num = b[i]; i += 1
    if cls == 1 and lvt in (6, 7):
        return num, cls, lvt, i, None  # opening/closing
    if lvt == 5:
        lvt = b[i]; i += 1
        if lvt == 254:
            lvt = int.from_bytes(b[i:i + 2], "big"); i += 2
        elif lvt == 255:
            lvt = int.from_bytes(b[i:i + 4], "big"); i += 4
    return num, cls, lvt, i, lvt


def app_value(b, i):
    num, cls, lvt, i, ln = tag(b, i)
    if cls == 1:
        return None, i, num, cls, lvt
    if num == 1:  # boolean: value in lvt
        return bool(lvt), i, num, cls, lvt
    data = b[i:i + ln]
    i += ln
    if num == 2:
        v = int.from_bytes(data, "big")
    elif num == 3:
        v = int.from_bytes(data, "big", signed=True)
    elif num == 9:
        v = ("enum", int.from_bytes(data, "big"))
    elif num == 7:
        cs = data[0]
        raw = data[1:]
        try:
            v = raw.decode("utf-16-be") if cs == 4 else raw.decode("utf-8") if cs == 0 else raw.decode("latin-1")
        except Exception:
            v = raw.decode("latin-1", "replace")
    elif num == 12:
        x = int.from_bytes(data, "big"); v = (x >> 22, x & 0x3FFFFF)
    else:
        v = data.hex()
    return v, i, num, cls, lvt


def read_values(b, i, close_tag):
    """Read application values until closing tag close_tag."""
    vals = []
    depth = 0
    while i < len(b):
        t = b[i]
        cls, lvt = (t >> 3) & 1, t & 7
        if cls == 1 and lvt == 7:
            n2, _, _, j, _ = tag(b, i)
            if depth == 0 and n2 == close_tag:
                return vals, j
            depth -= 1; i = j; continue
        if cls == 1 and lvt == 6:
            _, _, _, i, _ = tag(b, i); depth += 1; continue
        if cls == 1:
            _, _, _, j, ln = tag(b, i); i = j + (ln or 0); continue
        v, i, *_ = app_value(b, i)
        vals.append(v)
    return vals, i


def ctx_uint(b, i):
    num, cls, lvt, j, ln = tag(b, i)
    return num, int.from_bytes(b[j:j + ln], "big"), j + ln


def parse(apdu, out, key):
    if not apdu:
        return
    ptype = apdu[0] >> 4
    if ptype == 1 and apdu[1] == 0:  # I-Am
        i = 2
        oid, i, *_ = app_value(apdu, i)
        mx, i, *_ = app_value(apdu, i)
        seg, i, *_ = app_value(apdu, i)
        ven, i, *_ = app_value(apdu, i)
        dev = oid[1] if isinstance(oid, tuple) else oid
        out.setdefault((key, dev), {}).update({"i-am.vendor": ven, "i-am.max-apdu": mx, "i-am.segmentation": seg})
    elif ptype == 3:  # complex ack
        seg = (apdu[0] >> 3) & 1
        if seg:
            return
        svc = apdu[2]
        i = 3
        if svc == 12:
            _, oidraw, i = ctx_uint(apdu, i)
            otype, inst = oidraw >> 22, oidraw & 0x3FFFFF
            _, prop, i = ctx_uint(apdu, i)
            if apdu[i] >> 4 == 2 and (apdu[i] >> 3) & 1 == 1 and apdu[i] & 7 != 6:
                _, _, i = ctx_uint(apdu, i)
            _, _, _, i, _ = tag(apdu, i)  # open 3
            vals, i = read_values(apdu, i, 3)
            if otype == 8 and prop in PROPS:
                out.setdefault((key, inst), {})[PROPS[prop]] = vals[0] if len(vals) == 1 else vals
        elif svc == 14:
            while i < len(apdu):
                _, oidraw, i = ctx_uint(apdu, i)
                otype, inst = oidraw >> 22, oidraw & 0x3FFFFF
                _, _, _, i, _ = tag(apdu, i)  # open 1
                while i < len(apdu):
                    t = apdu[i]
                    if (t & 0x0F) == 0x1F and t >> 4 == 1:  # close 1
                        i += 1; break
                    _, prop, i = ctx_uint(apdu, i)
                    if apdu[i] >> 4 == 3 and (apdu[i] & 0x0F) != 0x0E:
                        _, _, i = ctx_uint(apdu, i)
                    num, cls, lvt, j, _ = tag(apdu, i)
                    vals, i = read_values(apdu, j, num)
                    if otype == 8 and prop in PROPS and num == 4:
                        out.setdefault((key, inst), {})[PROPS[prop]] = vals[0] if len(vals) == 1 else vals


def main(paths):
    out = {}
    for p in paths:
        js = subprocess.run(["tshark", "-r", p, "-Y", "bacapp", "-T", "json", "-x"], capture_output=True, text=True).stdout
        try:
            pkts = json.loads(js or "[]")
        except json.JSONDecodeError:
            continue
        for pk in pkts:
            layers = pk["_source"]["layers"]
            raw = layers.get("bacapp_raw")
            if not raw:
                continue
            h = raw[0] if isinstance(raw, list) else raw
            if isinstance(h, list):
                h = h[0]
            try:
                parse(bytes.fromhex(h), out, p.split("/")[-1])
            except Exception:
                pass
    for (f, dev), d in sorted(out.items(), key=lambda x: (x[0][0], str(x[0][1]))):
        if any(k in d for k in ("vendor-identifier", "i-am.vendor", "model-name", "vendor-name")):
            print(json.dumps({"file": f, "device": dev, **{k: (v if not isinstance(v, tuple) else list(v)) for k, v in d.items()}}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
