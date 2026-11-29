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


def 找浏览器(只找装的=False):
    """只找装的=True：只在 playwright / puppeteer 的下载目录里找（刚装好的那个）。"""
    候选 = []
    本机 = [
        os.environ.get("CHROME"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    if not 只找装的:
        候选 += 本机
    for 名 in ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "headless_shell"]:
        if not 只找装的:
            候选.append(shutil.which(名))
    家 = os.path.expanduser("~")
    for 式 in [
        "~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome",
        "~/.cache/ms-playwright/chromium_headless_shell-*/chrome-linux*/headless_shell",
        "~/.cache/puppeteer/chrome/*/chrome-linux64/chrome",
        "/root/.cache/ms-playwright/chromium-*/chrome-linux*/chrome",
        "/root/.cache/ms-playwright/chromium_headless_shell-*/chrome-linux*/headless_shell",
        "~/Library/Caches/ms-playwright/chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium",
        "~/Library/Caches/ms-playwright/chromium_headless_shell-*/chrome-mac*/headless_shell",
        "~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux*/chrome-headless-shell",
        "/root/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux*/chrome-headless-shell",
        "~/Library/Caches/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-mac*/chrome-headless-shell",
        "/opt/pw-browsers/chromium-*/chrome-linux*/chrome",
        "/ms-playwright/chromium-*/chrome-linux*/chrome",
    ]:
        候选 += sorted(glob.glob(式.replace("~", 家)), reverse=True)
    for p in 候选:
        if p and os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


def 安装浏览器():
    """装 playwright 的 Chromium；Linux 上顺便装它缺的系统库（云端沙盒里常缺）。"""
    print("尝试安装 Chromium（playwright）……", file=sys.stderr)
    命令们 = [
        [sys.executable, "-m", "pip", "install", "-q", "playwright"],
        [sys.executable, "-m", "playwright", "install", "chromium"],
    ]
    if sys.platform.startswith("linux"):
        命令们.append([sys.executable, "-m", "playwright", "install-deps", "chromium"])
    for 命令 in 命令们:
        try:
            subprocess.run(命令, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=900)
        except Exception as e:
            print(f"安装失败：{' '.join(命令)}（{e}）", file=sys.stderr)
            if "install-deps" not in " ".join(命令):
                return None
    return 找浏览器(只找装的=True)


# 受限环境（云端沙盒、Codex 之类）里 Chrome 常常一启动就被拦下，加这些就能起来
受限参数 = {
    0: [],
    1: ["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage", "--no-zygote",
        "--disable-crash-reporter", "--disable-breakpad", "--no-first-run", "--disable-extensions"],
}
受限参数[2] = 受限参数[1] + ["--single-process", "--in-process-gpu"]   # 最严的环境才需要；完整版 Chrome 有时不认


def 打印(浏览器, 页面地址, 输出, 受限, 临时目录):
    参数 = [
        浏览器,
        "--headless" if 浏览器.endswith("headless_shell") or "headless-shell" in 浏览器 else "--headless=new",
        "--disable-gpu",
        "--allow-file-access-from-files",
        "--no-pdf-header-footer",
        "--virtual-time-budget=8000",
        f"--user-data-dir={tempfile.mkdtemp(dir=临时目录)}",
        f"--print-to-pdf={输出}",
    ]
    if 受限 == 0 and sys.platform.startswith("linux"):
        参数 += ["--no-sandbox", "--disable-dev-shm-usage"]
    参数 += 受限参数[受限]
    参数.append(页面地址)
    if 输出.exists():
        输出.unlink()
    try:
        r = subprocess.run(参数, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=180)
        错误 = r.stderr.decode("utf-8", "replace").strip().splitlines()
    except Exception as e:
        错误 = [str(e)]
    if 输出.exists() and 输出.stat().st_size > 1000:
        return None
    return 错误[-1] if 错误 else "Chrome 没有生成 PDF"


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

    with tempfile.TemporaryDirectory() as 临时目录:
        临时页 = pathlib.Path(临时目录) / "作业.html"
        临时页.write_text(页面, encoding="utf-8")
        地址 = 临时页.as_uri()

        # 依次试：本机浏览器（普通 → 受限 → 最严）→ 装 Chromium 后再来一遍（受限 → 最严）
        步骤 = [(False, 0), (False, 1), (False, 2), (True, 1), (True, 2)]
        if os.environ.get("HS_RESTRICTED") == "1":
            步骤 = 步骤[1:]
        最后错误 = "没有可用的 Chrome / Chromium"
        浏览器 = 找浏览器()
        已装 = False
        成功 = False
        for 第几次, (要装, 受限) in enumerate(步骤):
            if (要装 or not 浏览器) and not 已装:
                已装 = True
                新 = 安装浏览器()
                if not 新:
                    break
                浏览器 = 新
            if not 浏览器:
                break
            错误 = 打印(浏览器, 地址, 输出, 受限, 临时目录)
            if 错误 is None:
                成功 = True
                break
            最后错误 = 错误
            print(f"第 {第几次 + 1} 次生成没成功（{错误}），换个办法再试……", file=sys.stderr)
        if not 成功:
            sys.exit(f"生成 PDF 失败。报错最后一行：{最后错误}\n可以改用 排版/排版器.html 手动粘贴打印。")

    页数 = len(re.findall(rb"/Type\s*/Page[^s]", 输出.read_bytes()))
    print(f"已生成：{输出}（{页数} 页）")
    if 页数 > 5:
        print("⚠ 超过 5 页了，请告诉老师超了多少，问他删哪几道。")
    elif 页数 > 3:
        print("提示：超过理想的 3 页。")


if __name__ == "__main__":
    main()
