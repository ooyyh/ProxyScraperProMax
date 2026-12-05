/* Lightweight i18n: EN / 中文 with localStorage persistence and ?lang= override. */
(function (global) {
  "use strict";

  const STORAGE = "pspm_lang";

  const DICT = {
    en: {
      "lang.name": "English",
      "lang.other": "中文",
      "brand.tag": "Proxy pool",

      "nav.dashboard": "Dashboard",
      "nav.explorer": "Explorer",
      "nav.countries": "Countries",
      "nav.api": "API",
      "nav.pool": "My pool",
      "nav.github": "GitHub",

      "common.all": "All",
      "common.copy": "Copy",
      "common.copied": "Copied",
      "common.copiedN": "Copied {n}",
      "common.copyAll": "Copy all",
      "common.failed": "Failed",
      "common.loading": "Loading…",
      "common.download": "Download",
      "common.preview": "Preview",
      "common.reset": "Reset",
      "common.updated": "Updated",
      "common.none": "No proxies match these filters.",
      "common.unavailable": "Data unavailable — run the update workflow.",
      "common.proxies": "proxies",
      "common.uniqueIps": "unique IPs",
      "common.home": "home / ISP",
      "common.hosting": "hosting / cloud",
      "common.cellular": "cellular",
      "common.geo": "geo-tagged",
      "common.validated": "validated",
      "common.parsed": "parsed",
      "common.pool": "pool",
      "common.type": "Type",
      "common.country": "Country",
      "common.protocol": "Protocol",
      "common.anonymity": "Anonymity",
      "common.speed": "Speed",
      "common.address": "Address",

      "hero.eyebrow": "Auto-updated",
      "hero.title1": "Every proxy.",
      "hero.title2": "Precisely sliced.",
      "hero.lede": "Fresh HTTP, HTTPS, SOCKS4 and SOCKS5 proxies scraped from public lists and FOFA-discovered pool managers — validated, geo-tagged, and split by country, residential / datacenter / mobile, speed and anonymity.",
      "hero.find": "Open the builder",
      "hero.download": "Download all.txt",
      "hero.source": "Source",

      "card.title": "Your assigned pool",
      "card.live": "Live",
      "card.clientkey": "client key",
      "card.detecting": "detecting…",
      "card.meta": "Detecting your public IP…",
      "card.copypool": "Copy pool list",
      "card.details": "Details",
      "card.hint": "Different client IPs land in different pools. Override with",

      "stats.total": "Total live",
      "stats.residential": "Residential",
      "stats.datacenter": "Datacenter",
      "stats.mobile": "Mobile",
      "stats.countries": "Countries",
      "stats.fast": "Fast < 1s",
      "stats.sources": "Sources",

      "builder.title": "Build your exact list",
      "builder.subtitle": "Pick protocol, country and type. Counts and downloads update instantly — this is how you get “HTTP · United States · residential”.",
      "builder.protocol": "Protocol",
      "builder.country": "Country",
      "builder.type": "Network type",
      "builder.anonymity": "Anonymity",
      "builder.speed": "Speed",
      "builder.result": "Matched",
      "builder.of": "of",
      "builder.direct": "Direct API link",
      "builder.directHint": "Fetched straight from a static file — no filtering needed.",
      "builder.filteredHint": "Filtered in the browser from all.json (no direct file for this combination).",
      "builder.nodirect": "No single static file matches — result is filtered client-side.",
      "builder.empty": "This combination has no proxies right now. Try a broader filter.",
      "builder.openList": "Open .txt",
      "builder.openJson": "Open .json",

      "country.all": "All countries",
      "anonymity.all": "All anonymity",
      "speed.all": "All speeds",
      "type.all": "All types",
      "type.residential": "Residential",
      "type.datacenter": "Datacenter",
      "type.mobile": "Mobile",
      "type.unknown": "Unknown",
      "speed.fast": "Fast",
      "speed.medium": "Medium",
      "speed.slow": "Slow",

      "explorer.title": "Live explorer",
      "explorer.subtitle": "Search and sort the current pool. Click an address to copy it.",
      "explorer.search": "Search IP, country, ISP, ASN…",
      "explorer.showing": "Showing {shown} of {total}. Pool total {grand}.",
      "explorer.empty": "No proxies match these filters.",

      "countries.title": "Countries",
      "countries.subtitle": "One card per country, split by residential / datacenter / mobile. Click to open the list.",

      "sources.title": "Sources",
      "sources.subtitle": "Public lists plus FOFA-discovered endpoints, pool managers and provider pages, all refreshed every run.",
      "sources.public": "Public lists",
      "sources.providers": "Providers",
      "sources.api": "API catalog",
      "sources.endpoints": "Endpoints",
      "sources.pools": "Pool hosts",
      "sources.subs": "Subscriptions",

      "api.title": "Static API",
      "api.subtitle": "Plain JSON + TXT on GitHub Pages. No key, CORS-friendly.",
      "api.fullref": "Full reference",
      "api.eyebrow": "Static API · no key · CORS-friendly",
      "api.heroTitle1": "Read the pool.",
      "api.heroTitle2": "Any way you want.",
      "api.heroLede": "Every scrape writes JSON and TXT snapshots to GitHub Pages. Combine protocol × country × type for the exact list you need — including the classic “HTTP · United States · residential”.",
      "api.baseUrl": "Base URL",
      "api.lastGen": "Last generated",
      "api.quickstart": "Quick start",
      "api.global": "Global endpoints",
      "api.globalSub": "Whole validated pool.",
      "api.matrix": "Matrix endpoints",
      "api.matrixSub": "Any protocol × country × type combination.",
      "api.country": "Country endpoints",
      "api.countrySub": "Pattern",
      "api.pools": "Pool endpoints",
      "api.poolsSub": "Deterministic shards. Different client IPs get different pools.",
      "api.routing": "Routing",
      "api.routingSub": "Deterministic, stateless, identical across Python / JS / Worker.",
      "api.shape": "JSON shape",
      "api.shapeSub": "One object per proxy in all.json / country / pool JSON.",
      "api.browse": "Browse countries",
      "api.path": "Path", "api.format": "Format", "api.description": "Description",

      "poolpage.title": "Your pool",
      "poolpage.titleGrad": "Only yours.",
      "poolpage.eyebrow": "IP-routed pool",
      "poolpage.lede": "The router hashes your public IP into one of {pools} pools. Different IPs land in different pools, so clients spread across the whole live pool without coordination.",
      "poolpage.keyplaceholder": "IP or custom key",
      "poolpage.usekey": "Use this key",
      "poolpage.detect": "Detect my IP",
      "poolpage.keysource": "Key source",
      "poolpage.assignment": "Pool assignment",
      "poolpage.stable": "Stable",
      "poolpage.copylist": "Copy list",
      "poolpage.copyjson": "Copy JSON",
      "poolpage.poolproxies": "Pool proxies",
      "poolpage.live": "live",
      "poolpage.countriesIn": "Countries in pool",
      "poolpage.files": "Pool files",
      "poolpage.filesSub": "Every file below is scoped to your assigned pool.",
      "poolpage.sample": "Sample from your pool",
      "poolpage.sampleSub": "First 25 proxies, fastest first.",
      "poolpage.refresh": "Refresh",
      "poolpage.allpools": "All {pools} pools",
      "poolpage.allpoolsSub": "Counts update on every scrape. Your pool is highlighted.",
      "poolpage.routing": "How routing works",
      "poolpage.routingSub": "Same formula on the client, in the exporter, and in the optional Cloudflare Worker.",
      "poolpage.sourcelabel.query": "URL ?key= override",
      "poolpage.sourcelabel.local": "saved in this browser",
      "poolpage.sourcelabel.ipify": "detected public IP",
      "poolpage.sourcelabel.random": "random fallback (IP lookup blocked)",
      "poolpage.sourcelabel.manual": "manually entered",

      "footer.tagline": "Multi-source proxy pool · auto-updated"
    },
    zh: {
      "lang.name": "中文",
      "lang.other": "English",
      "brand.tag": "代理池",

      "nav.dashboard": "总览",
      "nav.explorer": "代理列表",
      "nav.countries": "国家/地区",
      "nav.api": "接口",
      "nav.pool": "我的池",
      "nav.github": "GitHub",

      "common.all": "全部",
      "common.copy": "复制",
      "common.copied": "已复制",
      "common.copiedN": "已复制 {n}",
      "common.copyAll": "复制全部",
      "common.failed": "失败",
      "common.loading": "加载中…",
      "common.download": "下载",
      "common.preview": "预览",
      "common.reset": "重置",
      "common.updated": "更新于",
      "common.none": "没有符合筛选条件的代理。",
      "common.unavailable": "数据不可用 — 请等待更新任务运行。",
      "common.proxies": "条代理",
      "common.uniqueIps": "个独立 IP",
      "common.home": "家宽 / ISP",
      "common.hosting": "机房 / 云",
      "common.cellular": "移动网络",
      "common.geo": "已定位",
      "common.validated": "已测活",
      "common.parsed": "解析",
      "common.pool": "池",
      "common.type": "类型",
      "common.country": "国家",
      "common.protocol": "协议",
      "common.anonymity": "匿名度",
      "common.speed": "延迟",
      "common.address": "地址",

      "hero.eyebrow": "自动更新",
      "hero.title1": "每一个代理，",
      "hero.title2": "精准切片。",
      "hero.lede": "从公开列表和 FOFA 发现的代理池中抓取 HTTP、HTTPS、SOCKS4、SOCKS5 代理，经测活、地理定位，并按国家、家宽/机房/移动、延迟、匿名度精细分类。",
      "hero.find": "打开筛选器",
      "hero.download": "下载 all.txt",
      "hero.source": "源码",

      "card.title": "你被分配的池",
      "card.live": "在线",
      "card.clientkey": "客户端标识",
      "card.detecting": "检测中…",
      "card.meta": "正在检测你的公网 IP…",
      "card.copypool": "复制该池列表",
      "card.details": "详情",
      "card.hint": "不同客户端 IP 会落到不同的池。可用参数覆盖：",

      "stats.total": "存活总数",
      "stats.residential": "家宽",
      "stats.datacenter": "机房",
      "stats.mobile": "移动",
      "stats.countries": "国家/地区",
      "stats.fast": "低延迟 < 1s",
      "stats.sources": "数据源",

      "builder.title": "精确构建你的列表",
      "builder.subtitle": "选择协议、国家、类型，数量和下载链接即时更新——这就是“HTTP · 美国 · 家宽”的取法。",
      "builder.protocol": "协议",
      "builder.country": "国家/地区",
      "builder.type": "网络类型",
      "builder.anonymity": "匿名度",
      "builder.speed": "延迟",
      "builder.result": "匹配结果",
      "builder.of": "占",
      "builder.direct": "直链接口",
      "builder.directHint": "直接命中一个静态文件，无需前端过滤。",
      "builder.filteredHint": "在浏览器中对 all.json 过滤（该组合没有单独静态文件）。",
      "builder.nodirect": "没有唯一静态文件对应 — 结果由前端过滤得出。",
      "builder.empty": "当前没有符合该组合的代理，试试放宽条件。",
      "builder.openList": "打开 .txt",
      "builder.openJson": "打开 .json",

      "country.all": "全部国家/地区",
      "anonymity.all": "全部匿名度",
      "speed.all": "全部延迟",
      "type.all": "全部类型",
      "type.residential": "家宽",
      "type.datacenter": "机房",
      "type.mobile": "移动",
      "type.unknown": "未知",
      "speed.fast": "快",
      "speed.medium": "中",
      "speed.slow": "慢",

      "explorer.title": "实时列表",
      "explorer.subtitle": "搜索并排序当前代理池。点击地址即可复制。",
      "explorer.search": "搜索 IP、国家、ISP、ASN…",
      "explorer.showing": "显示 {shown} / {total}，全站共 {grand} 条。",
      "explorer.empty": "没有符合筛选条件的代理。",

      "countries.title": "国家/地区",
      "countries.subtitle": "每个国家一张卡片，按家宽/机房/移动拆分。点击打开列表。",

      "sources.title": "数据源",
      "sources.subtitle": "公开列表 + FOFA 发现的数据端点、代理池管理端和提供页，每次运行全部刷新。",
      "sources.public": "公开列表",
      "sources.providers": "提供页",
      "sources.api": "API 目录",
      "sources.endpoints": "数据端点",
      "sources.pools": "池主机",
      "sources.subs": "订阅",

      "api.title": "静态接口",
      "api.subtitle": "GitHub Pages 上的 JSON + TXT，无需密钥，支持跨域。",
      "api.fullref": "完整文档",
      "api.eyebrow": "静态接口 · 无需密钥 · 支持跨域",
      "api.heroTitle1": "读取代理池，",
      "api.heroTitle2": "随你所需。",
      "api.heroLede": "每次抓取都会把 JSON / TXT 快照写到 GitHub Pages。自由组合协议 × 国家 × 类型，拿到你想要的精确列表——包括经典的“HTTP · 美国 · 家宽”。",
      "api.baseUrl": "接口根地址",
      "api.lastGen": "最近生成",
      "api.quickstart": "快速上手",
      "api.global": "全局接口",
      "api.globalSub": "整个已测活的代理池。",
      "api.matrix": "矩阵接口",
      "api.matrixSub": "任意 协议 × 国家 × 类型 组合。",
      "api.country": "国家接口",
      "api.countrySub": "路径规则",
      "api.pools": "池接口",
      "api.poolsSub": "确定性分片。不同客户端 IP 得到不同的池。",
      "api.routing": "路由",
      "api.routingSub": "确定性、无状态，Python / JS / Worker 完全一致。",
      "api.shape": "JSON 结构",
      "api.shapeSub": "all.json / 国家 / 池 JSON 中每条代理一个对象。",
      "api.browse": "浏览国家",
      "api.path": "路径", "api.format": "格式", "api.description": "说明",

      "poolpage.title": "你的池",
      "poolpage.titleGrad": "独属于你。",
      "poolpage.eyebrow": "IP 路由池",
      "poolpage.lede": "路由会把你的公网 IP 哈希到 {pools} 个池之一。不同 IP 落到不同池，客户端无需协调即可分散到整个代理池。",
      "poolpage.keyplaceholder": "IP 或自定义标识",
      "poolpage.usekey": "使用该标识",
      "poolpage.detect": "检测我的 IP",
      "poolpage.keysource": "标识来源",
      "poolpage.assignment": "池分配",
      "poolpage.stable": "稳定",
      "poolpage.copylist": "复制列表",
      "poolpage.copyjson": "复制 JSON",
      "poolpage.poolproxies": "池内代理",
      "poolpage.live": "存活",
      "poolpage.countriesIn": "池内国家数",
      "poolpage.files": "池文件",
      "poolpage.filesSub": "下列文件均限定在你被分配的池内。",
      "poolpage.sample": "池内样例",
      "poolpage.sampleSub": "最快的 25 条。",
      "poolpage.refresh": "刷新",
      "poolpage.allpools": "全部 {pools} 个池",
      "poolpage.allpoolsSub": "每次抓取后数量更新，你所在的池会高亮。",
      "poolpage.routing": "路由原理",
      "poolpage.routingSub": "客户端、导出器和可选的 Cloudflare Worker 使用同一套公式。",
      "poolpage.sourcelabel.query": "URL ?key= 覆盖",
      "poolpage.sourcelabel.local": "本浏览器已保存",
      "poolpage.sourcelabel.ipify": "检测到的公网 IP",
      "poolpage.sourcelabel.random": "随机回退（IP 查询被拦截）",
      "poolpage.sourcelabel.manual": "手动输入",

      "footer.tagline": "多源代理池 · 自动更新"
    }
  };

  const SUPPORTED = Object.keys(DICT);

  function detect() {
    try {
      const params = new URLSearchParams(global.location.search);
      const q = params.get("lang");
      if (q && SUPPORTED.includes(q)) return q;
      const stored = global.localStorage.getItem(STORAGE);
      if (stored && SUPPORTED.includes(stored)) return stored;
    } catch (e) { /* ignore */ }
    const nav = (global.navigator.language || "en").toLowerCase();
    if (nav.startsWith("zh")) return "zh";
    return "en";
  }

  let current = detect();

  function t(key, vars) {
    const table = DICT[current] || DICT.en;
    let text = table[key] != null ? table[key] : (DICT.en[key] != null ? DICT.en[key] : key);
    if (vars) {
      text = String(text).replace(/\{(\w+)\}/g, (m, name) =>
        vars[name] != null ? vars[name] : m
      );
    }
    return text;
  }

  function apply(root) {
    const scope = root || document;
    scope.querySelectorAll("[data-i18n]").forEach((el) => {
      el.textContent = t(el.dataset.i18n);
    });
    scope.querySelectorAll("[data-i18n-attr]").forEach((el) => {
      // format: "placeholder:key;title:key2"
      el.dataset.i18nAttr.split(";").forEach((pair) => {
        const [attr, key] = pair.split(":");
        if (attr && key) el.setAttribute(attr.trim(), t(key.trim()));
      });
    });
    document.documentElement.lang = current === "zh" ? "zh-CN" : "en";
    document.querySelectorAll("[data-lang-switch]").forEach((el) => {
      el.textContent = t("lang.other");
    });
  }

  function setLang(lang) {
    if (!SUPPORTED.includes(lang)) return;
    current = lang;
    try { global.localStorage.setItem(STORAGE, lang); } catch (e) { /* ignore */ }
    apply();
    global.dispatchEvent(new CustomEvent("pspm:lang", { detail: { lang } }));
  }

  function toggle() {
    setLang(current === "zh" ? "en" : "zh");
  }

  global.I18N = {
    t: t,
    apply: apply,
    setLang: setLang,
    toggle: toggle,
    get lang() { return current; },
    supported: SUPPORTED,
    dict: DICT
  };
})(window);
