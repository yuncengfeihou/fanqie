import struct
import sys
import zipfile


def parse_axml(data):
    strings = []
    pos = 8
    end = len(data)
    while pos + 8 <= end:
        ctype, hsize, csize = struct.unpack_from("<HHI", data, pos)
        if csize < 8:
            break
        if ctype == 0x0001:
            count, style_count, flags, strings_start, styles_start = struct.unpack_from(
                "<IIIII", data, pos + 8)
            offsets = struct.unpack_from(f"<{count}I", data, pos + 28)
            for off in offsets:
                p = pos + strings_start + off
                if flags & 0x100:
                    n = data[p]
                    p += 1
                    if n & 0x80:
                        n = ((n & 0x7F) << 8) | data[p]
                        p += 1
                    raw = data[p:p + n]
                    strings.append(raw.decode("utf-8", "replace"))
                else:
                    n = struct.unpack_from("<H", data, p)[0]
                    p += 2
                    if n & 0x8000:
                        n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, p)[0]
                        p += 2
                    raw = data[p:p + n * 2]
                    strings.append(raw.decode("utf-16le", "replace"))
        elif ctype == 0x0102:
            ns, name = struct.unpack_from("<II", data, pos + 16)
            attr_start, attr_size, attr_count = struct.unpack_from("<HHH", data, pos + 24)
            attrs = {}
            base = pos + 16 + attr_start
            for i in range(attr_count):
                a = base + i * attr_size
                ans, aname, raw_value, vsize, res0, dtype, value = struct.unpack_from(
                    "<IIIHBBI", data, a)
                attr_name = strings[aname] if aname < len(strings) else str(aname)
                if dtype == 0x03:
                    val = strings[raw_value] if raw_value < len(strings) else value
                elif dtype == 0x01:
                    val = "@0x%08x" % value
                else:
                    val = value
                attrs[attr_name] = val
            yield strings[name] if name < len(strings) else str(name), attrs
        pos += csize


apk = sys.argv[1]
with zipfile.ZipFile(apk) as z:
    xml = z.read("AndroidManifest.xml")
for tag, attrs in parse_axml(xml):
    if tag in ("manifest", "application"):
        print(tag, {k: attrs[k] for k in list(attrs)[:12]})
