<p align="center"><img src="web/mark.svg" width="64" alt="AbcdE"></p>
<h1 align="center">AbcdE 中医问诊助手</h1>
<p align="center">从患者主诉开始，结合中医文献与现代健康资料，给出初步问诊方向。</p>
<p align="center"><a href="README.md">English</a> / <a href="README.zh-CN.md">简体中文</a></p>

描述不适、补充起病时间或诱因，查看下一步需要厘清的问题。系统先检查部分急症信号，再按症状主题检索本地古籍，并按标准主题从美国国家医学图书馆 MedlinePlus 读取现代健康资料。在线资料只收到标准主题词；每轮默认将本次对话和相关摘录发送给 DeepSeek。没有模型密钥时，基础问诊使用预设症状主题和追问，覆盖有限；未识别急症信号不能排除急病。尚未经过临床验证，不能用于确诊、开方或调整用药。问诊工作台支持多会话、文本笔记导入、症状手记、逐轮来源和主动导出。会话和草稿保存在当前浏览器，刷新后可继续。清除站点数据会清空记录。

**🏡 封面**

![AbcdE 封面，含「开始问诊」按钮](assets/welcome.png)

模型问诊会读取当前会话中患者和助手的完整问答，能够结合上一轮问题理解“前者”“没有”等简短回答。首轮按主诉安排剩余追问，后续根据新信息删减、调整顺序。每轮可直接点选与问题对应的回答，也可自己输入。信息足够时模型直接给出辨证结论与方药建议；最多追问五次，第五次答完由服务端强制收束。之后可以继续补充，更新同一份判断。结论区分症状层面的判断、可能病因与证型倾向；证据不足时会说明尚待区分的具体问题。回答解释治法；线索匹配且能逐字核对出处时，补充经典方义和适用条件。急症信号优先分流。模型服务不可用时，改用有限的本地症状规则。

## 🚀 本地运行

需要 Python 3.12 或更高版本。Windows PowerShell 7 下执行：

```powershell
git clone https://github.com/kz0321/AbcdE_Agent.git
cd AbcdE_Agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/verify_corpus.py
# 可选，仅用于模型辅助分析
# $env:DEEPSEEK_API_KEY = Read-Host -MaskInput 'DeepSeek key'
python -m abcde
```

首次启动会从固定版本的 ModelScope 镜像下载并逐文件校验 [BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5) 并在本地为 8,455 段古籍编码，CPU 上需数分钟。已有完整模型可在启动前设置 `$env:ABCDE_BGE_MODEL_DIR = 'D:\models\bge-small-zh-v1.5'`。也可从 [ModelScope 镜像](https://modelscope.cn/models/AI-ModelScope/bge-small-zh-v1.5) 获取相同权重与分词文件。索引缓存在 `ABCDE_HOME` 中；设置本地模型路径后，复用缓存和查询都可离线运行。模型缺失或权重校验失败时会报错。

打开 [AbcdE 首页](http://127.0.0.1:8788/)并点击「开始问诊」，也可以直达[问诊工作台](http://127.0.0.1:8788/consult/)。日常问诊默认结合本地馆藏、扩展索引、联网资料与模型分析。模型合成需要有效密钥，当前会话主诉及相关引用将提交给 DeepSeek。密钥通过环境变量传入，项目不会自动加载 `.env`。默认模型为 `deepseek-flash`，可用 `DEEPSEEK_MODEL` 修改。缓存位置由 `ABCDE_HOME` 指定。

**💬 今日问诊**

![今日问诊工作台，含症状输入框和常见主诉](assets/consult.png)

[患者口语检索实验](evaluation/symptom-benchmark.md) / [问诊回答界面](assets/consult-answer.png) / [手机界面](assets/consult-mobile.png)

## 📚 数据

默认馆藏将八部医籍的 **155 个固定页面修订**完整随仓库发布，包括全量页面源码和 **8,455 个检索段落**。读者可以复核来源、页版本及哈希。范围覆盖《黄帝内经》《难经》《神农本草经》《伤寒论》《金匮要略》《脉经》《温病条辨》《本草纲目》的选定数字版本，各版本校订程度不同。

两套扩展资料支持完整导入：

本次已完成全量构建。TCMOC 的 701 个文件生成 112,975 段，ModelScope 的 67,234 条记录生成 402,704 段。加上核心馆藏，本地共可查 **524,134 个段落条目**；这一数字按来源分别计数，包含不同版本的重叠文字。[构建报告](data/build-report.json) · [扩展资料真实调用检查](evaluation/extended-check.json)

```powershell
# 如系统盘空间紧张，先将 ABCDE_HOME 指向其他盘。启动应用和构建时应使用同一路径。
python scripts/fetch_extended.py
```

构建器核验 TCMOC 全部 701 个文件及 ModelScope 全量 JSON 的摘要，并为所有段落建立 BM25 和 BGE 索引。已有 `extended.sqlite` 时，用同一个 `ABCDE_HOME` 运行 `python -m abcde.extended`，即可使用现有语料构建混合索引，也可以继续中断的向量编码。两个索引建成后，工作台会自动检索扩展馆藏。TCMOC 引文定位到固定提交文件，ModelScope 引文记录数据集、原始记录号和段落序号。[完整来源和许可](data/README.md)

## 📊 方法与评测

核心馆藏、TCMOC 和 ModelScope 都使用 SQLite BM25 与中文 BGE 双路检索，再用 RRF 合并各检索范围内两路的前 160 段。问诊模式让 BGE 读取患者的原始主诉，BM25 使用匹配到的中医症状词。术语表连通古名、现代名及英文检索词。Agent 每轮选择查术语、检索或读上下文，得到证据后生成回答。每一条回答必须附已读段落的逐字引文；引文校验不等于对解释本身的专家审核。上述引文核验和旧评测针对保留的研究后端，患者界面仅提供问诊。

此前的 LSA 版本针对 20 道自建问题实际运行三种模式，共 60 次。16 道有出处的问题中，普通单轮、单轮术语扩展、多步 Agent 的最终引文分别有 **10、14、14 道**命中全部预设来源标记。4 道无依据问题三组均拒答。[评测记录与局限](evaluation/README.md)

**开源归属**：代码采用 AGPL-3.0-or-later。古籍数字文本、术语表和外部语料的许可单独列示。技术思路来自 Khoj Research Lab，桌面工作台参考 desktop-agent-ui，仓库展示参考 OpenHarness。[上游项目](THIRD_PARTY_NOTICES.md)
