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
import time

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

每次限时 = 75   # 本机两秒就好；云端沙盒慢一些，但卡住超过这么久就是真卡住了


def 启动参数(浏览器, 受限, 临时目录):
    参数 = [
        浏览器,
        "--headless" if 浏览器.endswith("headless_shell") or "headless-shell" in 浏览器 else "--headless=new",
        "--disable-gpu",
        "--allow-file-access-from-files",
        "--no-first-run",
        f"--user-data-dir={tempfile.mkdtemp(dir=临时目录)}",
    ]
    if 受限 == 0 and sys.platform.startswith("linux"):
        参数 += ["--no-sandbox", "--disable-dev-shm-usage"]
    return 参数 + 受限参数[受限]


def 关掉(进程):
    """连 Chrome 的子进程一起关掉，免得残留的进程占着资源、拖住下一次。"""
    try:
        os.killpg(进程.pid, 9)
    except Exception:
        try:
            进程.kill()
        except Exception:
            pass
    try:
        进程.wait(timeout=10)
    except Exception:
        pass


def 末行(日志):
    try:
        行 = [x for x in 日志.read_text("utf-8", "replace").splitlines() if x.strip()]
    except Exception:
        行 = []
    return 行[-1] if 行 else ""


def 打印_调试管道(浏览器, 页面地址, 输出, 受限, 临时目录):
    """用 Chrome 的调试管道一步步来：打开页面 → 等字体和排版完成 → 打印。
    不靠 --virtual-time-budget，卡住时也知道卡在哪一步。只在 macOS / Linux 上用。"""
    import base64, select
    import fcntl
    命令读, 命令写 = os.pipe()   # 我们写，Chrome 从 3 号读
    回复读, 回复写 = os.pipe()   # Chrome 往 4 号写，我们读
    # 先挪到大号码上，免得它们本身就是 3、4 号，接的时候互相覆盖
    高 = [fcntl.fcntl(fd, fcntl.F_DUPFD, 20) for fd in (命令读, 回复写)]
    os.close(命令读)
    os.close(回复写)
    命令读, 回复写 = 高

    def 接管道():
        os.dup2(命令读, 3)
        os.dup2(回复写, 4)

    日志 = pathlib.Path(tempfile.mkstemp(dir=临时目录, suffix=".log")[1])
    with open(日志, "wb") as 日志文件:
        进程 = subprocess.Popen(启动参数(浏览器, 受限, 临时目录) + ["--remote-debugging-pipe", "about:blank"],
                              stdin=subprocess.DEVNULL, stdout=日志文件, stderr=日志文件,
                              preexec_fn=接管道, close_fds=False, start_new_session=True)
    os.close(命令读)
    os.close(回复写)
    截止 = time.time() + 每次限时
    缓冲 = b""
    编号 = [0]
    步骤 = ["启动 Chrome"]

    def 收一条():
        nonlocal 缓冲
        while b"\0" not in 缓冲:
            剩 = 截止 - time.time()
            if 剩 <= 0:
                raise TimeoutError(f"{步骤[0]}时卡住了（{每次限时} 秒没反应）")
            可读, _, _ = select.select([回复读], [], [], min(剩, 1))
            if not 可读:
                if 进程.poll() is not None:
                    raise RuntimeError(f"{步骤[0]}时 Chrome 退出了：{末行(日志) or '没有报错信息'}")
                continue
            块 = os.read(回复读, 1 << 20)
            if not 块:
                raise RuntimeError(f"{步骤[0]}时 Chrome 退出了：{末行(日志) or '没有报错信息'}")
            缓冲 += 块
        一条, 缓冲 = 缓冲.split(b"\0", 1)
        return json.loads(一条)

    def 发(方法, 参数=None, 会话=None):
        编号[0] += 1
        消息 = {"id": 编号[0], "method": 方法, "params": 参数 or {}}
        if 会话:
            消息["sessionId"] = 会话
        os.write(命令写, json.dumps(消息).encode() + b"\0")
        while True:
            m = 收一条()
            if m.get("id") == 编号[0]:
                if "error" in m:
                    raise RuntimeError(f"{步骤[0]}时出错：{m['error'].get('message')}")
                return m.get("result", {})

    def 等事件(名, 会话):
        while True:
            m = 收一条()
            if m.get("method") == 名 and m.get("sessionId") == 会话:
                return

    try:
        目标 = 发("Target.createTarget", {"url": "about:blank"})["targetId"]
        会话 = 发("Target.attachToTarget", {"targetId": 目标, "flatten": True})["sessionId"]
        发("Page.enable", 会话=会话)
        步骤[0] = "打开页面"
        发("Page.navigate", {"url": 页面地址}, 会话)
        等事件("Page.loadEventFired", 会话)
        步骤[0] = "等字体和排版"
        # 字体到齐后页面会自己再排一次；多等两帧和一小会儿，等它排完
        发("Runtime.evaluate", {"awaitPromise": True, "expression":
            "(async()=>{for(let i=0;i<3;i++){await document.fonts.ready;"
            "await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));"
            "await new Promise(r=>setTimeout(r,300));}return document.fonts.status})()"}, 会话)
        步骤[0] = "打印成 PDF"
        结果 = 发("Page.printToPDF", {"preferCSSPageSize": True, "printBackground": True,
                                   "displayHeaderFooter": False}, 会话)
        输出.write_bytes(base64.b64decode(结果["data"]))
        try:
            发("Browser.close")
        except Exception:
            pass
        return None
    except Exception as e:
        return str(e)
    finally:
        for fd in (命令写, 回复读):
            try:
                os.close(fd)
            except Exception:
                pass
        关掉(进程)


def 打印_命令行(浏览器, 页面地址, 输出, 受限, 临时目录):
    """老办法：一条命令让 Chrome 直接存 PDF。"""
    参数 = 启动参数(浏览器, 受限, 临时目录) + [
        "--no-pdf-header-footer", "--virtual-time-budget=8000", f"--print-to-pdf={输出}", 页面地址]
    # 报错写进文件，不用管道：Chrome 的子进程会一直占着管道，让这里白等到超时
    日志 = pathlib.Path(tempfile.mkstemp(dir=临时目录, suffix=".log")[1])
    with open(日志, "wb") as 日志文件:
        进程 = subprocess.Popen(参数, stdin=subprocess.DEVNULL, stdout=日志文件, stderr=日志文件,
                              start_new_session=True)
    try:
        进程.wait(timeout=每次限时)
        错误 = 末行(日志) or "Chrome 没有生成 PDF"
    except subprocess.TimeoutExpired:
        错误 = f"Chrome {每次限时} 秒没生成完：{末行(日志) or '没有报错信息'}"
    finally:
        关掉(进程)
    return 错误


def 打印(浏览器, 页面地址, 输出, 受限, 临时目录, 办法):
    if 输出.exists():
        输出.unlink()
    错误 = (打印_调试管道 if 办法 == "管道" else 打印_命令行)(浏览器, 页面地址, 输出, 受限, 临时目录)
    if 输出.exists() and 输出.stat().st_size > 1000:
        return None
    return 错误 or "Chrome 没有生成 PDF"


def 版本(浏览器):
    try:
        r = subprocess.run([浏览器, "--version"], stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        return r.stdout.decode("utf-8", "replace").strip() or "?"
    except Exception as e:
        return f"?（{e}）"


def main():
    if len(sys.argv) < 2:
        sys.exit("用法：python3 生成PDF.py 作业内容.txt [输出.pdf]")
    输入 = pathlib.Path(sys.argv[1]).resolve()
    输出 = pathlib.Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else 输入.with_suffix(".pdf")
    输出.parent.mkdir(parents=True, exist_ok=True)

    内容 = 输入.read_text(encoding="utf-8")
    # 「图：」写的图片必须找得到，找不到就停下：不然 Chrome 会悄悄空着，印出来少一张图（2026-12-13）
    缺图 = []
    for 行 in 内容.splitlines():
        m = re.match(r"^\s*图\s*[:：]\s*(.+?)\s*$", 行)
        if not m or re.match(r"^(https?:|data:)", m.group(1)):
            continue
        p = m.group(1)
        路径 = pathlib.Path(p[7:] if p.startswith("file://") else p)
        if not 路径.is_absolute():
            路径 = 输入.parent / 路径
        if not 路径.exists():
            缺图.append(f"  {p}（应该在：{路径}）")
    if 缺图:
        sys.exit("找不到这些图，没有生成 PDF。把图片放到内容文本旁边，或者改「图：」那行的路径：\n" + "\n".join(缺图))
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

        # 依次试：本机浏览器（调试管道 → 命令行；普通 → 受限 → 最严）→ 装 Chromium 后再来一遍
        管道 = "管道" if sys.platform != "win32" else "命令行"
        步骤 = [(False, 管道, 0), (False, "命令行", 0), (False, 管道, 1), (False, "命令行", 1),
                (False, 管道, 2), (False, "命令行", 2), (True, 管道, 1), (True, "命令行", 1), (True, 管道, 2)]
        if os.environ.get("HS_RESTRICTED") == "1":
            步骤 = [x for x in 步骤 if x[2] > 0]
        记录 = []
        浏览器 = 找浏览器()
        已装 = False
        成功 = False
        for 第几次, (要装, 办法, 受限) in enumerate(步骤):
            if (要装 or not 浏览器) and not 已装:
                已装 = True
                新 = 安装浏览器()
                if not 新:
                    记录.append("装 Chromium 没装上")
                    break
                浏览器 = 新
            if not 浏览器:
                break
            if not any(浏览器 in x for x in 记录):
                记录.append(f"浏览器：{浏览器}（{版本(浏览器)}）")
            开始 = time.time()
            错误 = 打印(浏览器, 地址, 输出, 受限, 临时目录, 办法)
            if 错误 is None:
                成功 = True
                break
            记录.append(f"第 {第几次 + 1} 次（{办法}，受限 {受限}，{time.time() - 开始:.0f} 秒）：{错误}")
            print(f"第 {第几次 + 1} 次生成没成功（{错误}），换个办法再试……", file=sys.stderr)
        if not 成功:
            sys.exit("生成 PDF 失败。下面是每一次的情况，请原样转给老师，带回电脑上修：\n"
                     + ("\n".join(记录) or "没有可用的 Chrome / Chromium")
                     + "\n这次可以改用 排版/排版器.html 手动粘贴打印。")

    页数 = len(re.findall(rb"/Type\s*/Page[^s]", 输出.read_bytes()))
    print(f"已生成：{输出}（{页数} 页）")
    if 页数 > 5:
        print("⚠ 超过 5 页了，请告诉老师超了多少，问他删哪几道。")
    elif 页数 > 3:
        print("提示：超过理想的 3 页。")


if __name__ == "__main__":
    main()
