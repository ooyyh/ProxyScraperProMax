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

  Object.assign(DICT.en, {
    'work.httpsVerified': 'HTTPS verified',
    'work.httpsHelp': 'Passed an HTTPS request through an HTTP CONNECT tunnel with target certificate validation. Availability depends on the destination and time.',
    'work.httpsUsage': 'Use http://IP:port as the proxy address for an https:// destination. SOCKS proxies are listed separately.',
    'work.httpsTxt': 'Full list · IP:port', 'work.httpsUri': 'Full list · http://',
    'nav.explorer': 'Proxy explorer', 'nav.api': 'API reference', 'nav.dashboard': 'Overview',
    'stats.total': 'Available proxies', 'footer.tagline': 'An open connection.',
    'work.skip': 'Skip to content', 'work.workspace': 'Workspace', 'work.publicPool': 'Public proxy pool',
    'work.hourly': 'Refreshed every hour', 'work.preferences': 'Appearance & language',
    'work.integration': 'Connect to your app', 'work.eyebrow': 'YOUR NEXT CONNECTION',
    'work.title': 'Good connections start here.', 'work.subtitle': 'Find the right proxy. Filter, copy, and get to work.',
    'work.refresh': 'Refresh data', 'work.browseAll': 'Browse all →', 'work.filterType': 'Filter by type →',
    'work.lowLatency': 'Low latency', 'work.underSecond': 'Response time under 1 second', 'work.findFast': 'Find fast proxies →',
    'work.worldwide': 'Explore geographic coverage', 'work.browseCountries': 'Browse countries →',
    'work.listTitle': 'Proxy explorer', 'work.share': 'Share filters', 'work.filters': 'Filter proxies',
    'work.search': 'Search IP, country, ISP, ASN…', 'work.latency': 'Response time', 'work.more': 'More filters',
    'work.anonHelp': 'Elite proxies hide your original IP and do not identify themselves as a proxy.',
    'work.clearAll': 'Clear all filters', 'work.fastestFirst': 'Fastest first · select rows for a custom export',
    'work.customSort': 'Custom order · select rows for a custom export', 'work.clearSelection': 'Clear selection',
    'work.format': 'Copy / TXT format', 'work.copyResults': 'Copy results', 'work.exportTxt': 'Export TXT',
    'work.selectPage': 'Select all rows on this page', 'work.loading': 'Loading the latest proxy snapshot…',
    'work.perPage': 'Rows per page', 'work.previous': 'Previous page', 'work.next': 'Next page',
    'work.copyApi': 'Copy API link', 'work.openApi': 'Open ↗', 'work.coverage': 'Around the world',
    'work.coverageHint': 'Choose a country to filter the list above.', 'work.viewAll': 'View all', 'work.showLess': 'Show less',
    'work.apiTitle': 'From list to application.', 'work.apiHelp': 'Use the API to fetch your proxy list automatically. JSON and TXT, with no API key required.',
    'work.apiDocs': 'Explore the API', 'work.poolHelp': 'A consistent pool assigned to your IP.',
    'work.sourceDetails': 'Source details ↗', 'work.snapshotNote': 'Availability reflects the last check. Results may change.',
    'work.uniqueCount': '{n} unique IP addresses', 'work.poolShare': '{n}% of the current pool',
    'work.sources': '{ok} of {total} sources responded in the last update', 'work.allProtocols': 'All protocols',
    'work.searchChip': 'Search: {q}', 'work.removeFilter': 'Remove filter: {label}',
    'work.selectedCount': '{n} selected proxies', 'work.resultCount': '{n} matching proxies',
    'work.selectedHint': 'Copy and export include selected rows only.', 'work.copySelected': 'Copy selected',
    'work.copyAddress': 'Copy {address}', 'work.selectAddress': 'Select {address}', 'work.unmeasured': 'Not measured',
    'work.noMatches': 'No proxies match these filters.', 'work.noMatchesHint': 'Try a different country or protocol, or clear the filters to start again.',
    'work.noData': 'No proxies in this snapshot.', 'work.noDataHint': 'Refresh after the next pool update to check again.',
    'work.range': '{start}–{end} of {total} results', 'work.filterCountry': 'Filter by {country}', 'work.noCountries': 'No country information available.',
    'work.copyFailed': 'Copy failed. Please try again or export the list.', 'work.downloaded': 'Exported {n} proxies as {format}.',
    'work.loadFailed': 'Could not load proxy data', 'work.loadFailedHint': 'Check your connection and try again.', 'work.retry': 'Try again',
    'work.snapshot': 'Latest snapshot', 'work.copiedCount': 'Copied {n} proxies.', 'work.apiCopied': 'API link copied.', 'work.filtersCopied': 'Link copied with your current filters.',
    'work.speed.fast': 'Fast · < 1 s', 'work.speed.medium': 'Medium · 1–3 s', 'work.speed.slow': 'Slow · ≥ 3 s', 'work.speed.unknown': 'Not measured',
    'work.anon.elite': 'Elite', 'work.anon.anonymous': 'Anonymous', 'work.anon.transparent': 'Transparent', 'work.anon.unknown': 'Unknown',
    'work.themeDark': 'Switch to dark mode', 'work.themeLight': 'Switch to light mode',
    'poolpage.title': 'Your dedicated', 'poolpage.titleGrad': 'slice of the pool.',
    'poolpage.lede': 'Your IP selects one of {pools} shared pools. The same identifier always selects the same pool; its proxy list changes with each update. Enter an IP or a custom identifier to choose yours.',
    'poolpage.sourcelabel.random': 'Browser identifier (public IP unavailable)',
    'api.heroTitle1': 'A simple API.', 'api.heroTitle2': 'Ready to connect.'
  });
  Object.assign(DICT.zh, {
    'work.httpsVerified': 'HTTPS 已验证',
    'work.httpsHelp': '已通过 HTTP CONNECT 隧道完成 HTTPS 请求，并通过目标站证书校验。实际可用性仍取决于目标网站和使用时间。',
    'work.httpsUsage': '代理地址填写 http://IP:端口，目标网址使用 https://…；SOCKS 代理单独列出。',
    'work.httpsTxt': '完整列表 · IP:端口', 'work.httpsUri': '完整列表 · http://',
    'nav.explorer': '代理列表', 'nav.api': 'API 文档', 'nav.dashboard': '概览', 'nav.pool': '我的代理池',
    'stats.total': '可用代理', 'footer.tagline': '让连接更简单。',
    'work.skip': '跳到主要内容', 'work.workspace': '工作空间', 'work.publicPool': '公共代理池',
    'work.hourly': '每小时自动更新', 'work.preferences': '外观与语言',
    'work.integration': '接入你的应用', 'work.eyebrow': '探索连接的更多可能',
    'work.title': '好用的代理，一目了然。', 'work.subtitle': '找到合适的代理，筛选、复制，即刻开始。',
    'work.refresh': '刷新数据', 'work.browseAll': '查看全部 →', 'work.filterType': '筛选住宅代理 →',
    'work.lowLatency': '低延迟代理', 'work.underSecond': '响应时间小于 1 秒', 'work.findFast': '寻找高速代理 →',
    'work.worldwide': '查看代理的地域分布', 'work.browseCountries': '浏览国家 / 地区 →',
    'work.listTitle': '代理列表', 'work.share': '分享筛选', 'work.filters': '筛选代理',
    'work.search': '搜索 IP、国家、运营商、ASN…', 'work.latency': '响应时间', 'work.more': '更多筛选',
    'work.anonHelp': '高匿代理会隐藏你的原始 IP，也不会向目标网站表明代理身份。',
    'work.clearAll': '清空全部筛选', 'work.fastestFirst': '默认按响应速度排序 · 勾选可导出指定代理',
    'work.customSort': '自定义排序 · 勾选可导出指定代理', 'work.clearSelection': '取消选择',
    'work.format': '复制 / TXT 格式', 'work.copyResults': '复制结果', 'work.exportTxt': '导出 TXT',
    'work.selectPage': '选择本页全部代理', 'work.loading': '正在加载最新代理数据…',
    'work.perPage': '每页条数', 'work.previous': '上一页', 'work.next': '下一页',
    'work.copyApi': '复制 API 链接', 'work.openApi': '打开 ↗', 'work.coverage': '连接世界各地',
    'work.coverageHint': '点击国家 / 地区，即可筛选上方列表。', 'work.viewAll': '查看全部', 'work.showLess': '收起',
    'work.apiTitle': '从代理列表，到你的应用。', 'work.apiHelp': '通过 API 自动获取代理列表，支持 JSON 和 TXT 格式，无需申请密钥。',
    'work.apiDocs': '查看 API 文档', 'work.poolHelp': '根据你的 IP，分配固定的代理池。',
    'work.sourceDetails': '查看来源 ↗', 'work.snapshotNote': '可用状态基于最近一次检测，实际连接情况可能变化。',
    'work.uniqueCount': '{n} 个独立 IP 地址', 'work.poolShare': '占当前代理池的 {n}%',
    'work.sources': '最近一次更新：{total} 个来源中有 {ok} 个响应成功', 'work.allProtocols': '全部协议',
    'work.searchChip': '搜索：{q}', 'work.removeFilter': '移除筛选：{label}',
    'work.selectedCount': '已选择 {n} 条代理', 'work.resultCount': '找到 {n} 条代理',
    'work.selectedHint': '复制和导出仅包含已勾选的代理。', 'work.copySelected': '复制已选',
    'work.copyAddress': '复制 {address}', 'work.selectAddress': '选择 {address}', 'work.unmeasured': '未测量',
    'work.noMatches': '没有符合条件的代理', 'work.noMatchesHint': '试试其他国家或协议，也可以清空筛选后重新选择。',
    'work.noData': '当前快照暂无代理', 'work.noDataHint': '请在下一次代理池更新后刷新查看。',
    'work.range': '第 {start}–{end} 条，共 {total} 条', 'work.filterCountry': '筛选{country}的代理', 'work.noCountries': '暂无国家 / 地区信息。',
    'work.copyFailed': '复制失败，请重试或使用导出功能。', 'work.downloaded': '已导出 {n} 条代理，格式为 {format}。',
    'work.loadFailed': '代理数据加载失败', 'work.loadFailedHint': '请检查网络连接后重试。', 'work.retry': '重新加载',
    'work.snapshot': '最近一次更新', 'work.copiedCount': '已复制 {n} 条代理。', 'work.apiCopied': '已复制 API 链接。', 'work.filtersCopied': '已复制链接，打开即可恢复当前筛选。',
    'work.speed.fast': '高速 · 小于 1 秒', 'work.speed.medium': '中速 · 1–3 秒', 'work.speed.slow': '较慢 · ≥ 3 秒', 'work.speed.unknown': '未测量',
    'work.anon.elite': '高匿', 'work.anon.anonymous': '匿名', 'work.anon.transparent': '透明', 'work.anon.unknown': '未知',
    'work.themeDark': '切换到深色模式', 'work.themeLight': '切换到浅色模式',
    'poolpage.title': '你的代理池，', 'poolpage.titleGrad': '随时准备连接。',
    'poolpage.lede': '根据你的 IP，从 {pools} 个共享池中分配一个。相同标识会分配到同一个池，池内代理随更新变化。也可以输入 IP 或自定义标识来选择。',
    'poolpage.sourcelabel.random': '浏览器标识（暂时无法检测公网 IP）',
    'api.heroTitle1': '简单的 API，', 'api.heroTitle2': '直接接入你的应用。'
  });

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
    const url = new URL(global.location.href);
    if (url.searchParams.has('lang')) {
      url.searchParams.set('lang', lang);
      global.history.replaceState(null, '', url);
    }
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
