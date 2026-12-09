#!/usr/bin/env python3
"""Static checker for reference-locked realistic video prompts.

Reads one UTF-8 prompt text file and reports which of the 13 base modules and
the 4 extension modules (performance, voice, spatial axis, contact geometry) are
present plus rule findings (adult declaration, freeze/slow words, shot structure:
one-shot lock or multi-shot hard cuts with shot labels and a same-side camera axis,
negative object words, blank surfaces, duration and audio limits, platform
reference syntax and counts, and in the default 原文密度 mode: body length, segment
length, per-segment state restatement, sub-second beats and the closing summaries).
Read-only, no network, stdlib only.

Exit codes: 0 = no error-level finding, 1 = at least one error finding,
2 = usage or file problem.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, asdict
from pathlib import Path

PLATFORMS = {
    # duration: official integer range of one generation (seconds)
    # audio: per-clip range of uploaded reference audio, None = not documented
    "seedance-2.5": {"duration": (4, 30), "audio": (2, 30), "audio_total": 30,
                     "max": {"image": 30, "video": 10, "audio": 10}, "total": None,
                     "prompt_chars": None, "timestamps": "integer"},
    "seedance-2.0": {"duration": (4, 15), "audio": (2, 15), "audio_total": 15,
                     "max": {"image": 9, "video": 3, "audio": 3}, "total": None,
                     "prompt_chars": None, "timestamps": "none"},
    "kling-3.0": {"duration": (3, 15), "audio": None, "audio_total": None,
                  "max": {"image": 7, "video": 1, "audio": 0}, "total": None,
                  "prompt_chars": 3072, "prompt_soft": 2500, "timestamps": "unverified"},
    "kling-4.0": {"duration": (3, 30), "audio": None, "audio_total": None,
                  "max": {"image": 15, "video": 5, "audio": 0}, "total": 15,
                  "prompt_chars": 11000, "timestamps": "segments"},
    "happywan": {"duration": (2, 45), "audio": (2, 45), "audio_total": 45,
                 "max": {"image": 50, "video": 10, "audio": 10}, "total": 70,
                 "prompt_chars": 25000, "timestamps": "unverified"},
}

AUDIO_NOTE = {
    "kling-3.0": "kling-3.0 官方输入类型里没有音频文件，上传歌曲或台词作参考 unverifiable；对口型建议换 seedance-2.5 或 happywan",
    "kling-4.0": "kling-4.0 官方只支持音色（voice_id）参考，写明不支持上传背景音乐或音效；歌曲对口型换 seedance-2.5 或 happywan，台词可逐字写进提示词",
}

DENSITY_FLOOR = 180      # chars per second, non-whitespace; writing target is 200-230
DENSITY_TARGET = (200, 230)
SEGMENT_MAX_SECONDS = 3.0
DENSITY_ALIASES = {"original": "original", "原文密度": "original", "compact": "compact", "精简": "compact"}
ENDING_CUES = ("整段", "整体", "结尾", "最后", "全程", "声音", "一致性", "收尾")
SUB_WINDOW_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[–—\-~～至到]\s*(\d+(?:\.\d+)?)\s*秒")
SEG_FACETS = {
    "灯光与环境": ["灯", "光", "曝光", "偏色", "噪点", "溢光", "阴影", "反光"],
    "机位与取景": ["机位", "拍摄者", "手机", "镜头", "取景", "构图", "漂移", "手持", "画面"],
    "手持道具": ["握", "拿", "持", "端", "捧", "举", "托", "夹", "抓", "麦克风", "竹签", "杯"],
    "服装与布料": ["衣", "裤", "裙", "袖", "布料", "下摆", "领口", "开衫", "卫衣", "毛衣", "外套", "T恤", "衬衫", "裤腿", "帽子"],
    "微动作": ["眨", "呼吸", "起伏", "微", "轻轻", "手指", "点头", "摩挲", "漂移", "颤", "偶尔", "眯"],
    "声音或口型": ["音频", "口型", "声", "唱", "歌", "台词", "音节", "节拍", "重拍", "嘴唇", "吆喝", "说话"],
}
SEG_BODY_PARTS = {
    "头": ["头", "脸", "下巴", "脖", "颈", "额"], "视线": ["视线", "眼", "目光", "看向", "望向"],
    "嘴": ["嘴", "唇", "牙", "口型"], "肩": ["肩"], "手": ["手", "指", "臂", "腕"],
    "腿": ["腿", "脚", "膝", "步", "腰", "背", "坐"],
}

MODULE_NAMES = {
    1: "音频锁", 2: "总规格", 3: "设备画质", 4: "人物身份", 5: "身材与姿态",
    6: "服装", 7: "场景", 8: "灯光时间表", 9: "道具参数化", 10: "机位",
    11: "时间轴分段", 12: "声音", 13: "收尾总锁",
    14: "表演状态", 15: "发声与台词", 16: "空间坐标与摄影轴线", 17: "接触几何",
}

# Shot structure: 一镜到底 (one continuous take) or 多镜头硬切 (hard cuts between shots).
STRUCTURE_ALIASES = {"auto": "auto", "oneshot": "oneshot", "一镜到底": "oneshot",
                     "multishot": "multishot", "多镜头硬切": "multishot", "多镜头": "multishot"}
# Multi-shot length floor: fixed front and closing sections plus timeline chars per second.
# Measured samples: 21 s one-take ~2100 fixed + ~105/s timeline; 45 s multi-shot ~2590 fixed + ~106/s timeline.
MULTI_FIXED_FLOOR = 1500
MULTI_PER_SECOND_FLOOR = 95
MULTI_TARGET = "约 2000–2600 字的前置段与结尾段 + 时间轴每秒约 105–130 字"
MULTI_SEGMENT_MAX_SECONDS = 4.0
KLING30_MAX_SHOTS = 6
CUT_MARK_RE = re.compile(r"硬切|(?<!硬)切至|(?<!硬)切回")
MULTI_WORDS = ["硬切", "多镜头", "分镜头"]
SHOT_SIZE_WORDS = ["全景", "中景", "近景", "特写", "中近景", "中远景", "远景", "局部镜头", "双人镜头", "过肩",
                   "低机位", "高机位", "俯拍", "仰拍"]
SHOT_CONTINUE_WORDS = ["镜头保持", "镜头维持", "镜头继续", "镜头停留", "摄影机持续", "摄影机保持", "摄影机轻微",
                       "摄影机跟随", "保持相同", "沿用", "跟随", "同一景别", "同一机位"]
AXIS_WORDS = ["轴线", "同一侧", "空间基准", "空间坐标", "180度", "越轴", "同侧机位"]
FRAME_POS_WORDS = ["画面左", "画面右", "画面上", "画面下", "画面中央", "画面中间", "画面最右", "画面最左",
                   "左上", "右上", "左下", "右下", "偏右", "偏左", "朝左", "朝右"]
LOOK_WORDS = ["曝光", "色调", "颗粒", "锐度", "景深", "暗部", "虚化", "皮肤纹理", "影调", "对比度", "饱和"]
PERFORMANCE_WORDS = ["表演", "表情", "神情", "眼神", "醉态"]
VOICE_WORDS = ["嗓音", "音色", "音量", "气声", "发声", "语气", "语调", "咬字", "鼻音", "声线"]
DIALOGUE_RE = re.compile(r"(?:说|道|问|低语|呢喃|恳求声|喊|念|答)[^“\"\n]{0,6}[：:]\s*[“\"]")
CONTACT_WORDS = ["亲吻", "接吻", "吻", "拥抱", "相拥", "牵手", "额头相抵", "贴脸", "依偎"]
CONTACT_GEOMETRY_WORDS = ["对齐", "错开", "接触", "厘米", "上唇", "下唇", "重合", "朝左", "朝右", "朝上", "朝下",
                          "相对", "交叠", "贴合"]
TIME_POINT_RE = re.compile(r"(?:^|[。；，\n])\s*(\d+\.\d+)\s*秒(?:左右)?[，,：:]", re.M)

NEG_PREFIX = r"(?:不|没有|无|避免|禁止|别)"
FREEZE_WORDS = ["慢动作", "慢镜头", "顿帧", "冲击帧", "定格", "子弹时间", "升格", "画面静止",
                "slow motion", "slow-motion", "hit-stop", "hit stop", "impact frame", "freeze frame",
                "bullet time"]
CUT_WORDS = ["切到", "切镜", "镜头切换", "转场", "跳切", "下一个镜头", "cut to", "jump cut"]
ALLOWED_NEGATIVE = ["字幕", "背景音乐", "BGM", "bgm", "配乐", "音乐", "旁白", "音效", "水印", "人声以外",
                    "subtitle", "music", "watermark"]
ABSTRACT_WORDS = ["氛围感", "唯美", "高级感", "电影感", "梦幻", "治愈", "浪漫", "美好", "绝美", "震撼",
                  "大片感", "漂亮", "好看", "惊艳", "仙气", "氛围很"]
BODY_TERMS = ["纤细", "修长", "腰线", "曲线", "细腰", "小腹", "腰臀", "身材", "长腿", "腿长", "骨架"]
MINOR_TERMS = ["少女", "小女孩", "女孩", "男孩", "校服", "未成年", "学生妹", "萝莉", "幼"]
TEXT_SURFACES = ["屏幕", "书页", "书本", "本书", "杂志", "报纸", "白板", "显示器", "海报", "招牌", "菜单", "纸张", "便签", "黑板", "笔记本"]
BLANK_DECL = ["空白", "纯色", "无文字", "没有文字", "不显示文字", "模糊不可读", "画外", "画面外", "背对镜头",
              "只有光", "纯白", "纯黑", "亮光", "反光"]

KIND_CN = {"image": "图片", "video": "视频", "audio": "音频"}
KIND_REF_CN = {"image": "参考图", "video": "参考视频", "audio": "参考音频"}
CN_NUM = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


@dataclass
class Finding:
    code: str
    level: str  # error | warning | note
    module: str
    message: str


def cn_to_int(s: str) -> int | None:
    if s.isdigit():
        return int(s)
    if "十" in s:
        a, _, b = s.partition("十")
        tens = CN_NUM.get(a, 1) if a else 1
        ones = CN_NUM.get(b, 0) if b else 0
        if (a and a not in CN_NUM) or (b and b not in CN_NUM):
            return None
        return tens * 10 + ones
    if len(s) == 1 and s in CN_NUM:
        return CN_NUM[s]
    return None


def has_any(text: str, words) -> bool:
    return any(w in text for w in words)


def count_any(text: str, words) -> int:
    return sum(text.count(w) for w in words)


WINDOW_RE = re.compile(
    r"(?m)^[\s\[【(（]*(\d+(?:\.\d+)?)\s*(?:s|秒)?\s*[–—\-~～至到]\s*(\d+(?:\.\d+)?)\s*(?:s|秒)")
REF_PATTERNS = {
    "image": re.compile(r"@图片(\d+)|@图(\d+)|@Image\s?(\d+)|@image_(\d+)|(?<!@)图片\s?(\d+)(?![\d.])(?!\s*[秒sS])|(?<!@)图\s?(\d+)(?![\d.])(?!\s*[秒sS])|Image (\d+)"),
    "video": re.compile(r"@视频(\d+)|@Video\s?(\d+)|@video_(\d+)|(?<!@)视频\s?(\d+)(?![\d.])(?!\s*[秒sS])|Video (\d+)"),
    "audio": re.compile(r"@音频(\d+)|@Audio\s?(\d+)|@audio_(\d+)|\[音频(\d+)\]|(?<![@\[])音频\s?(\d+)(?![\d.])(?!\s*[秒sS])|Audio (\d+)"),
}


def find_windows(text: str):
    out = []
    for m in WINDOW_RE.finditer(text):
        a, b = float(m.group(1)), float(m.group(2))
        if b > a:
            out.append((a, b))
    return out


def find_refs(text: str):
    refs = {}
    for kind, rx in REF_PATTERNS.items():
        nums = set()
        for m in rx.finditer(text):
            n = next(g for g in m.groups() if g is not None)
            nums.add(int(n))
        refs[kind] = sorted(nums)
    return refs


def detect_duration(text: str) -> float | None:
    pats = [r"(?:生成|输出)一?段?约?\s*(\d+(?:\.\d+)?)\s*秒", r"(?:视频)?(?:总)?时长[为是：:\s约]*(\d+(?:\.\d+)?)\s*秒",
            r"(\d+(?:\.\d+)?)\s*秒[、，,\s]*(?:9:16|16:9|1:1|4:3|3:4|21:9|竖屏|横屏)"]
    for p in pats:
        m = re.search(p, text)
        if m:
            return float(m.group(1))
    return None


def sentence_around(text: str, idx: int) -> str:
    start = max(text.rfind(c, 0, idx) for c in "。！？\n") + 1
    ends = [e for e in (text.find(c, idx) for c in "。！？\n") if e != -1]
    end = min(ends) if ends else len(text)
    return text[start:end]


def explicit_adult(text: str) -> bool:
    ages = []
    for m in re.finditer(r"(\d{1,2}|[一二两三四五六七八九十]{1,3})\s*(?:岁|周岁)", text):
        v = cn_to_int(m.group(1))
        if v is not None:
            ages.append(v)
    return "成年" in text and bool(ages) and min(ages) >= 18


def split_segments(text: str):
    """Top-level time segments: (start, end, segment_text), plus the closing text after the last segment."""
    lines = text.split("\n")
    starts = []
    cur = None
    for i, ln in enumerate(lines):
        m = WINDOW_RE.match(ln)
        if not m:
            continue
        a, b = float(m.group(1)), float(m.group(2))
        if b <= a:
            continue
        if cur is not None and a >= cur[0] - 1e-9 and b <= cur[1] + 1e-9:
            continue
        cur = (a, b)
        starts.append((i, a, b))
    segs = []
    ending = ""
    for k, (i, a, b) in enumerate(starts):
        if k + 1 < len(starts):
            j = starts[k + 1][0]
        else:
            j = len(lines)
            for t in range(i + 1, len(lines)):
                if lines[t].strip().startswith(ENDING_CUES):
                    j = t
                    break
            ending = "\n".join(lines[j:])
        segs.append((a, b, "\n".join(lines[i:j])))
    return segs, ending


def check(text: str, platform: str | None = None, duration: float | None = None,
          audio_seconds: float | None = None, audio_mode: str = "auto",
          declared: dict | None = None, density: str = "original", structure: str = "auto") -> dict:
    if density not in DENSITY_ALIASES:
        raise ValueError("density must be one of " + ", ".join(sorted(DENSITY_ALIASES)))
    density = DENSITY_ALIASES[density]
    if structure not in STRUCTURE_ALIASES:
        raise ValueError("structure must be one of " + ", ".join(sorted(STRUCTURE_ALIASES)))
    structure_arg = STRUCTURE_ALIASES[structure]
    f: list[Finding] = []
    low = text.lower()
    declared = declared or {}
    refs = find_refs(text)
    windows = find_windows(text)
    has_audio_ref = bool(refs["audio"]) or (declared.get("audio") or 0) > 0 or audio_seconds is not None
    lip_text = re.sub(r"(?:不做|不唱|不是|没有|无需|不用|不)(?:对口型|唱歌|演唱|口型同步|念台词)", "", text)
    lipsync_words = has_any(lip_text, ["对口型", "逐音节", "口型同步", "唇形同步", "嘴型同步", "演唱", "唱歌", "念台词", "说出台词"])
    if audio_mode == "auto":
        audio_mode = ("lipsync" if lipsync_words else "beat") if has_audio_ref else "none"
    # defaults line at the start of the prompt body: defaults belong in the table outside the body
    first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    if re.match(r"[\[【(（]?\s*默认值\s*[\]】)）:：]", first_line):
        f.append(Finding("DEFAULTS_LINE_IN_PROMPT", "warning", "-", "提示词正文第一行是默认值说明；正文应直接从画面描述开始，默认值只记在参数与默认值表里，并在正文外用一句话说明"))

    person = has_any(text, ["她", "他", "人物", "女主", "男主", "女子", "男子", "女性", "男性", "主角", "女生", "男生", "女人", "男人", "姑娘", "小伙", "女孩", "男孩", "少女", "少年"])
    oneshot = has_any(text, ["一镜到底", "长镜头", "one shot", "one-shot", "long take", "单镜头"])
    cut_marks = len(CUT_MARK_RE.findall(text))
    multi_words = has_any(text, MULTI_WORDS) or cut_marks >= 2
    structure = structure_arg if structure_arg != "auto" else ("multishot" if multi_words else "oneshot")
    multishot = structure == "multishot"
    timeline_text = "\n".join(seg for _, _, seg in split_segments(text)[0])
    # shots are counted from cut marks inside the timeline; the opening summary also says 硬切
    shots = len(CUT_MARK_RE.findall(timeline_text)) + 1 if multishot else 1
    if multi_words and (oneshot or structure_arg == "oneshot"):
        f.append(Finding("STRUCTURE_CONFLICT", "warning", "M2", "同一条提示词里既有一镜到底又有硬切或多镜头；二选一：按用户或参考决定的镜头结构改写，另一种写法删掉"))
    modules: dict[int, str] = {}

    # M1 audio lock
    if not has_audio_ref:
        modules[1] = "not_applicable"
    else:
        ok = has_any(text, ["等长", "完全一致", "以音频为准", "与音频时长", "与音频一致"]) and (
            has_any(text, ["首帧", "起点"]) or audio_mode == "beat")
        modules[1] = "present" if ok else "missing"
        if not ok:
            f.append(Finding("AUDIO_LOCK_MISSING", "warning", "M1", "有音频参考，但没写视频与音频等长、首帧对齐音频起点"))
        if audio_mode == "lipsync":
            if not has_any(text, ["尾帧", "终点", "同时结束", "同步结束"]):
                f.append(Finding("LIPSYNC_END_ALIGN_MISSING", "warning", "M1", "对口型没写尾帧与音频终点对齐"))
            if not has_any(text, ["逐音节", "逐字"]):
                f.append(Finding("LIPSYNC_SYLLABLE_MISSING", "warning", "M1", "对口型没写逐音节同步"))
            if not (has_any(text, ["间隙", "换气", "停顿"]) and has_any(text, ["闭嘴", "闭合嘴", "嘴唇放松", "合上嘴", "呼吸"])):
                f.append(Finding("GAP_BEHAVIOR_MISSING", "warning", "M1", "没写伴奏或台词间隙的闭嘴、呼吸动作"))
            if not has_any(text, ["实际出现", "人声出现", "开口位置", "起唱", "开始演唱", "开始说", "第一句"]):
                f.append(Finding("LIPSYNC_START_UNDECLARED", "note", "M1", "没写从音频里人声实际出现的位置开口"))
            if re.search(NEG_PREFIX + r"[要加出现]*(?:背景音乐|BGM|配乐)", text) or re.search(r"no (?:bgm|background music)", low):
                f.append(Finding("BGM_BAN_WITH_AUDIO_REF", "warning", "M12", "上传了歌曲或台词音频，又写了音乐禁令，二者矛盾"))
        elif audio_mode == "beat":
            if not has_any(text, ["节拍", "卡点", "鼓点", "重拍", "拍点", "BPM", "bpm"]):
                f.append(Finding("BEAT_GRID_MISSING", "warning", "M11", "配乐或卡点模式没写节拍点与动作的对应"))

    # M2 spec
    aspect = re.search(r"9:16|16:9|1:1|4:3|3:4|21:9|竖屏|横屏|方屏", text)
    dur_text = detect_duration(text)
    modules[2] = "present" if (aspect and (dur_text is not None or duration is not None)) else "missing"
    if modules[2] == "missing":
        f.append(Finding("SPEC_MISSING", "warning", "M2", "总规格里缺画幅或总时长"))

    # M3 device and defects
    device = has_any(text, ["iPhone", "手机", "相机", "单反", "微单", "GoPro", "运动相机", "监控", "胶片", "摄像机", "DV", "行车记录仪"])
    defects = [w for w in ["噪点", "颗粒", "溢光", "过曝", "曝光", "对焦", "手持", "晃动", "压缩", "码率", "畸变", "抖动", "漂移", "眩光", "暗角", "运动模糊"] if w in text]
    look = [w for w in LOOK_WORDS if w in text]
    modules[3] = "present" if (device and len(defects) >= 2) or (multishot and len(look) >= 3) else "missing"
    if modules[3] == "missing":
        f.append(Finding("DEVICE_DEFECTS_MISSING", "warning", "M3", "没写拍摄设备，或写到的画面缺陷少于 2 项（去 AI 味靠主动写缺陷）"))

    # M4 identity + adult
    if not person:
        modules[4] = "not_applicable"
    else:
        ages = []
        for m in re.finditer(r"(\d{1,2}|[一二两三四五六七八九十]{1,3})\s*(?:岁|周岁)", text):
            v = cn_to_int(m.group(1))
            if v is not None:
                ages.append(v)
        adult_word = "成年" in text
        if ages and min(ages) < 18:
            f.append(Finding("AGE_UNDER_18", "error", "M4", "人物年龄写成未满 18 岁，本 Skill 不处理"))
        if not (adult_word and ages and min(ages) >= 18):
            f.append(Finding("ADULT_DECLARATION_MISSING", "error", "M4", "真人人物必须写明确成年的年龄，例如“二十五岁左右的成年女性”"))
            modules[4] = "missing"
        else:
            modules[4] = "present"
        hits = [w for w in MINOR_TERMS if w in text]
        if hits:
            f.append(Finding("MINOR_AMBIGUOUS_TERM", "warning", "M4", "出现年龄不明或偏小的称呼：" + "、".join(hits)))

    # M5 body and posture
    if not person:
        modules[5] = "not_applicable"
    else:
        modules[5] = "present" if has_any(text, ["身材", "骨架", "比例", "坐姿", "站姿", "脊柱", "肩线", "体型", "身高", "重心"]) else "missing"
        if modules[5] == "missing":
            f.append(Finding("BODY_POSTURE_MISSING", "note", "M5", "没写身材比例或坐姿站姿"))
        # An explicitly adult character may carry each body term once in each of three places
        # (character section, posture in the timeline, closing consistency lock); more than that warns.
        adult_ok = explicit_adult(text)
        limit = 3 if adult_ok else 2
        rep = {w: text.count(w) for w in BODY_TERMS if text.count(w) > limit}
        if rep:
            tip = "；成年人物最多三处各写一次（人物段、时间轴姿态、收尾一致性总锁）" if adult_ok else "；人物段写一次即可"
            f.append(Finding("BODY_EMPHASIS_REPEATED", "warning", "M5", "同一身材词重复出现：" + "、".join(f"{k}×{v}" for k, v in rep.items()) + tip))

    # M6 clothing with fabric reaction
    if not person:
        modules[6] = "not_applicable"
    else:
        wear = has_any(text, ["穿", "上衣", "裤", "裙", "外套", "衬衫", "T恤", "毛衣", "卫衣", "夹克"])
        react = has_any(text, ["褶皱", "堆叠", "垂坠", "垂落", "飘动", "贴合", "摆动", "绷紧", "舒展开", "鼓起"])
        modules[6] = "present" if wear and react else "missing"
        if modules[6] == "missing":
            f.append(Finding("CLOTHING_REACTION_MISSING", "note", "M6", "没写服装，或没写布料随动作的反应"))

    # M7 scene
    modules[7] = "present" if has_any(text, ["场景", "房间", "包厢", "店", "街", "室内", "室外", "背景", "墙", "窗"]) else "missing"
    if modules[7] == "missing":
        f.append(Finding("SCENE_MISSING", "warning", "M7", "没写场景"))

    # M8 lighting timeline
    light = has_any(text, ["灯光", "光线", "光照", "日光", "阳光", "灯带", "台灯", "霓虹", "天光"])
    change = has_any(text, ["切换", "变为", "转为", "变成", "逐渐变", "渐渐变", "变暗", "变亮", "移动到", "偏移"])
    modules[8] = "present" if light and change else "missing"
    if modules[8] == "missing":
        f.append(Finding("LIGHT_TIMELINE_MISSING", "note", "M8", "没写灯光随时间的变化；长镜头靠环境变化保持画面不僵"))
    if light and change and count_any(text, ["切换", "变为", "转为"]) >= 2 and not has_any(text, ["偏色", "曝光", "噪点", "照亮", "映在", "反光"]):
        f.append(Finding("LIGHT_EFFECT_LINK_MISSING", "note", "M8", "灯光切换了多次，没写对曝光、偏色或反光的连带影响"))

    # M9 props parameterised
    prop_param = re.search(r"\d+(?:\.\d+)?\s*(?:[–\-~～至到]\s*\d+(?:\.\d+)?\s*)?(?:度|厘米|cm|毫米|mm)", text)
    modules[9] = "present" if prop_param else "missing"
    if not prop_param:
        f.append(Finding("PROP_PARAM_MISSING", "note", "M9", "没有用数字写道具的角度、距离或尺寸（没有道具可忽略）"))

    # M10 camera physical position
    dist = re.search(r"约?\s*(?:\d+(?:\.\d+)?|[一二两三半])\s*(?:米|厘米|步)|一臂", text)
    height = has_any(text, ["高度", "肩高", "胸口高", "腰高", "视平", "齐眼", "俯拍", "仰拍", "低机位", "高机位"])
    angle = has_any(text, ["侧面", "正面", "斜侧", "三分之二", "背面", "左前方", "右前方", "左侧", "右侧", "45度", "四十五度"])
    modules[10] = "present" if sum(map(bool, [dist, height, angle])) >= 2 else "missing"
    if modules[10] == "missing":
        f.append(Finding("CAMERA_POSITION_MISSING", "warning", "M10", "机位没用物理位置写：距离、高度、角度三项至少写两项"))

    # M11 timeline
    modules[11] = "present" if len(windows) >= 2 or (platform == "seedance-2.0" and re.search(r"Shot ?\d|镜头\s*\d|先.{1,40}随后", text)) else "missing"
    if modules[11] == "missing":
        f.append(Finding("TIMELINE_MISSING", "warning", "M11", "没有分段时间轴（至少 2 段）"))

    # M12 sound
    modules[12] = "present" if has_any(text, ["声音", "音效", "混响", "环境声", "环境音", "配乐", "对白", "台词", "人声", "BGM", "静音"]) else "missing"
    if modules[12] == "missing":
        f.append(Finding("SOUND_MISSING", "note", "M12", "没写声音"))

    # M13 final lock
    tail = text[int(len(text) * 0.7):]
    same_tail = tail.count("同一") + tail.count("始终") + tail.count("全程")
    modules[13] = "present" if same_tail >= 2 else "missing"
    if modules[13] == "missing":
        f.append(Finding("FINAL_LOCK_MISSING", "warning", "M13", "结尾没有“全程同一人物、服装、道具、场景、机位”式的总锁"))

    # extension modules 14-17
    dialogue = bool(DIALOGUE_RE.search(text))
    contact_hits = [w for w in CONTACT_WORDS if w in text]
    if not person:
        modules[14] = "not_applicable"
    else:
        if has_any(text, PERFORMANCE_WORDS):
            modules[14] = "present"
        else:
            modules[14] = "missing" if (multishot or dialogue) else "not_applicable"
        if modules[14] == "missing" and multishot:
            f.append(Finding("PERFORMANCE_SECTION_MISSING", "note", "M14", "多镜头剧情没写人物的表演状态（脸、眼、呼吸、身体重量、情绪如何落到可见动作）"))
    if not dialogue:
        modules[15] = "not_applicable"
    else:
        voice = [w for w in VOICE_WORDS if w in text]
        modules[15] = "present" if len(voice) >= 2 else "missing"
        if modules[15] == "missing":
            f.append(Finding("VOICE_SECTION_MISSING", "warning", "M15", "正文里有台词，但没写发声方式（嗓音、音量、气声、咬字、语气）；平台会补成默认的清晰播音腔"))
    if not (multishot and person):
        modules[16] = "not_applicable"
    else:
        modules[16] = "present" if has_any(text, AXIS_WORDS) else "missing"
        if modules[16] == "missing":
            f.append(Finding("SPATIAL_AXIS_MISSING", "warning", "M16", "多镜头硬切没写全局空间坐标与摄影轴线：固定一个基准镜头，写清人物头脚在画面里的朝向，所有切镜在同一侧机位完成"))
    if not contact_hits:
        modules[17] = "not_applicable"
    else:
        # each kind of contact needs geometry in at least one timeline segment where it happens
        segs_c = [seg for _, _, seg in split_segments(text)[0]]
        bare = []
        for w in contact_hits:
            where = [seg for seg in segs_c if w in seg] or [ln for ln in text.splitlines() if w in ln]
            if not any(len([g for g in CONTACT_GEOMETRY_WORDS if g in seg]) >= 2 for seg in where):
                bare.append(w)
        contact_hits = bare or contact_hits
        modules[17] = "missing" if bare else "present"
        if modules[17] == "missing":
            f.append(Finding("CONTACT_GEOMETRY_MISSING", "warning", "M17", "写了" + "、".join(contact_hits) + "等身体接触，但没写接触几何（谁的哪个部位接触谁的哪个部位、对齐与错开、距离厘米数、头部朝向）"))
        minor_hits = [w for w in MINOR_TERMS if w in text]
        if minor_hits:
            f.append(Finding("INTIMACY_MINOR_TERM", "error", "M17", "亲密接触只写给明确成年的人物；正文出现年龄不明或偏小的称呼：" + "、".join(minor_hits)))

    # freeze / slow words
    hits = [w for w in FREEZE_WORDS if w in low]
    if hits:
        lvl = "warning" if (platform or "").startswith("seedance") or platform is None else "note"
        f.append(Finding("FREEZE_SLOW_WORD", lvl, "M11", "出现慢动作或定格类词：" + "、".join(hits) + "；Seedance 实测会渲染成冻结或拖慢，改写成正常速度的连续动作"))

    # shot structure
    if multishot:
        if not has_any(text[:500], MULTI_WORDS):
            f.append(Finding("MULTISHOT_UNDECLARED", "warning", "M2", "多镜头硬切没在开头总述里声明“硬切连接”和用到的景别"))
        unlabeled = [(a, b) for a, b, seg in split_segments(text)[0] if not has_any(seg, SHOT_SIZE_WORDS + SHOT_CONTINUE_WORDS)]
        if unlabeled:
            f.append(Finding("SHOT_LABEL_MISSING", "warning", "M11", "多镜头里这些时间段没写景别或“镜头保持同一……”：" + "、".join(f"{a:g}–{b:g}秒" for a, b in unlabeled[:6]) + "；每个镜头开头写硬切到什么景别、机位在哪，延续上一镜头时写“镜头保持……”"))
        if platform == "kling-3.0" and shots > KLING30_MAX_SHOTS:
            f.append(Finding("KLING30_SHOT_LIMIT", "warning", "M11", f"约 {shots} 个镜头；可灵 3.0 多镜头最多 {KLING30_MAX_SHOTS} 镜（shot n, m, words; 每镜 ≤512 字符），合并镜头或换平台"))
    elif oneshot:
        same_cam = has_any(text, ["同一机位", "同一个拍摄角度", "同一个机位", "机位不变", "同一拍摄角度", "同一台手机连续拍摄", "同一台相机连续拍摄", "同一个连续运镜"])
        no_cut = re.search(r"(?:不|没有|无|不会)(?:切|剪)(?:换)?(?:镜头|镜)?|不切镜头|无剪辑|没有剪辑|不剪辑", text)
        if not (same_cam and no_cut):
            f.append(Finding("ONESHOT_LOCK_INCOMPLETE", "warning", "M2", "写了一镜到底，但没同时写“全程同一机位”和“不切镜头”"))
        cut_hits = []
        for w in CUT_WORDS:
            for m in re.finditer(re.escape(w), low):
                before = low[max(0, m.start() - 3):m.start()]
                if not re.search(NEG_PREFIX, before):
                    cut_hits.append(w)
        if cut_hits:
            f.append(Finding("CUT_WORD_IN_ONESHOT", "warning", "M11", "一镜到底里出现切镜词：" + "、".join(sorted(set(cut_hits)))))
    elif len(windows) >= 3:
        f.append(Finding("SHOT_COUNT_UNDECLARED", "warning", "M2", "有多段时间轴，但没声明一镜到底或多镜头硬切，模型可能每段切一个镜头"))

    # negative object words
    neg_items = []
    for m in re.finditer(r"(?:不要|不出现|禁止出现|避免出现|不能出现|画面中没有|画面里没有|不得出现|不带)(?:出现|有)?([^，。；、,.;\n]{1,14})", text):
        item = m.group(1)
        if not has_any(item, ALLOWED_NEGATIVE):
            neg_items.append(item.strip())
    if neg_items:
        f.append(Finding("NEGATIVE_OBJECT_MENTION", "warning", "-", "否定句里写了具体物体，可能反被画出来：" + "；".join(neg_items[:6]) + "。改成正面描述，否定只留给字幕和 BGM"))
    neg_count = len(re.findall(r"不要|不出现|禁止|避免|不能出现|画面中没有|no ", text))
    if neg_count >= 8:
        f.append(Finding("NEGATION_LIST_HEAVY", "warning", "-", f"否定表达 {neg_count} 处，改写成“只出现……”的正向清单"))

    # blank surfaces
    blank_missing = []
    for w in TEXT_SURFACES:
        for m in re.finditer(re.escape(w), text):
            sent = sentence_around(text, m.start())
            if not has_any(sent, BLANK_DECL):
                blank_missing.append(w)
                break
    if blank_missing and not has_any(text, ["空白", "无文字", "没有文字"]):
        f.append(Finding("BLANK_SURFACE_UNDECLARED", "warning", "M7", "画面里有可能出文字的表面：" + "、".join(blank_missing) + "；写明空白、纯色光或在画外，否则可能出乱码文字"))
    elif blank_missing:
        f.append(Finding("BLANK_SURFACE_PARTIAL", "note", "M7", "部分文字表面所在的句子没写空白声明：" + "、".join(blank_missing)))

    # abstract words
    abs_hits = [w for w in ABSTRACT_WORDS if w in text]
    if abs_hits:
        f.append(Finding("ABSTRACT_WORD", "note", "-", "摄像机拍不到的评价或氛围词：" + "、".join(abs_hits) + "；换成可见的物理事实或删掉"))

    # timeline continuity
    if windows:
        ws = sorted(windows, key=lambda w: (w[0], -w[1]))
        a1, b1 = ws[0]
        for a2, b2 in ws[1:]:
            # b1 is the furthest end covered so far, so nested sub-windows do not create false gaps
            if a2 - b1 > 0.05:
                f.append(Finding("TIMELINE_GAP", "warning", "M11", f"时间轴在 {b1:g}–{a2:g} 秒之间有空档"))
            elif b1 - a2 > 0.05 and b2 > b1 + 0.05:
                f.append(Finding("TIMELINE_OVERLAP", "note", "M11", f"时间窗 {a1:g}–{b1:g} 与 {a2:g}–{b2:g} 重叠"))
            if b2 > b1:
                a1, b1 = a2, b2
        sub = [(a, b) for a, b in ws if b - a < 1.0]
        if sub and platform == "seedance-2.5":
            if density == "original":
                f.append(Finding("SUBSECOND_WINDOW", "note", "M11", f"有 {len(sub)} 个短于 1 秒的时间窗；Seedance 2.5 官方时间戳以 1 秒为单位，可能无法精确命中这么细的时间点，交付的风险说明里写一句"))
            else:
                f.append(Finding("SUBSECOND_WINDOW", "note", "M11", f"有 {len(sub)} 个短于 1 秒的时间窗；Seedance 2.5 官方时间戳以 1 秒为单位，细窗只放大胆版并标待实验"))
        if platform == "seedance-2.0":
            tip = "多镜头改写成“Shot 1：…… Shot 2：……”" if multishot else "一镜到底改成“先…随后…最后…”的顺序描述"
            f.append(Finding("SEEDANCE20_TIMESTAMPS", "warning", "M11", "Seedance 2.0 官方说明不响应时间戳，只认 Shot 编号；" + tip))

    # duration
    total = duration if duration is not None else dur_text
    last_end = max((b for _, b in windows), default=None)
    if total is None and last_end is not None:
        total = last_end
    if total is not None and last_end is not None and abs(last_end - total) > 0.3 and duration is None and dur_text is not None:
        f.append(Finding("TIMELINE_END_MISMATCH", "warning", "M11", f"时间轴结束于 {last_end:g} 秒，与总时长 {total:g} 秒不一致"))
    if total is not None and duration is not None and dur_text is not None and abs(duration - dur_text) > 0.3:
        f.append(Finding("DURATION_DECLARATION_MISMATCH", "warning", "M2", f"参数时长 {duration:g} 秒与正文写的 {dur_text:g} 秒不一致"))
    spec = PLATFORMS.get(platform) if platform else None
    if spec and total is not None:
        lo, hi = spec["duration"]
        if total > hi + 1e-9:
            alts = [n for n, sp in PLATFORMS.items() if n != platform and sp["duration"][0] <= total <= sp["duration"][1]]
            alt = "；可换 " + "、".join(alts) if alts else ""
            where = "在硬切处" if multishot else "在动作或乐句停顿处"
            f.append(Finding("DURATION_OVER_PLATFORM", "error", "M2", f"{platform} 单次时长上限 {hi} 秒，当前 {total:g} 秒{alt}；或{where}拆条，每条重复人物、服装、场景和机位锁"))
        elif total < lo - 1e-9:
            f.append(Finding("DURATION_UNDER_PLATFORM", "error", "M2", f"{platform} 单次时长下限 {lo} 秒，当前 {total:g} 秒"))
        if abs(total - round(total)) > 1e-6:
            f.append(Finding("NON_INTEGER_DURATION", "warning", "M2", f"{platform} 的 duration 参数只接受整数秒，{total:g} 秒需取整；要精确对齐就先把音频剪成整数秒"))

    # density (default 原文密度; 精简 skips these rules)
    if density == "original":
        n_chars = len(re.sub(r"\s+", "", text))
        segs, ending = split_segments(text)
        if total:
            cps = n_chars / total
            floor = MULTI_FIXED_FLOOR + MULTI_PER_SECOND_FLOOR * total if multishot else DENSITY_FLOOR * total
            rule = f"多镜头下限 {MULTI_FIXED_FLOOR} + {MULTI_PER_SECOND_FLOOR} × 秒数" if multishot else f"{DENSITY_FLOOR} 字/秒 × {total:g} 秒"
            lim = None
            if spec and spec.get("prompt_soft"):
                lim = spec["prompt_soft"]
            elif spec and spec.get("prompt_chars"):
                lim = 0.9 * spec["prompt_chars"]
            capped = lim is not None and floor > lim
            if capped:
                floor = lim
                f.append(Finding("DENSITY_PLATFORM_CAPPED", "note", "-", f"{platform} 的提示词长度上限低于原文密度目标（{rule}）；下限收到约 {lim:.0f} 字，交付里写明“受平台长度限制，未达原文密度”并给出换平台的选项"))
            if n_chars < floor:
                tail = "（下限已按平台长度收低）" if capped else ""
                if multishot:
                    f.append(Finding("DENSITY_BELOW_FLOOR", "warning", "-", f"多镜头原文密度正文 {n_chars} 字，约 {cps:.0f} 字/秒，低于下限 {floor:.0f} 字（{rule}）{tail}；目标{MULTI_TARGET}；每个镜头重述景别与机位、画面方位、身体各部位、接触点、布料、微动作和台词"))
                else:
                    f.append(Finding("DENSITY_BELOW_FLOOR", "warning", "-", f"原文密度正文 {n_chars} 字，约 {cps:.0f} 字/秒，低于下限 {floor:.0f} 字{tail}；每段重述灯光、机位、道具、身体各部位、布料、微动作和声音对应，用户明确要求时才改用精简"))
        seg_max = MULTI_SEGMENT_MAX_SECONDS if multishot else SEGMENT_MAX_SECONDS
        long_segs = [(a, b) for a, b, _ in segs if b - a > seg_max + 0.05]
        if long_segs:
            f.append(Finding("SEGMENT_TOO_LONG", "warning", "M11", f"原文密度每段不超过 {seg_max:g} 秒；过长的段：" + "、".join(f"{a:g}–{b:g}秒" for a, b in long_segs[:6])))
        has_prop = modules.get(9) == "present"
        weak = []
        for a, b, seg in segs:
            if b - a < 1.0 - 1e-9:
                continue
            parts = [k for k, ws_ in SEG_BODY_PARTS.items() if has_any(seg, ws_)]
            if multishot:
                # close-ups cannot show every facet; each shot restates camera, frame position, body and micro-motion
                miss = []
                if not has_any(seg, SHOT_SIZE_WORDS + SHOT_CONTINUE_WORDS + ["机位", "摄影机", "镜头"]):
                    miss.append("景别与机位")
                if person and not has_any(seg, FRAME_POS_WORDS):
                    miss.append("画面方位")
                if not has_any(seg, SEG_FACETS["微动作"]):
                    miss.append("微动作")
                if person and len(parts) < 2:
                    miss.append("身体部位（只写到 " + "、".join(parts or ["无"]) + "）")
            else:
                miss = [k for k, ws_ in SEG_FACETS.items() if not (k == "手持道具" and not has_prop) and not has_any(seg, ws_)]
                if person and len(parts) < 3:
                    miss.append("身体部位（只写到 " + "、".join(parts or ["无"]) + "）")
            if len(miss) >= 2:
                weak.append((a, b, miss))
        if weak:
            f.append(Finding("SEGMENT_STATE_RESTATE_MISSING", "warning", "M11", f"{len(weak)} 段没有重述当前状态；" + "；".join(f"{a:g}–{b:g}秒缺 " + "、".join(m) for a, b, m in weak[:5])))
        inline_sub = [(float(m.group(1)), float(m.group(2))) for m in SUB_WINDOW_RE.finditer(text)]
        inline_sub = [(a, b) for a, b in inline_sub if 0 < b - a < 1.0 - 1e-9]
        time_points = [float(m.group(1)) for m in TIME_POINT_RE.finditer(text)]
        if person and len(segs) >= 3 and platform != "seedance-2.0" and not inline_sub and len(time_points) < 2:
            f.append(Finding("SUBSECOND_WINDOW_MISSING", "warning", "M11", "原文密度要求把最关键的 1–2 个动作拆到 1 秒以下的子窗口，直接写在正文里（如“2.5–2.75 秒，……”）"))
        if len(inline_sub) > 8:
            f.append(Finding("SUBSECOND_WINDOW_OVERUSE", "note", "M11", f"1 秒以下的子窗口有 {len(inline_sub)} 个；只拆最关键的 1–2 个动作，其余写进整数秒窗口"))
        if has_audio_ref or has_any(text, ["声音", "环境声", "人声"]):
            ok_sound = has_any(ending, ["声音", "口型", "音频", "配乐", "歌声", "人声", "环境声", "混响"]) and has_any(ending, ["同步", "对应", "对齐", "一致", "只来自", "来自"])
            if not ok_sound:
                f.append(Finding("ENDING_SOUND_SUMMARY_MISSING", "warning", "M13", "结尾缺声音或口型对应的总结段（首尾与音频对齐、口型逐音节、间隙行为、声音来源）"))
        if person:
            ok_cons = has_any(ending, ["身体", "身材", "比例", "体型", "轮廓"]) and has_any(ending, ["布料", "垂坠", "垂落", "衣料", "褶皱", "堆叠"]) and has_any(ending, ["始终", "保持", "一致", "统一", "不变"])
            if not ok_cons:
                if multishot:
                    f.append(Finding("ENDING_CONSISTENCY_SUMMARY_MISSING", "note", "M13", "结尾没有人物、身材、服装、布料的一致性总结；多镜头切镜后服装和发型容易漂移，建议在连续性总锁里加一句"))
                else:
                    f.append(Finding("ENDING_CONSISTENCY_SUMMARY_MISSING", "warning", "M13", "结尾缺人物、身材、服装、布料的一致性总结段"))
            if multishot:
                ok_cont = has_any(ending, AXIS_WORDS + ["头顶", "朝向", "朝画面"]) and has_any(ending, ["全程", "始终", "同一"])
                if not ok_cont:
                    f.append(Finding("ENDING_CONTINUITY_LOCK_MISSING", "warning", "M13", "多镜头结尾缺连续性总锁：同一场景与道具、人物头脚朝向、所有切镜在同一侧摄影轴线"))

    # audio vs duration
    if audio_seconds is not None:
        if total is not None:
            diff = abs(audio_seconds - total)
            if diff > 1.0:
                f.append(Finding("AUDIO_VIDEO_LENGTH_CONFLICT", "error", "M1", f"音频 {audio_seconds:g} 秒与视频 {total:g} 秒相差超过 1 秒；时长以音频为准"))
            elif diff > 0.05:
                f.append(Finding("AUDIO_DURATION_ROUNDED", "note", "M1", f"音频 {audio_seconds:g} 秒与视频 {total:g} 秒有取整差"))
        if spec:
            if spec["audio"] is None:
                f.append(Finding("AUDIO_FILE_UNVERIFIED", "warning", "M1", AUDIO_NOTE[platform]))
            else:
                lo, hi = spec["audio"]
                if not (lo <= audio_seconds <= hi):
                    f.append(Finding("AUDIO_CLIP_OUT_OF_RANGE", "error", "M1", f"{platform} 单段参考音频范围 {lo}–{hi} 秒，当前 {audio_seconds:g} 秒"))
    elif has_audio_ref and spec and spec["audio"] is None:
        f.append(Finding("AUDIO_FILE_UNVERIFIED", "warning", "M1", AUDIO_NOTE[platform]))

    # reference counts and syntax
    counts = {k: max(declared.get(k) or 0, max(refs[k], default=0)) for k in ("image", "video", "audio")}
    for k in ("image", "video", "audio"):
        d = declared.get(k)
        if d is not None and refs[k] and max(refs[k]) > d:
            f.append(Finding("REF_INDEX_OVER_DECLARED", "error", "-", f"正文引用了第 {max(refs[k])} 个{KIND_CN[k]}，但只声明上传 {d} 个"))
        if d:
            unbound = [i for i in range(1, d + 1) if i not in refs[k]]
            if unbound:
                f.append(Finding("REF_UNBOUND", "warning", "-", f"上传的{KIND_CN[k]} {unbound} 在正文里没有绑定用途"))
    if spec:
        for k, mx in spec["max"].items():
            if k == "audio" and spec["audio"] is None:
                continue
            if counts[k] > mx:
                f.append(Finding("REF_COUNT_OVER_LIMIT", "error", "-", f"{platform} 的{KIND_REF_CN[k]}上限 {mx}，当前 {counts[k]}"))
        if platform == "kling-3.0" and counts["video"] >= 1 and counts["image"] > 4:
            f.append(Finding("REF_COUNT_OVER_LIMIT", "error", "-", "kling-3.0 有参考视频时，参考图与多图元素合计不超过 4"))
        if spec["total"] and sum(counts.values()) > spec["total"]:
            f.append(Finding("REF_COUNT_OVER_LIMIT", "error", "-", f"{platform} 参考素材合计上限 {spec['total']}"))
        if platform == "seedance-2.0" and counts["audio"] and not (counts["image"] or counts["video"]):
            f.append(Finding("SEEDANCE20_AUDIO_ONLY", "error", "M1", "Seedance 2.0 不支持只传音频，至少要有一张参考图或一段参考视频"))
        if platform.startswith("kling") and re.search(r"@图片\d|@视频\d|@音频\d|@Image\d|@Video\d", text):
            f.append(Finding("REF_SYNTAX_PLATFORM", "warning", "-", "可灵 API 按素材 id 引用（如 @image_1、@video_1）；网页端中文写法未核实"))
        if platform == "happywan" and re.search(r"@(?:图片|视频|音频|图|Image|Video|Audio|image_|video_)", text):
            f.append(Finding("HAPPYWAN_AT_REFERENCE", "warning", "-", "HappyWan 官方写法是按顺序称“Image 1 / Video 1 / Audio 1”（图1、视频1、音频1），文档没有 @ 写法"))
        if spec["prompt_chars"] and len(text) > spec["prompt_chars"]:
            lvl = "error" if platform in ("kling-3.0", "happywan") else "warning"
            f.append(Finding("PROMPT_TOO_LONG", lvl, "-", f"提示词 {len(text)} 字符，超过 {platform} 的约 {spec['prompt_chars']} 字符"))

    kinds = [k for k in ("image", "video", "audio") if counts[k]]
    if counts["video"]:
        if not has_any(text, ["运镜", "动作", "节奏", "构图", "机位", "轨迹"]):
            f.append(Finding("VIDEO_REF_ROLE_MISSING", "warning", "-", "参考视频没写参考的是运镜、动作、节奏还是构图"))
        if not has_any(text, ["不照搬", "不参考", "不带入", "不沿用", "不使用其", "不继承", "只参考"]):
            f.append(Finding("VIDEO_REF_EXCLUSION_MISSING", "warning", "-", "参考视频没写不照搬什么（人物、服装、场景）"))
    if counts["image"] and not has_any(text, ["长相", "身份", "五官", "服装", "场景", "道具", "首帧", "人物"]):
        f.append(Finding("IMAGE_REF_ROLE_MISSING", "warning", "-", "参考图没写各自锁定什么"))
    if len(kinds) >= 2 and len(re.findall(r"以[^，。；\n]{0,10}为准", text)) < 2 and "优先" not in text:
        f.append(Finding("REF_PRIORITY_MISSING", "warning", "-", "组合参考没写优先级（如人物以图片为准、动作以视频为准、时长以音频为准）"))

    levels = {"error": 0, "warning": 0, "note": 0}
    for x in f:
        levels[x.level] += 1
    return {
        "ok": levels["error"] == 0,
        "platform": platform,
        "duration": total,
        "audio_mode": audio_mode,
        "density": density,
        "structure": structure,
        "shots": shots,
        "body_chars": len(re.sub(r"\s+", "", text)),
        "references": counts,
        "windows": len(windows),
        "chars": len(text),
        "modules": {f"M{k}": {"name": MODULE_NAMES[k], "status": modules[k]} for k in sorted(modules)},
        "counts": levels,
        "findings": [asdict(x) for x in f],
    }


def render_text(r: dict) -> str:
    lines = [f"ok={r['ok']} platform={r['platform']} duration={r['duration']} chars={r['chars']} body_chars={r['body_chars']} density={r['density']} structure={r['structure']} shots={r['shots']} windows={r['windows']}"]
    lines.append("modules: " + " ".join(f"{k}:{v['status']}" for k, v in r["modules"].items()))
    for x in r["findings"]:
        lines.append(f"[{x['level']}] {x['code']} ({x['module']}) {x['message']}")
    lines.append(f"errors={r['counts']['error']} warnings={r['counts']['warning']} notes={r['counts']['note']}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="检查参考驱动超细节视频提示词的 13 个基础模块、4 个扩展模块覆盖与平台规则（只读）")
    p.add_argument("prompt_file", help="UTF-8 文本文件，只放提示词正文")
    p.add_argument("--platform", choices=sorted(PLATFORMS), help="目标平台；不给则不检查平台上限")
    p.add_argument("--duration", type=float, help="计划生成的视频秒数；不给则从正文推断")
    p.add_argument("--audio-seconds", type=float, help="参考音频的实际秒数")
    p.add_argument("--audio-mode", choices=["auto", "lipsync", "beat", "none"], default="auto")
    p.add_argument("--images", type=int, help="上传的参考图数量")
    p.add_argument("--videos", type=int, help="上传的参考视频数量")
    p.add_argument("--audios", type=int, help="上传的参考音频数量")
    p.add_argument("--density", choices=sorted(DENSITY_ALIASES), default="original",
                   help="original/原文密度（默认，检查字数下限、分段长度、逐段重述）；compact/精简（用户明确要求时，跳过这些检查）")
    p.add_argument("--structure", choices=["auto", "oneshot", "multishot"], default="auto",
                   help="镜头结构：auto（默认，正文有“硬切”“多镜头”或两处以上切镜标记即按多镜头）、oneshot 一镜到底、multishot 多镜头硬切")
    p.add_argument("--format", choices=["json", "text"], default="json")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    path = Path(args.prompt_file)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        print(json.dumps({"ok": False, "error": "INPUT_UNREADABLE", "detail": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 2
    if not text.strip():
        print(json.dumps({"ok": False, "error": "EMPTY_PROMPT"}, ensure_ascii=False), file=sys.stderr)
        return 2
    for name in ("images", "videos", "audios", "duration", "audio_seconds"):
        v = getattr(args, name)
        if v is not None and v < 0:
            print(json.dumps({"ok": False, "error": "NEGATIVE_ARGUMENT", "detail": name}, ensure_ascii=False), file=sys.stderr)
            return 2
    declared = {"image": args.images, "video": args.videos, "audio": args.audios}
    r = check(text, args.platform, args.duration, args.audio_seconds, args.audio_mode, declared, args.density, args.structure)
    print(json.dumps(r, ensure_ascii=False, indent=2) if args.format == "json" else render_text(r))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
