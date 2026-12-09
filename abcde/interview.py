"""Low-specificity local assessments and a strict ceiling on clarification rounds."""

import re

MAX_QUESTIONS = 2
END = re.compile(
    r"直接.{0,6}(?:判断|诊断|结论)|给.{0,5}(?:初步判断|结论)|不.{0,3}(?:再问|追问)|先说结论|现在.{0,5}(?:判断|结论)"
)

# Each entry distinguishes a reported symptom from an established cause.
GUIDE = {
    "insomnia": (
        "睡眠困难，中医通常称为“不寐”",
        "是躺下后很难入睡，还是睡着后容易醒？",
        "记下入睡时间、夜醒次数和白天精力；如果已持续数周或妨碍日常生活，可预约全科或睡眠门诊。",
    ),
    "gerd": (
        "反流样症状，中医可归入“吞酸”",
        "酸水上涌主要发生在饭后或躺下时吗？",
        "先记录发作与进餐、平卧的关系，餐后避免立即躺下。反复发作可看消化科；出现吞咽困难或黑便应尽快就医。",
    ),
    "constipation": (
        "排便困难，属于便秘症状",
        "是粪便干硬，还是大便不硬却很难排出？",
        "记录频率、便质和近期用药。若出现持续剧烈腹痛、呕吐或停止排气，请及时急诊。",
    ),
    "tinnitus": (
        "耳鸣症状",
        "听力有突然下降吗？",
        "如果听力突然下降，今天就去耳鼻喉科；反复或单侧持续耳鸣也值得安排听力检查。",
    ),
    "dizzinessandvertigo": (
        "头晕或眩晕症状",
        "是周围在转，还是站起来时眼前发黑？",
        "发作时先坐下，暂时避免开车；若突然走不稳、说话不清或一侧无力，立即急诊。",
    ),
    "cough": (
        "咳嗽症状",
        "咳嗽时有痰吗？",
        "记录病程和体温；若气促、咳血或明显加重，尽快就医。",
    ),
    "gas": (
        "腹胀或肠鸣",
        "排气后会缓解吗？",
        "记录和进餐、排便的关系；伴持续呕吐、剧痛或不能排气时及时就医。",
    ),
    "diarrhea": (
        "腹泻症状，中医常称“泄泻”",
        "今天大约排了几次稀便？",
        "关注饮水和尿量，若便血、尿量明显减少或无法饮水应尽快就医。",
    ),
    "nauseaandvomiting": (
        "恶心或呕吐症状",
        "现在能喝下水并留住吗？",
        "如果喝不进水、明显少尿或呕吐持续，请尽快就医。",
    ),
    "rhinitis": (
        "鼻塞症状",
        "是两边轮流堵，还是一直只有一侧堵？",
        "记录单侧或双侧、是否伴发热；持续单侧堵塞建议耳鼻喉科检查。",
    ),
    "headache": (
        "头痛症状",
        "这次头痛从开始到最痛用了多久？",
        "若突然出现从未有过的剧烈头痛或出现肢体无力，立即急诊；反复头痛可记录诱因并预约面诊。",
    ),
}


def finished(history, text, requested):
    return (
        requested
        or bool(END.search(text))
        or sum(bool(t["followup"]) for t in history) >= MAX_QUESTIONS
        or any(t.get("phase") in ("assessment", "urgent") for t in history)
    )


def local(matched, history, current, finish):
    if not matched:
        return (
            "assessment" if finish or history else "ask",
            "目前能确定的是你有不适，已有描述还不能把它定位到具体病因。"
            + (
                "面诊时先说明最明显的不适、起病时间和近期变化，医生可据此决定检查。"
                if finish or history
                else ""
            ),
            "" if finish or history else "现在最困扰你的具体感觉是什么？",
        )
    _, terms, topic, _, _ = matched[0]
    label, question, plan = GUIDE.get(
        topic,
        (
            "与“" + terms.split()[0] + "”相关的症状",
            "这种感觉最早是什么时候出现的？",
            "记录发作时间和诱因；持续、加重或影响生活时安排全科面诊。",
        ),
    )
    patient = " ".join([t["patient"] for t in history] + [current])
    if topic == "insomnia":
        if re.search("夜醒|容易醒|易醒|醒来.*难|半夜醒", patient) or (
            history and "睡着后容易醒" in history[-1]["followup"] and "后者" in current
        ):
            label = "以睡眠维持困难为主的不寐表现"
        elif re.search("入睡难|很难入睡|很久.{0,4}睡着", patient) or (
            history and "睡着后容易醒" in history[-1]["followup"] and "前者" in current
        ):
            label = "以入睡困难为主的不寐表现"
        if label.startswith("以"):
            question = "白天的精神或注意力受到了多大影响？"
    relevant = next(
        (m.group(0) for m in [re.search(matched[0][0], patient)] if m), None
    )
    why = "你提到了“" + relevant + "”，" if relevant else "根据目前描述，"
    close = (
        finish
        or bool(history)
        or (topic == "gerd" and re.search("饭后|餐后|躺下|平卧", patient))
    )
    if close:
        summary = why + "目前更符合" + label + "。\n\n" + plan
        if re.search("越来越|明显加重", current):
            summary += " 症状正在加重，建议尽快安排面诊。"
        return "assessment", summary, ""
    return "ask", why + "我先按" + label + "来理解。", question
