// ==========================================================
// 把"作业内容文本"变成作业单。平时不用改这个文件：
// 外观改 样式.css，固定的字改 文案.js。
// 内容格式说明见 ../SKILL.md 的「内容格式」一节。
// ==========================================================
(function () {
  const 类别列表 = ["原题", "变式", "错题", "回温"];
  const 字段列表 = ["来源", "章节", "回看", "追问", "图"];

  // ---------- 1. 解析 ----------
  function 解析(文本) {
    const 结果 = { 日期: "", 带上: [], 题: [], 问题: [] };
    let 当前 = null;
    文本.replace(/\r\n?/g, "\n").split("\n").forEach((原行, 行号) => {
      const 行 = 原行.trim();
      if (!行) return;
      let m;
      if (!当前 && (m = 行.match(/^日期\s*[:：]\s*(.*)$/))) { 结果.日期 = m[1].trim(); return; }
      if (!当前 && (m = 行.match(/^带上\s*[:：]\s*(.*)$/))) { if (m[1].trim()) 结果.带上.push(m[1].trim()); return; }
      if ((m = 行.match(/^[【\[]\s*(原题|变式|错题|回温)\s*[】\]]$/))) {
        当前 = { 类别: m[1], 来源: "", 章节: "", 回看: "", 追问: [], 图: [], 正文: [] };
        结果.题.push(当前);
        return;
      }
      if (!当前) { 结果.问题.push(`第 ${行号 + 1} 行不在任何【类别】下面，已忽略：${行}`); return; }
      if ((m = 行.match(new RegExp(`^(${字段列表.join("|")})\\s*[:：]\\s*(.*)$`)))) {
        const [, 键, 值] = m;
        if (键 === "追问") 当前.追问.push(值);
        else if (键 === "图") 当前.图.push(值);
        else 当前[键] = 值;
        return;
      }
      if ((m = 行.match(/^([A-H])\s*[.．、]\s*(.*)$/))) { 当前.正文.push({ 种类: "选项", 字母: m[1], 内容: m[2] }); return; }
      if (/^[（(]\s*(\d+|[ivx]+|[ⅰⅱⅲⅳ])\s*[)）]/i.test(行)) { 当前.正文.push({ 种类: "小问", 内容: 行 }); return; }
      当前.正文.push({ 种类: "段落", 内容: 行 });
    });
    if (!结果.日期) {
      const d = new Date();
      结果.日期 = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    }
    return 结果;
  }

  // ---------- 2. 文字与公式 ----------
  const 转义 = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  function 公式(tex, 独行) {
    try { return katex.renderToString(tex, { displayMode: 独行, throwOnError: true, strict: false }); }
    catch (e) { return `<span style="border:1px solid #000;padding:0 3px">公式有误：${转义(tex)}</span>`; }
  }
  function 排文字(s) {
    let 输出 = "", i = 0;
    while (i < s.length) {
      if (s.startsWith("$$", i)) {
        const j = s.indexOf("$$", i + 2);
        if (j > 0) { 输出 += 公式(s.slice(i + 2, j), true); i = j + 2; continue; }
      } else if (s[i] === "$") {
        const j = s.indexOf("$", i + 1);
        if (j > 0) { 输出 += 公式(s.slice(i + 1, j), false); i = j + 1; continue; }
      }
      const 下一个 = s.indexOf("$", i + 1);
      const 段尾 = 下一个 < 0 ? s.length : 下一个;
      输出 += 转义(s.slice(i, 段尾));
      i = 段尾;
    }
    return 输出;
  }

  // ---------- 3. 生成作业单 ----------
  function 图片地址(路径) {
    if (/^(https?:|file:|data:|\/)/.test(路径)) return 路径.startsWith("/") ? "file://" + 路径 : 路径;
    return (window.图片根目录 || "") + 路径;
  }
  const 是解答题 = 题 => 题.正文.some(x => x.种类 === "小问");

  function 友好日期(日期) {
    const m = 日期.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
    if (!m) return 转义(日期);
    const d = new Date(+m[1], +m[2] - 1, +m[3]);
    return `${+m[2]} 月 ${+m[3]} 日 · 周${"日一二三四五六"[d.getDay()]}`;
  }

  function 生成(结果) {
    const 文案 = window.文案;
    const 分组 = {};
    类别列表.forEach(k => (分组[k] = 结果.题.filter(t => t.类别 === k)));
    const 有的板块 = 文案.板块.filter(b => 分组[b.类别].length);
    const 序 = "一二三四五六";
    const 分钟 = b => Math.ceil(分组[b.类别].reduce((s, t) => s + (是解答题(t) ? b.分钟.解答题 : b.分钟.小题), 0) / 5) * 5;
    const 总分钟 = 有的板块.reduce((s, b) => s + 分钟(b), 0);

    let h = `<div class="页头"><h1>${文案.标题}</h1><span class="填写">${文案.页头右边.replace("{日期}", 友好日期(结果.日期))}</span></div>`;

    h += `<div class="开头"><p>${文案.开头.replace("{总分钟}", 总分钟)}</p><ol>`;
    有的板块.forEach(b => {
      h += `<li><b>${b.名称}</b> ${分组[b.类别].length} 道，约 ${分钟(b)} 分钟。${b.为什么}</li>`;
    });
    h += `</ol></div>`;

    有的板块.forEach((b, i) => {
      h += `<h2 class="板块"><span class="序">${序[i]}</span>${b.名称}<small>${b.小字}</small></h2>`;
      const 回看们 = [];
      分组[b.类别].forEach((t, n) => {
        const 名 = `${b.类别} ${n + 1}`;
        if (t.回看) 回看们.push(`${名} → ${t.回看}`);
        const 小标 = [b.类别 === "回温" ? t.章节 : "", t.来源].filter(Boolean).map(转义).join(" · ");
        h += `<div class="题"><div class="题头"><span class="题号">${n + 1}</span><span class="来源">${小标}</span></div>`;
        let 选项 = [];
        const 收选项 = () => {
          if (!选项.length) return;
          h += `<div class="选项 列4">${选项.map(o => `<span><i class="内">${o.字母}．${排文字(o.内容)}</i></span>`).join("")}</div>`;
          选项 = [];
        };
        t.正文.forEach(x => {
          if (x.种类 === "选项") { 选项.push(x); return; }
          收选项();
          h += x.种类 === "小问" ? `<div class="小问">${排文字(x.内容)}</div>` : `<p>${排文字(x.内容)}</p>`;
        });
        收选项();
        t.图.forEach(p => (h += `<img src="${转义(图片地址(p))}">`));
        // 追问暂时不印（老师 2026-11-29 说先去掉），内容文本里写了也不影响
        h += `</div>`;
      });
      if (回看们.length) h += `<p class="回看">${文案.回看前缀}：${回看们.map(转义).join("　")}</p>`;
    });

    if (结果.带上.length) {
      h += `<div class="结尾"><b>${文案.结尾标题}：</b>${结果.带上.map(排文字).join("；")}</div>`;
    }
    return h;
  }

  // ---------- 4. 排完以后：选项列数、页数估计 ----------
  function 调整选项(容器) {
    容器.querySelectorAll(".选项").forEach(div => {
      for (const 列 of [4, 2, 1]) {
        div.className = `选项 列${列}`;
        if (列 === 1) break;
        // 量选项文字本身的宽度，加上和下一项之间的空隙，看格子装不装得下
        const 放得下 = [...div.children].every(s => s.firstElementChild.getBoundingClientRect().width + 12 <= s.getBoundingClientRect().width);
        if (放得下) break;
      }
    });
  }
  function 估计页数(容器) {
    const 量尺 = document.createElement("div");
    量尺.style.cssText = "position:absolute;visibility:hidden;height:271mm"; // A4 高 297mm 减上下页边距
    document.body.appendChild(量尺);
    const 每页 = 量尺.getBoundingClientRect().height;
    量尺.remove();
    return Math.max(1, Math.ceil((容器.scrollHeight * 1.04) / 每页)); // 留一点分页时"整题挪到下一页"的余量
  }

  window.排版 = function (文本, 容器) {
    const 结果 = 解析(文本);
    容器.innerHTML = 生成(结果);
    调整选项(容器);
    return { 页数: 估计页数(容器), 问题: 结果.问题, 题数: 结果.题.length };
  };
})();
