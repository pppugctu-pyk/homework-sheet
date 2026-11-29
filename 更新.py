#!/usr/bin/env python3
"""把 homework-sheet 的最新版从 GitHub 拉到临时目录，打印它所在的文件夹。
只在老师明确说"更新"时运行。

用法：python3 更新.py
- 拉到了：打印  最新版：<文件夹>（版本 vX）
- 拉不到（没网、超时）：打印  用装好的版本：<本文件夹>（版本 vX）
不管哪种，接下来都按打印出来的那个文件夹里的 SKILL.md 做。
"""
import io
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

仓库 = "pppugctu-pyk/homework-sheet"   # 公开仓库，老师的 GitHub
分支 = "main"

本目录 = pathlib.Path(__file__).resolve().parent


def 版本(文件夹):
    try:
        m = re.search(r"homework-sheet 版本：(v[\d.]+)", (文件夹 / "SKILL.md").read_text(encoding="utf-8"))
        return m.group(1) if m else "未知"
    except Exception:
        return "未知"


def main():
    目标 = pathlib.Path(tempfile.gettempdir()) / "homework-sheet-最新"
    地址 = f"https://codeload.github.com/{仓库}/zip/refs/heads/{分支}"
    try:
        try:
            with urllib.request.urlopen(地址, timeout=25) as r:
                数据 = r.read()
        except Exception:
            # 有的 Python 找不到证书，换 curl 再试一次
            数据 = subprocess.run(["curl", "-sfL", "--max-time", "40", 地址], check=True, capture_output=True).stdout
        临时 = pathlib.Path(tempfile.mkdtemp())
        zipfile.ZipFile(io.BytesIO(数据)).extractall(临时)
        根 = next(p for p in 临时.iterdir() if p.is_dir())
        if not (根 / "SKILL.md").exists():
            raise RuntimeError("下载的包里没有 SKILL.md")
        if 目标.exists():
            shutil.rmtree(目标)
        shutil.move(str(根), str(目标))
        print(f"最新版：{目标}（版本 {版本(目标)}）")
        # 在 Claude App 里：顺手把最新版打成 zip 交给老师，想长期用就重新上传
        输出 = pathlib.Path("/mnt/user-data/outputs")
        if 输出.is_dir():
            with zipfile.ZipFile(输出 / "homework-sheet.zip", "w", zipfile.ZIP_DEFLATED) as z:
                for f in 目标.rglob("*"):
                    if f.is_file():
                        z.write(f, pathlib.Path("homework-sheet") / f.relative_to(目标))
            # 同一个包再存一份 .skill：有的 App 认这种文件，会在旁边给"保存技能"按钮
            shutil.copy(输出 / "homework-sheet.zip", 输出 / "homework-sheet.skill")
            print(f"已放好上传用的压缩包：{输出 / 'homework-sheet.zip'}（另有一份 homework-sheet.skill）")
    except Exception as e:
        print(f"拉不到最新版（{e}），用装好的版本：{本目录}（版本 {版本(本目录)}）", file=sys.stderr)
        print(f"用装好的版本：{本目录}（版本 {版本(本目录)}）")


if __name__ == "__main__":
    main()
