#!/usr/bin/env python3
"""把作业内容文本生成 PDF。

用法：python3 生成PDF.py 作业内容.txt [输出.pdf]

和 排版/排版器.html 用的是同一套排版（同一个 样式.css / 文案.js / 渲染.js / 字体），
只是不用手动粘贴、点打印。需要一个 Chrome / Chromium：
先找本机装好的；找不到就尝试 pip 安装 playwright 并下载 Chromium。
skill 文件夹本身只读也没关系，临时文件都写在系统临时目录里。
"""
import glob
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

本目录 = pathlib.Path(__file__).resolve().parent
排版目录 = 本目录 / "排版"


def 找浏览器():
    候选 = [
        os.environ.get("CHROME"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    for 名 in ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "headless_shell"]:
        候选.append(shutil.which(名))
    家 = os.path.expanduser("~")
    for 式 in [
        "~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome",
        "~/.cache/ms-playwright/chromium_headless_shell-*/chrome-linux*/headless_shell",
        "~/.cache/puppeteer/chrome/*/chrome-linux64/chrome",
        "/root/.cache/ms-playwright/chromium-*/chrome-linux*/chrome",
        "/root/.cache/ms-playwright/chromium_headless_shell-*/chrome-linux*/headless_shell",
        "/opt/pw-browsers/chromium-*/chrome-linux*/chrome",
        "/ms-playwright/chromium-*/chrome-linux*/chrome",
    ]:
        候选 += sorted(glob.glob(式.replace("~", 家)), reverse=True)
    for p in 候选:
        if p and os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


def 安装浏览器():
    print("没找到浏览器，尝试安装 Chromium（playwright）……", file=sys.stderr)
    for 命令 in (
        [sys.executable, "-m", "pip", "install", "-q", "playwright"],
        [sys.executable, "-m", "playwright", "install", "chromium"],
    ):
        try:
            subprocess.run(命令, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
        except Exception as e:
            print(f"安装失败：{' '.join(命令)}（{e}）", file=sys.stderr)
            return None
    return 找浏览器()


def main():
    if len(sys.argv) < 2:
        sys.exit("用法：python3 生成PDF.py 作业内容.txt [输出.pdf]")
    输入 = pathlib.Path(sys.argv[1]).resolve()
    输出 = pathlib.Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else 输入.with_suffix(".pdf")
    输出.parent.mkdir(parents=True, exist_ok=True)

    内容 = 输入.read_text(encoding="utf-8")
    模板 = (排版目录 / "排版器.html").read_text(encoding="utf-8")
    基准 = 排版目录.as_uri() + "/"
    图片根 = 输入.parent.as_uri() + "/"
    注入 = (
        f"<script>window.预置内容 = {json.dumps(内容, ensure_ascii=False)};"
        f" window.图片根目录 = {json.dumps(图片根)};</script>\n"
    )
    页面 = 模板.replace("<head>", f'<head>\n<base href="{基准}">', 1)
    页面 = 页面.replace('<script src="katex/katex.min.js">', 注入 + '<script src="katex/katex.min.js">', 1)

    浏览器 = 找浏览器() or 安装浏览器()
    if not 浏览器:
        sys.exit("没有可用的 Chrome / Chromium，生成不了 PDF。可以改用 排版/排版器.html 手动粘贴打印。")

    with tempfile.TemporaryDirectory() as 临时目录:
        临时页 = pathlib.Path(临时目录) / "作业.html"
        临时页.write_text(页面, encoding="utf-8")
        参数 = [
            浏览器,
            "--headless=new" if not 浏览器.endswith("headless_shell") else "--headless",
            "--disable-gpu",
            "--allow-file-access-from-files",
            "--no-pdf-header-footer",
            "--virtual-time-budget=8000",
            f"--print-to-pdf={输出}",
        ]
        if sys.platform.startswith("linux"):
            参数 += ["--no-sandbox", "--disable-dev-shm-usage"]
        参数.append(临时页.as_uri())
        subprocess.run(参数, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)

    页数 = len(re.findall(rb"/Type\s*/Page[^s]", 输出.read_bytes()))
    print(f"已生成：{输出}（{页数} 页）")
    if 页数 > 5:
        print("⚠ 超过 5 页了，请告诉老师超了多少，问他删哪几道。")
    elif 页数 > 3:
        print("提示：超过理想的 3 页。")


if __name__ == "__main__":
    main()
