<h1 align="center">AbcdE 医典研究室</h1>
<p align="center">检索古籍、追查异名、回到原文。</p>
<p align="center"><a href="README.md">English</a> &nbsp; / &nbsp; <a href="README.zh-CN.md">简体中文</a></p>

AbcdE 是面向中医文献研究的本地 Agent。可以问“《难经》第一难如何解释独取寸口？”，检查它实际使用了哪些工具，再点击每项回答下的引文按钮，对照原文和固定版本来源。本项目是 2026 年的开源重构。

![真实查询与引文](assets/workbench.png)

## 本地运行

需要 Python 3.12 或更高版本。Windows PowerShell 7 下执行：

```powershell
git clone https://github.com/kz0321/AbcdE_Agent.git
cd AbcdE_Agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/verify_corpus.py
$env:DEEPSEEK_API_KEY = Read-Host -MaskInput 'DeepSeek key'
python -m abcde
```

打开 [本地工作台](http://127.0.0.1:8788/)。目录和原文可离线浏览；模型查证需要有效密钥，问题和本次命中的原文片段会提交给 DeepSeek。密钥通过环境变量传入，项目不会自动加载 `.env`。默认模型为 `deepseek-flash`，可用 `DEEPSEEK_MODEL` 修改。缓存位置由 `ABCDE_HOME` 指定。

## 数据

默认馆藏将八部医籍的 **155 个固定页面修订**完整随仓库发布，包括全量页面源码和 **8,455 个检索段落**。读者可以复核来源、页版本及哈希。范围覆盖《黄帝内经》《难经》《神农本草经》《伤寒论》《金匮要略》《脉经》《温病条辨》《本草纲目》的选定数字版本，各版本校订程度不同。

两套扩展资料支持完整导入：

本次已完成全量构建。TCMOC 的 701 个文件生成 112,975 段，ModelScope 的 67,234 条记录生成 402,704 段。加上核心馆藏，本地共可查 **524,134 个段落条目**；这一数字按来源分别计数，包含不同版本的重叠文字。[构建报告](data/build-report.json) · [扩展资料真实调用检查](evaluation/extended-check.json)

```powershell
# 如系统盘空间紧张，先将 ABCDE_HOME 指向其他盘。启动应用和构建时应使用同一路径。
python scripts/fetch_extended.py
```

构建器核验 TCMOC 全部 701 个文件及 ModelScope 全量 JSON 的摘要，分段并建立本地检索库。完成后刷新页面，勾选“加入扩展文献”。TCMOC 引文定位到固定提交文件；ModelScope 引文记录数据集、原始记录号及段落序号。此类现代语料的出版来源常不详，界面将其与古籍原文分开标注。[完整来源和许可](data/README.md)

## 方法与评测

核心馆藏使用中文简繁归一、BM25、在馆藏上训练的 96 维 LSA 向量和 RRF 排名融合。术语表连通古名、现代名及英文检索词。Agent 每轮选择查术语、检索或读上下文，得到证据后生成回答。每一条回答必须附已读段落的逐字引文；引文校验不等于对解释本身的专家审核。系统的适用范围是文献检索与研读。

20 道自建问题实际运行三种模式，共 60 次。16 道有出处的问题中，普通单轮、单轮术语扩展、多步 Agent 的最终引文分别有 **10、14、14 道**命中全部预设来源标记。4 道无依据问题三组均拒答。[评测记录与局限](evaluation/README.md)

**开源归属**：代码采用 AGPL-3.0-or-later。古籍数字文本、术语表和外部语料的许可单独列示。技术思路来自 Khoj Research Lab，桌面工作台参考 desktop-agent-ui，仓库展示参考 OpenHarness。[上游项目](THIRD_PARTY_NOTICES.md)
