#!/usr/bin/env python3
"""打包可发布的 Krita 插件 zip。

只收「真正参与插件运行」的文件：

- ``krita_dms_ui/`` 下的 Python 模块、``manual.html``、``assets/icons/*.svg``
- ``krita_dms_ui.desktop``（Krita 插件注册入口）
- ``LICENSE``（GPL-3.0 要求随作品分发许可证文本）

故意不打包：``assets/examples/`` 截图、README / CHANGELOG / UI_STYLE_GUIDE、
review 文档、pyproject、update_context.py、scripts 自身等开发文件。

用法::

    python scripts/build_release.py            # 写到 dist/krita_dms_ui-<version>.zip
    python scripts/build_release.py --output /tmp/x.zip
"""

import argparse
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "krita_dms_ui"
DESKTOP = ROOT / "krita_dms_ui.desktop"
LICENSE = ROOT / "LICENSE"

# 插件运行时依赖的扩展名 / 文件；包内其它文件默认不进入 release。
PACKAGE_SUFFIXES = {".py"}
PACKAGE_FILES = {"manual.html"}
# 本地开发用的调试辅助文件，不进入发布包。
PACKAGE_EXCLUDE = {"debug.py"}
ICON_SUFFIXES = {".svg"}

# 固定时间戳，保证同一份源码打出的 zip 内容一致。
FIXED_TIME = (1980, 1, 1, 0, 0, 0)


def read_version():
    text = (PACKAGE / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if not match:
        raise SystemExit("未能在 krita_dms_ui/__init__.py 中找到 __version__")
    return match.group(1)


def iter_payload():
    """产出 (磁盘路径, zip 内路径)。"""
    for path in sorted(PACKAGE.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts:
            continue
        relative = path.relative_to(PACKAGE)
        if relative.name in PACKAGE_EXCLUDE:
            continue
        if relative.parts[0] == "assets":
            # 只保留样式表实际引用的图标；示例截图属于文档。
            if len(relative.parts) == 3 and relative.parts[1] == "icons":
                if relative.suffix.lower() in ICON_SUFFIXES:
                    yield path, Path("krita_dms_ui") / relative
            continue
        if relative.suffix in PACKAGE_SUFFIXES or relative.name in PACKAGE_FILES:
            yield path, Path("krita_dms_ui") / relative

    yield DESKTOP, Path(DESKTOP.name)
    yield LICENSE, Path(LICENSE.name)


def build(output):
    missing = [str(p) for p in (DESKTOP, LICENSE) if not p.is_file()]
    if missing:
        raise SystemExit(f"缺少发布必需文件：{', '.join(missing)}")

    entries = list(iter_payload())
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for source, arcname in entries:
            info = zipfile.ZipInfo(arcname.as_posix(), date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, source.read_bytes())
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="输出 zip 路径")
    args = parser.parse_args()

    version = read_version()
    output = args.output or ROOT / "dist" / f"krita_dms_ui-{version}.zip"
    entries = build(output)

    print(f"{output}  ({len(entries)} 个文件, {output.stat().st_size} 字节)")
    for _source, arcname in entries:
        print(f"  {arcname}")


if __name__ == "__main__":
    main()
