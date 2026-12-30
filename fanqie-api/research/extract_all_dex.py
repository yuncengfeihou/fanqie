import re
import zipfile
from pathlib import Path

APK = Path(r"<downloads>\novelapp_43536163a_v1327_74732_74732_747e_1795763001.apk")
OUT = Path(r"<project>\research\audit\dex")
OUT.mkdir(exist_ok=True)
with zipfile.ZipFile(APK) as z:
    for name in z.namelist():
        if re.fullmatch(r"classes\d*\.dex", name):
            path = OUT / name
            if not path.exists() or path.stat().st_size != z.getinfo(name).file_size:
                path.write_bytes(z.read(name))
            print(name, path.stat().st_size)
