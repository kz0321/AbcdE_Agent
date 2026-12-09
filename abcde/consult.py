"""Patient intake. Medical education and care navigation, with no external free-text transfer."""

import os
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from xml.etree import ElementTree as ET

import requests
from bs4 import BeautifulSoup

from .library import norm
from .interview import finished, local

# Input aliases, local literature terms, public MedlinePlus topic, TCM interview, next question.
TOPICS = [
    (
        "(?:很久|好久).{0,4}睡着|睡不着|睡不著|失眠|睡不好|睡不踏实|易醒|早醒|难入睡|入睡难",
        "不寐 不得眠",
        "insomnia",
        "中医问诊常用“不寐”描述入睡或维持睡眠困难；还要区分入睡慢、夜间易醒和早醒。",
        "大约持续几周？每周几晚？白天是否困倦，最近是否开始服药或增加咖啡因？",
    ),
    (
        "排便难|便秘|大便干|大便硬|解不出|拉不出|解一次大号|排不出大便",
        "大便难 大便秘",
        "constipation",
        "中医问诊会区分大便干硬与便意明显却无力排出。两者需要追问的伴随症状不同。",
        "上次排便是什么时候？能排气吗？有没有腹痛、呕吐或血便？",
    ),
    (
        "反酸|烧心|酸水|嘴里冒酸",
        "吞酸 吐酸",
        "gerd",
        "这类主诉可从中医所说的“吞酸”问起，尤其要了解与进食、平卧和嗳气的关系。",
        "持续多久了？是餐后或躺下更明显吗？有没有吞咽困难、黑便或体重下降？",
    ),
    (
        "耳鸣|耳朵.{0,5}嗡|耳.{0,3}响声",
        "耳鸣 耳中鸣",
        "tinnitus",
        "耳中持续有声可归入“耳鸣”主诉；起病快慢、单侧或双侧以及听力变化对就医判断很重要。",
        "是一边还是两边？听力有没有突然下降？如有突发听力下降，请今天就医。",
    ),
    (
        "眩晕|头晕|眼前.{0,8}转|天旋地转",
        "目眩 头眩",
        "dizzinessandvertigo",
        "“眩晕”问诊先要区分天旋地转、站起时发黑和走路不稳。",
        "每次多久？是否随体位变化？有新发的言语不清、肢体无力或走路困难吗？",
    ),
    (
        "咳嗽|咳痰|一直咳|干咳",
        "咳嗽 咳逆",
        "cough",
        "中医问诊会进一步区分干咳和有痰的咳嗽，并了解昼夜变化。",
        "咳了几天？有没有发热、喘、胸痛或咳血？",
    ),
    (
        "肚子胀|腹胀|肚子鼓|肚子.{0,4}咕噜",
        "腹满 肠鸣",
        "gas",
        "中医问诊常从“腹满”“肠鸣”区分胀感和肠鸣音，再问与饮食和排便的关系。",
        "是餐后更明显吗？排便或排气后会缓解吗？有无持续腹痛或呕吐？",
    ),
    (
        "拉肚子|腹泻|便稀|稀便|水样便",
        "泄泻 下利",
        "diarrhea",
        "中医常从“泄泻”问起，需了解次数、便质、腹痛和饮食变化。",
        "一天几次？还能喝水、正常小便吗？是否发烧或便中有血？",
    ),
    (
        "恶心|想吐|作呕|吐了|呕吐|干呕",
        "呕吐 干呕",
        "nauseaandvomiting",
        "中医问诊会辨别只有恶心、干呕还是确实吐出食物，并询问与进食的关系。",
        "持续多久了？能留住水吗？有没有剧烈腹痛或呕血？",
    ),
    (
        "鼻塞|鼻子堵|鼻子不通|鼻子.{0,2}堵",
        "鼻塞 鼻窒",
        "rhinitis",
        "中医问诊会区分单侧或双侧鼻塞，并询问鼻涕、气味变化与发作时段。",
        "持续多久了？是否伴面部疼痛、发热、喷嚏或眼睛发痒？",
    ),
    (
        "头痛|头疼|脑袋疼",
        "头痛 头风",
        "headache",
        "“头痛”问诊通常要了解部位、性质、诱因和伴随症状。",
        "是新出现的吗？多快达到最痛？有没有发热、颈部僵硬或肢体无力？",
    ),
    (
        "睡着.{0,12}汗|夜里.{0,6}出汗|盗汗|坐着.{0,5}出汗|也会冒汗",
        "盗汗 自汗",
        "sweat",
        "中医问诊会区分睡着后出汗和清醒时不活动也出汗。出汗并非某一证型独有。",
        "是夜间为主吗？最近有发热、体重下降或新用药吗？",
    ),
    (
        "叹.{0,3}气|长吁短叹",
        "太息 善太息",
        "stress",
        "反复叹气可从古籍所说的“太息”问起；还需区分心情变化和呼吸不畅。",
        "在休息或活动时更明显？是否真的觉得气不够用？",
    ),
    (
        "容易饿|很快又饿|总是饿",
        "善饥 消谷",
        "bloodglucose",
        "中医问诊会记录饮食后多久又有饥饿感。还需留意口渴、尿量和体重，以便医生判断是否需要检查血糖。",
        "最近体重有变化吗？有没有比往常更口渴、小便更多？",
    ),
    (
        "口苦|嘴里发苦|嘴巴苦",
        "口苦 口中苦",
        "tasteandsmelldisorders",
        "中医会把口苦连同进食时间、反酸和口干一起询问，单凭口苦不能判断病因。",
        "是清晨还是餐后明显？最近有反酸、口腔不适或新用药吗？",
    ),
    (
        "手脚.{0,4}(?:凉|冰冷)|手.{0,5}脚.{0,5}冰凉",
        "手足冷 手足寒",
        "raynaudsdisease",
        "手脚发冷需要先区别遇冷后的短暂变化和持续、单侧的异常；不能据此直接判断为阳虚。",
        "两侧是否对称？指尖是否变白、变紫或疼痛？",
    ),
    (
        "嘴巴.{0,4}干|口干|舌头.{0,3}干",
        "口干 舌燥",
        "drymouth",
        "中医问诊会把口干与实际饮水量、是否夜间更重分别记录，也需了解药物影响。",
        "最近用药、饮水或尿量有什么变化？",
    ),
]
URGENT = re.compile(
    r"胸痛|胸口.{0,8}(?:疼|痛|压|紧|闷)|喘不过气|呼吸困难|透不过气|无法呼吸|说不出整句|嘴唇发紫|口角歪|半边.{0,5}(?:无力|麻木)|(?:突然|突发).{0,8}(?:说不清|言语不清|无力|剧烈头痛)|雷击样头痛|昏迷|失去意识|呕血|吐血|大量出血|要自杀|想自杀|chest pain|cannot breathe|can't breathe"
)
NEG = re.compile(r"(?:没有|没出现|无|否认|并无|未出现|不伴)(?:明显|持续|任何)?$")


def affirmed(pattern, text):
    return any(
        not NEG.search(text[max(0, m.start() - 8) : m.start()])
        for m in re.finditer(pattern, text)
    )


def web_topic(topic):
    # Fixed vocabulary only; prefer the exact MedlinePlus topic URL when available.
    query = {
        "raynaudsdisease": "cold hands",
        "bloodglucose": "blood glucose",
        "sweat": "sweat",
        "gerd": "gastroesophageal reflux",
        "dizzinessandvertigo": "dizziness and vertigo",
        "nauseaandvomiting": "nausea and vomiting",
    }.get(topic, topic)
    url = "https://wsearch.nlm.nih.gov/ws/query?" + urlencode(
        {"db": "healthTopics", "term": query, "retmax": 3, "rettype": "brief"}
    )
    try:
        resp = requests.get(url, timeout=(3, 7))
        resp.raise_for_status()
        content = resp.content
    except requests.ConnectionError:
        # Some Windows networks negotiate this endpoint only with the native TLS stack.
        native = (
            Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32" / "curl.exe"
        )
        if os.name != "nt" or not native.is_file():
            raise
        try:
            content = subprocess.run(
                [
                    str(native),
                    "-q",
                    "--fail",
                    "--silent",
                    "--show-error",
                    "--max-time",
                    "12",
                    "--proto",
                    "=https",
                    url,
                ],
                check=True,
                capture_output=True,
                timeout=14,
                creationflags=subprocess.CREATE_NO_WINDOW,
            ).stdout
        except (subprocess.SubprocessError, OSError) as exc:
            raise requests.ConnectionError("Health source unavailable") from exc
    for doc in ET.fromstring(content).findall("./list/document"):
        url = doc.get("url", "")
        loc = urlsplit(url)
        if loc.scheme != "https" or loc.netloc != "medlineplus.gov":
            continue

        def field(key, doc=doc):
            raw = doc.findtext(f"content[@name='{key}']") or ""
            return " ".join(BeautifulSoup(raw, "html.parser").stripped_strings)

        title, summary = field("title"), field("FullSummary")
        if (
            title
            and summary
            and (loc.path == f"/{topic}.html" or query.lower() in title.lower())
        ):
            return {"title": title, "url": url, "excerpt": summary[:500]}
    return None


def consult(
    lib,
    text,
    emit,
    stop,
    online=True,
    extended=False,
    fetch=None,
    personalize=False,
    model=None,
    history=(),
    finalize=False,
):
    start = time.monotonic()

    def event(tool, detail):
        if stop.is_set():
            raise InterruptedError
        emit(
            {
                "type": "tool",
                "tool": tool,
                "detail": detail,
                "seconds": round(time.monotonic() - start, 2),
            }
        )

    # Evaluate each turn separately before retrieval or any outbound connection.
    if not history and "\n补充：" in text:
        *previous, text = text.split("\n补充：")
        history = [
            {"patient": v, "summary": "", "followup": "", "phase": "ask"}
            for v in previous
        ]
    finish = finished(history, text, finalize)
    q = norm(" ".join([t["patient"] for t in history] + [text]))
    # Never scan assistant questions as if the patient had endorsed their symptoms.

    event("triage", "检查明确提到的危险信号")
    prior = norm(history[-1]["followup"]) if history else ""
    yes = bool(re.fullmatch(r"(?:是|有|有的|是的|对|会)[。！! ]*", norm(text).strip()))
    positive_reply = (
        yes
        and bool(URGENT.search(prior))
        and not re.search(r"还是|或者|没有|不伴", prior)
    )
    abrupt_headache = (
        "头痛" in prior
        and "最痛" in prior
        and bool(re.search(r"瞬间|一瞬|立刻|突然|几秒|一秒", text))
    )
    if affirmed(URGENT, q) or positive_reply or abrupt_headache:
        return {
            "status": "consult",
            "urgency": "urgent",
            "phase": "urgent",
            "summary": (
                "胸痛或明显气促可能涉及心脏、肺部急症。"
                if re.search(r"胸痛|胸口|气促|喘不过气|呼吸困难", q)
                else "这些表现首先需要排查急症。"
            )
            + "若症状正在发生、刚发生或反复出现，请立即联系当地急救（中国大陆拨 120），不要独自驾车，也不要等待在线辨证。",
            "followup": "",
            "claims": [],
            "web": [],
            "web_status": "已跳过检索，优先求助。",
        }
    matched = [t for t in TOPICS if affirmed(t[0], q)][:2]
    claims, web = [], []
    for _, terms, topic, _, _ in matched:
        passages = lib.search(terms, 6, dense_query=q)
        if extended:
            passages += lib.extended_search(terms, 2)
        event(
            "search", f"核心馆藏 BM25 + 中文 BGE / {terms} / {len(passages)} 个候选段落"
        )
        # Display only the historical symptom term, never turn a historical recipe into advice.
        for row in passages:
            raw = row["text"]
            marker = next((term for term in terms.split() if term in norm(raw)), None)
            if marker:
                pos = norm(raw).find(marker)
                quote = raw[pos : pos + len(marker)]
                if norm(quote) != marker:
                    continue
                claims.append(
                    {"claim": "古籍症状用语参考", "quote": quote, "evidence": row}
                )
                break
        if online:
            try:
                ref = (fetch or web_topic)(topic)
            except (requests.RequestException, ET.ParseError):
                ref = None
            if ref:
                web.append(ref)
            event(
                "web",
                "MedlinePlus / "
                + topic
                + (" / 已读取" if ref else " / 未获得可用页面"),
            )
    phase, summary, followup = local(matched, history, text, finish)
    result = {
        "status": "consult",
        "urgency": "undetermined" if matched else "uncertain",
        "phase": phase,
        "summary": summary,
        "followup": followup,
        "claims": claims,
        "web": web,
        "web_status": (
            "已读取公开健康资料，供了解相关症状。"
            if web and len(web) == len(matched)
            else "部分健康资料未取回；请勿将来源缺失理解为风险较低。"
            if web
            else "未获得可用的联网资料，当前仅提供本地信息。"
            if online
            else "本次未联网。"
        ),
    }

    if personalize:
        from .patient_model import synthesize

        event("model", "整理主诉、追问及本次可用资料")
        try:
            obj = synthesize(
                text,
                result,
                stop,
                history=history,
                finish=finish,
                **({"call": model} if model else {}),
            )
        except (ValueError, requests.RequestException, TypeError, IndexError, KeyError):
            result["model_status"] = "模型未返回可用结果，以下仅为本地提示。"
        else:
            if obj["urgency"] == "emergency":
                result.update(
                    phase="urgent",
                    urgency="urgent",
                    summary="请立即联系当地急救（中国大陆拨 120），不要独自驾车。\n\n"
                    + obj["impression"]
                    + " "
                    + obj["basis"],
                    followup="",
                    claims=[],
                    web=[],
                )
            else:
                phase = obj["phase"]
                prefix = "建议尽快面诊。" if obj["urgency"] == "prompt" else ""
                parts = [obj["impression"]]
                if phase == "assessment":
                    parts.extend(
                        [
                            obj["basis"],
                            (
                                prefix
                                if prefix
                                and not re.search(
                                    "面诊|就医|就诊|急诊|门诊", obj["next_step"]
                                )
                                else ""
                            )
                            + obj["next_step"],
                        ]
                    )
                result.update(
                    phase=phase,
                    urgency=obj["urgency"],
                    summary="\n\n".join(parts),
                    followup=obj["question"].strip() if phase == "ask" else "",
                )
    return result
