"""Behavior tests for check_prompt.py. Run: python3 -B -m unittest discover -s scripts/tests"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "check_prompt.py"
sys.path.insert(0, str(HERE.parent))
import check_prompt as cp  # noqa: E402

GOOD = """生成一段 12 秒、9:16 竖屏的真人写实咖啡店手机生活流视频，全程一镜到底，全程同一机位，不切镜头。
用普通旧款 iPhone 拍摄，720p 低码率，暗部噪点，窗边溢光，轻微手持漂移，偶尔对焦犹豫。
女主是一名二十六岁左右的成年东亚女性，长相以@图片1为准，五官、发型照抄@图片1。
身材匀称，坐姿挺直，肩线放松。她穿@图片2里的米白色针织开衫，袖口随抬手出现褶皱，衣摆自然垂落。
场景是街角咖啡店的木质吧台，背景是落地窗和绿植。
窗外阳光逐渐变暗，暖色光转为偏蓝的阴天光，人物脸部偏色随之变化，曝光轻微呼吸。
白色陶瓷杯，杯口直径约 8 厘米，杯柄朝右，杯子离她右手约 5 厘米。
拍摄者坐在她对面约 1 米，手机高度接近她的肩高，斜侧面三分之二侧脸。
0–4秒：她低头吹杯口的热气，呼吸起伏。
4–8秒：她右手端杯喝一口，左手按住桌面上空白的笔记本。
8–12秒：她放下杯子，转头看向窗外，嘴角微笑。
声音：咖啡机蒸汽声、杯碟轻碰声、店内低声人声。
全程同一人物、同一套服装、同一只杯子、同一个吧台、同一个机位，一镜到底。"""


def codes(r):
    return {x["code"] for x in r["findings"]}


def run(text, **kw):
    """Rules tests run in compact density so they are not mixed with the 原文密度 length rules."""
    kw.setdefault("density", "compact")
    return cp.check(text, **kw)


SEG = (
    "{a:g}–{b:g}秒：她侧坐在沙发上，头微微转向右侧，视线落在窗外，嘴角自然上扬，肩膀放松，右手端着白色陶瓷杯，左手搭在膝盖上，双腿并拢。\n"
    "窗外的暖黄色光落在她右脸，暗部有细小噪点，灯光亮度保持不变。\n"
    "拍摄者在她对面约 1 米，手机高度在她肩部，人物在画面中央偏左，轻微手持漂移。\n"
    "杯子在右手前约 10 厘米，杯柄朝右，倾斜约 20 度。\n"
    "米白色针织开衫的袖口随手臂轻轻堆叠，下摆垂在大腿上，牛仔裤膝盖处有柔软褶皱。\n"
    "她呼吸起伏，偶尔眨眼，手指轻轻摩挲杯柄。\n"
    "店里的环境声和咖啡机声持续，与画面动作对应。"
)
SUB = (
    "2–2.25秒，她左手从膝盖移开。\n"
    "2.25–2.6秒，她右手把杯子抬到唇边。\n"
    "2.6–4秒，她喝一口后放回原位。"
)
ENDING = (
    "声音总结：环境声只来自画面里的咖啡店，与她的动作对应，没有额外音乐。\n\n"
    "一致性总结：人物的身体比例、坐姿、服装和针织开衫的垂坠前后保持一致。\n\n"
    "结尾：她放下杯子微笑。全程同一人物、同一套服装、同一只杯子、同一个吧台、同一个机位，一镜到底。"
)
PAD = "吧台台面是浅色橡木，边缘有使用磨出的痕迹。"


def dense(total=12, seg=2.0, target=None, sub=True, ending=True, seg_text=SEG):
    head = GOOD.split("0–4秒：")[0].replace("12 秒", f"{total:g} 秒")
    n = int(round(total / seg))
    blocks = []
    for i in range(n):
        a, b = i * seg, (i + 1) * seg
        t = seg_text.format(a=a, b=b)
        if sub and i == 1:
            t = t + "\n" + SUB.replace("2–2.25", f"{a:g}–{a + 0.25:g}").replace("2.25–2.6", f"{a + 0.25:g}–{a + 0.6:g}").replace("2.6–4", f"{a + 0.6:g}–{b:g}")
        blocks.append(t)
    tail = "\n\n" + ENDING if ending else ""
    body = head + "\n".join(blocks[:1]) + "\n\n" + "\n\n".join(blocks[1:]) + tail
    if target:
        pad = ""
        while len(cp.re.sub(r"\s+", "", head + pad + body[len(head):])) < target:
            pad += PAD
        body = head + pad + "\n" + body[len(head):]
    return body


class ModuleCoverage(unittest.TestCase):
    def test_good_prompt_has_no_errors_and_modules_present(self):
        r = run(GOOD, platform="seedance-2.5", declared={"image": 2, "video": None, "audio": None})
        self.assertTrue(r["ok"], r["findings"])
        for m in ("M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9", "M10", "M11", "M12", "M13"):
            self.assertEqual(r["modules"][m]["status"], "present", m)
        self.assertEqual(r["modules"]["M1"]["status"], "not_applicable")

    def test_missing_final_lock(self):
        text = GOOD.rsplit("\n", 1)[0]
        text = text.replace("全程一镜到底，全程同一机位，不切镜头", "一镜到底，同一机位，不切镜头")
        r = run(text)
        self.assertIn("FINAL_LOCK_MISSING", codes(r))

    def test_no_person_makes_identity_not_applicable(self):
        r = run("生成一段 8 秒 16:9 的街道风景视频，0–4秒：雨落在石板路。4–8秒：路灯亮起。")
        self.assertEqual(r["modules"]["M4"]["status"], "not_applicable")
        self.assertNotIn("ADULT_DECLARATION_MISSING", codes(r))


class DefaultsLine(unittest.TestCase):
    LINE = "[默认值] 平台 Seedance 2.5；时长 12 秒。\n\n"

    def test_body_starting_with_defaults_line_warns(self):
        r = run(self.LINE + GOOD)
        found = [x for x in r["findings"] if x["code"] == "DEFAULTS_LINE_IN_PROMPT"]
        self.assertEqual(len(found), 1, r["findings"])
        self.assertEqual(found[0]["level"], "warning")
        self.assertTrue(r["ok"])

    def test_body_starting_with_scene_not_flagged(self):
        r = run(GOOD)
        self.assertNotIn("DEFAULTS_LINE_IN_PROMPT", codes(r))
        self.assertEqual(r["counts"]["warning"], 0, r["findings"])

    def test_leading_blank_lines_and_fullwidth_brackets(self):
        self.assertIn("DEFAULTS_LINE_IN_PROMPT", codes(run("\n  \n【默认值】平台 Seedance 2.5\n" + GOOD)))

    def test_defaults_word_elsewhere_not_flagged(self):
        r = run(GOOD + "\n灯光使用默认值。")
        self.assertNotIn("DEFAULTS_LINE_IN_PROMPT", codes(r))


class AdultRules(unittest.TestCase):
    def test_missing_adult_is_error(self):
        r = run(GOOD.replace("二十六岁左右的成年东亚女性", "东亚女性"))
        self.assertIn("ADULT_DECLARATION_MISSING", codes(r))
        self.assertFalse(r["ok"])

    def test_age_without_adult_word_is_error(self):
        r = run(GOOD.replace("二十六岁左右的成年东亚女性", "二十六岁的东亚女性"))
        self.assertIn("ADULT_DECLARATION_MISSING", codes(r))

    def test_under_18_is_error(self):
        r = run(GOOD.replace("二十六岁左右的成年东亚女性", "十六岁的成年女性"))
        self.assertIn("AGE_UNDER_18", codes(r))

    def test_minor_term_warns(self):
        r = run(GOOD + "\n她像少女一样笑。")
        self.assertIn("MINOR_AMBIGUOUS_TERM", codes(r))

    def test_girl_word_triggers_person_and_adult_check(self):
        r = run("一个女孩在咖啡店喝咖啡。")
        self.assertIn("ADULT_DECLARATION_MISSING", codes(r))
        self.assertIn("MINOR_AMBIGUOUS_TERM", codes(r))

    def test_book_needs_blank(self):
        r = run(GOOD.replace("空白的笔记本", "笔记本") + "\n桌上放着一本书。")
        self.assertIn("BLANK_SURFACE_UNDECLARED", codes(r))

    def test_cn_number(self):
        self.assertEqual(cp.cn_to_int("二十三"), 23)
        self.assertEqual(cp.cn_to_int("十八"), 18)
        self.assertEqual(cp.cn_to_int("25"), 25)


class PitfallRules(unittest.TestCase):
    def test_freeze_words(self):
        r = run(GOOD + "\n她转头时画面慢动作，最后定格。", platform="seedance-2.5")
        self.assertIn("FREEZE_SLOW_WORD", codes(r))

    def test_oneshot_lock_incomplete(self):
        text = GOOD.replace("全程同一机位，不切镜头", "")
        r = run(text)
        self.assertIn("ONESHOT_LOCK_INCOMPLETE", codes(r))

    def test_negated_cut_word_not_flagged(self):
        r = run(GOOD)
        self.assertNotIn("CUT_WORD_IN_ONESHOT", codes(r))

    def test_cut_word_in_oneshot(self):
        r = run(GOOD + "\n随后切到窗外特写。")
        self.assertIn("CUT_WORD_IN_ONESHOT", codes(r))

    def test_light_switch_is_not_cut(self):
        r = run(GOOD + "\n灯光切换为蓝色。")
        self.assertNotIn("CUT_WORD_IN_ONESHOT", codes(r))

    def test_shot_count_undeclared(self):
        text = GOOD.replace("全程一镜到底，全程同一机位，不切镜头。", "").replace("，一镜到底。", "。")
        r = run(text)
        self.assertIn("SHOT_COUNT_UNDECLARED", codes(r))

    def test_negative_object(self):
        r = run(GOOD + "\n画面中不要出现剑，不要字幕。")
        found = [x for x in r["findings"] if x["code"] == "NEGATIVE_OBJECT_MENTION"]
        self.assertTrue(found)
        self.assertIn("剑", found[0]["message"])
        self.assertNotIn("字幕", found[0]["message"].split("。")[0])

    def test_subtitle_negation_allowed(self):
        r = run(GOOD + "\n不要字幕，不要背景音乐。")
        self.assertNotIn("NEGATIVE_OBJECT_MENTION", codes(r))

    def test_blank_surface_missing(self):
        r = run(GOOD.replace("空白的笔记本", "笔记本") + "\n墙上挂着一块黑板。")
        self.assertIn("BLANK_SURFACE_UNDECLARED", codes(r))

    def test_blank_surface_declared(self):
        r = run(GOOD)
        self.assertNotIn("BLANK_SURFACE_UNDECLARED", codes(r))

    def test_body_repeated(self):
        # explicit adult: three mentions per term are allowed (character, timeline posture, closing lock)
        r = run(GOOD + "\n纤细的腰。纤细的手。纤细的腿。")
        self.assertNotIn("BODY_EMPHASIS_REPEATED", codes(r))
        r = run(GOOD + "\n纤细的腰。纤细的手。纤细的腿。纤细的肩。")
        self.assertIn("BODY_EMPHASIS_REPEATED", codes(r))
        msg = [x["message"] for x in r["findings"] if x["code"] == "BODY_EMPHASIS_REPEATED"][0]
        self.assertIn("三处", msg)

    def test_body_repeated_without_explicit_adult_keeps_old_threshold(self):
        text = GOOD.replace("二十六岁左右的成年东亚女性", "东亚女性") + "\n纤细的腰。纤细的手。纤细的腿。"
        self.assertIn("BODY_EMPHASIS_REPEATED", codes(run(text)))

    def test_abstract_words(self):
        r = run(GOOD + "\n整体氛围感很强，画面唯美。")
        self.assertIn("ABSTRACT_WORD", codes(r))


class DurationAndAudio(unittest.TestCase):
    def test_over_platform(self):
        r = run(GOOD.replace("12 秒、9:16", "40 秒、9:16"), platform="seedance-2.5")
        self.assertIn("DURATION_OVER_PLATFORM", codes(r))
        self.assertFalse(r["ok"])

    def test_seedance20_limit(self):
        r = run(GOOD, platform="seedance-2.0", duration=20)
        self.assertIn("DURATION_OVER_PLATFORM", codes(r))

    def test_happywan_45_ok(self):
        r = run(GOOD, platform="happywan", duration=45)
        self.assertNotIn("DURATION_OVER_PLATFORM", codes(r))

    def test_non_integer(self):
        r = run(GOOD, platform="happywan", duration=21.13)
        self.assertIn("NON_INTEGER_DURATION", codes(r))

    def test_audio_conflict(self):
        r = run(GOOD, platform="seedance-2.5", duration=12, audio_seconds=20)
        self.assertIn("AUDIO_VIDEO_LENGTH_CONFLICT", codes(r))

    def test_audio_rounding_note(self):
        r = run(GOOD, platform="happywan", duration=21, audio_seconds=21.13)
        self.assertIn("AUDIO_DURATION_ROUNDED", codes(r))
        self.assertNotIn("AUDIO_VIDEO_LENGTH_CONFLICT", codes(r))

    def test_audio_clip_range(self):
        r = run(GOOD, platform="seedance-2.0", duration=15, audio_seconds=20)
        self.assertIn("AUDIO_CLIP_OUT_OF_RANGE", codes(r))

    def test_kling_audio_unverified(self):
        r = run(GOOD + "\n口型对上@音频1。", platform="kling-4.0", audio_seconds=10, duration=10)
        self.assertIn("AUDIO_FILE_UNVERIFIED", codes(r))

    def test_lipsync_missing_items(self):
        text = GOOD + "\n她跟着@音频1演唱。"
        r = run(text, audio_seconds=12)
        c = codes(r)
        self.assertEqual(r["audio_mode"], "lipsync")
        self.assertIn("AUDIO_LOCK_MISSING", c)
        self.assertIn("LIPSYNC_SYLLABLE_MISSING", c)
        self.assertIn("GAP_BEHAVIOR_MISSING", c)

    def test_lipsync_complete(self):
        text = ("[音频1] 时长 12 秒，视频与音频等长，首帧对齐音频起点，尾帧对齐音频终点，从人声实际出现的位置开始演唱，"
                "逐音节同步，伴奏间隙闭嘴、呼吸。\n" + GOOD)
        r = run(text, audio_seconds=12)
        c = codes(r)
        for k in ("AUDIO_LOCK_MISSING", "LIPSYNC_SYLLABLE_MISSING", "GAP_BEHAVIOR_MISSING", "LIPSYNC_END_ALIGN_MISSING"):
            self.assertNotIn(k, c)

    def test_negated_lipsync_is_beat(self):
        text = "@音频1 作为配乐，视频与音频等长，首帧对齐，动作落在重拍上。人物不唱歌，不做对口型。\n" + GOOD
        r = run(text, audio_seconds=12)
        self.assertEqual(r["audio_mode"], "beat")
        self.assertNotIn("LIPSYNC_SYLLABLE_MISSING", codes(r))

    def test_bgm_ban_with_song(self):
        text = "[音频1] 视频与音频等长，首帧对齐，尾帧对齐，逐音节演唱，间隙闭嘴呼吸。不要背景音乐。\n" + GOOD
        r = run(text, audio_seconds=12)
        self.assertIn("BGM_BAN_WITH_AUDIO_REF", codes(r))

    def test_beat_mode(self):
        r = run("@音频1 作为配乐，视频与音频等长。\n" + GOOD, audio_mode="beat", audio_seconds=12)
        self.assertIn("BEAT_GRID_MISSING", codes(r))

    def test_timeline_gap(self):
        r = run(GOOD.replace("4–8秒", "5–8秒"))
        self.assertIn("TIMELINE_GAP", codes(r))

    def test_seedance20_timestamps(self):
        r = run(GOOD, platform="seedance-2.0")
        self.assertIn("SEEDANCE20_TIMESTAMPS", codes(r))


class References(unittest.TestCase):
    def test_unbound(self):
        r = run(GOOD, declared={"image": 3, "video": None, "audio": None})
        self.assertIn("REF_UNBOUND", codes(r))

    def test_over_declared(self):
        r = run(GOOD, declared={"image": 1, "video": None, "audio": None})
        self.assertIn("REF_INDEX_OVER_DECLARED", codes(r))

    def test_count_limit(self):
        r = run(GOOD, platform="seedance-2.0", declared={"image": 10, "video": None, "audio": None})
        self.assertIn("REF_COUNT_OVER_LIMIT", codes(r))

    def test_kling30_video_plus_images(self):
        r = run(GOOD + "\n只参考@视频1的运镜，不照搬人物。", platform="kling-3.0",
                declared={"image": 5, "video": 1, "audio": None})
        self.assertIn("REF_COUNT_OVER_LIMIT", codes(r))

    def test_seedance20_audio_only(self):
        text = GOOD.replace("@图片1", "参考").replace("@图片2", "参考") + "\n[音频1]"
        r = run(text, platform="seedance-2.0", duration=12, audio_seconds=12)
        self.assertIn("SEEDANCE20_AUDIO_ONLY", codes(r))

    def test_kling_syntax(self):
        r = run(GOOD, platform="kling-4.0")
        self.assertIn("REF_SYNTAX_PLATFORM", codes(r))

    def test_happywan_syntax(self):
        r = run(GOOD, platform="happywan")
        self.assertIn("HAPPYWAN_AT_REFERENCE", codes(r))

    def test_happywan_plain_reference_ok(self):
        text = GOOD.replace("@图片1", "图 1").replace("@图片2", "图 2")
        r = run(text, platform="happywan", declared={"image": 2, "video": None, "audio": None})
        self.assertNotIn("HAPPYWAN_AT_REFERENCE", codes(r))
        self.assertNotIn("REF_UNBOUND", codes(r))

    def test_video_seconds_not_reference(self):
        r = run(GOOD + "\n生成视频 12 秒。")
        self.assertEqual(r["references"]["video"], 0)

    def test_video_exclusion_missing(self):
        r = run(GOOD + "\n参考@视频1的运镜。")
        self.assertIn("VIDEO_REF_EXCLUSION_MISSING", codes(r))

    def test_video_exclusion_present(self):
        r = run(GOOD + "\n只参考@视频1的运镜轨迹，不照搬视频里的人物、服装和场景。")
        self.assertNotIn("VIDEO_REF_EXCLUSION_MISSING", codes(r))

    def test_priority_missing(self):
        r = run(GOOD + "\n参考@视频1的运镜，不照搬人物。")
        self.assertIn("REF_PRIORITY_MISSING", codes(r))

    def test_priority_present(self):
        r = run(GOOD + "\n参考@视频1的运镜，不照搬人物。人物以图片为准，运镜以视频为准。")
        self.assertNotIn("REF_PRIORITY_MISSING", codes(r))

    def test_kling30_prompt_length(self):
        r = run(GOOD + "很" * 3100, platform="kling-3.0")
        self.assertIn("PROMPT_TOO_LONG", codes(r))


class DensityRules(unittest.TestCase):
    def test_dense_fixture_is_clean(self):
        t = dense(12, target=2300)
        r = run(t, platform="seedance-2.5", density="original")
        self.assertTrue(r["ok"], r["findings"])
        for c in ("DENSITY_BELOW_FLOOR", "SEGMENT_TOO_LONG", "SEGMENT_STATE_RESTATE_MISSING", "SUBSECOND_WINDOW_MISSING",
                  "ENDING_SOUND_SUMMARY_MISSING", "ENDING_CONSISTENCY_SUMMARY_MISSING", "DEFAULTS_LINE_IN_PROMPT", "TIMELINE_OVERLAP"):
            self.assertNotIn(c, codes(r), r["findings"])
        self.assertEqual(r["density"], "original")
        self.assertGreaterEqual(r["body_chars"] / 12, cp.DENSITY_FLOOR)

    def test_default_density_is_original(self):
        r = cp.check(GOOD)
        self.assertEqual(r["density"], "original")
        self.assertIn("DENSITY_BELOW_FLOOR", codes(r))

    def test_below_floor_warns_with_numbers(self):
        r = run(GOOD, density="original")
        f = [x for x in r["findings"] if x["code"] == "DENSITY_BELOW_FLOOR"]
        self.assertEqual(len(f), 1)
        self.assertEqual(f[0]["level"], "warning")
        self.assertIn("2160", f[0]["message"])
        self.assertTrue(r["ok"])

    def test_floor_scales_with_duration(self):
        t = dense(12, target=2300)
        self.assertNotIn("DENSITY_BELOW_FLOOR", codes(run(t, density="original", duration=12)))
        self.assertIn("DENSITY_BELOW_FLOOR", codes(run(t, density="original", duration=15)))

    def test_compact_skips_original_only_rules(self):
        r = run(GOOD, density="compact")
        for c in ("DENSITY_BELOW_FLOOR", "SEGMENT_TOO_LONG", "SEGMENT_STATE_RESTATE_MISSING", "SUBSECOND_WINDOW_MISSING",
                  "ENDING_SOUND_SUMMARY_MISSING", "ENDING_CONSISTENCY_SUMMARY_MISSING"):
            self.assertNotIn(c, codes(r))
        self.assertEqual(r["density"], "compact")
        self.assertEqual(run(GOOD, density="精简")["density"], "compact")
        self.assertEqual(run(GOOD, density="原文密度")["density"], "original")

    def test_bad_density_value(self):
        with self.assertRaises(ValueError):
            cp.check(GOOD, density="verbose")

    def test_segment_longer_than_3s(self):
        t = dense(12, seg=4.0, target=2300)
        self.assertIn("SEGMENT_TOO_LONG", codes(run(t, density="original")))
        self.assertNotIn("SEGMENT_TOO_LONG", codes(run(t, density="compact")))
        self.assertNotIn("SEGMENT_TOO_LONG", codes(run(dense(12, seg=3.0, target=2300), density="original")))

    def test_segment_state_restate_missing(self):
        t = dense(12, target=2300, seg_text="{a:g}–{b:g}秒：她笑了一下。")
        r = run(t, density="original")
        f = [x for x in r["findings"] if x["code"] == "SEGMENT_STATE_RESTATE_MISSING"]
        self.assertEqual(len(f), 1, r["findings"])
        self.assertIn("灯光与环境", f[0]["message"])

    def test_subsecond_window_required_in_body(self):
        t = dense(12, target=2300, sub=False)
        self.assertIn("SUBSECOND_WINDOW_MISSING", codes(run(t, density="original")))
        self.assertNotIn("SUBSECOND_WINDOW_MISSING", codes(run(t, density="compact")))
        self.assertNotIn("SUBSECOND_WINDOW_MISSING", codes(run(dense(12, target=2300), density="original")))

    def test_subsecond_note_mentions_precision_risk_on_seedance25(self):
        r = run(dense(12, target=2300), platform="seedance-2.5", density="original")
        f = [x for x in r["findings"] if x["code"] == "SUBSECOND_WINDOW"]
        self.assertEqual(len(f), 1)
        self.assertIn("无法精确命中", f[0]["message"])
        r2 = run(dense(12, target=2300), platform="seedance-2.5", density="compact")
        self.assertIn("待实验", [x["message"] for x in r2["findings"] if x["code"] == "SUBSECOND_WINDOW"][0])

    def test_ending_two_summaries_required(self):
        r = run(dense(12, target=2300, ending=False), density="original")
        self.assertIn("ENDING_SOUND_SUMMARY_MISSING", codes(r))
        self.assertIn("ENDING_CONSISTENCY_SUMMARY_MISSING", codes(r))
        t = dense(12, target=2300).replace("一致性总结：人物的身体比例、坐姿、服装和针织开衫的垂坠前后保持一致。", "")
        r = run(t, density="original")
        self.assertNotIn("ENDING_SOUND_SUMMARY_MISSING", codes(r))
        self.assertIn("ENDING_CONSISTENCY_SUMMARY_MISSING", codes(r))

    def test_last_segment_does_not_swallow_ending(self):
        segs, ending = cp.split_segments(dense(12, target=2300))
        self.assertEqual(len(segs), 6)
        self.assertNotIn("一致性总结", segs[-1][2])
        self.assertIn("一致性总结", ending)

    def test_defaults_first_line_rule_still_active(self):
        r = run("[默认值] 平台 Seedance 2.5\n\n" + dense(12, target=2300), density="original")
        self.assertIn("DEFAULTS_LINE_IN_PROMPT", codes(r))

    def test_minor_rules_unchanged(self):
        r = run(GOOD.replace("二十六岁左右的成年东亚女性", "十六岁的东亚女孩"), density="original")
        self.assertIn("AGE_UNDER_18", codes(r))
        self.assertIn("MINOR_AMBIGUOUS_TERM", codes(r))
        self.assertFalse(r["ok"])


class PlatformLengthCap(unittest.TestCase):
    def test_kling30_floor_capped_to_recommended_length(self):
        # 15 s x 180 = 2700 > 2500 recommended: floor drops to 2500 and a note tells the writer to say so
        t = dense(14, seg=2.0, target=2550)
        r = run(t, platform="kling-3.0", density="original", duration=15)
        self.assertIn("DENSITY_PLATFORM_CAPPED", codes(r))
        self.assertNotIn("DENSITY_BELOW_FLOOR", codes(r), r["findings"])
        self.assertNotIn("PROMPT_TOO_LONG", codes(r))

    def test_kling30_below_capped_floor_still_warns(self):
        t = dense(14, seg=2.0, target=1500)
        r = run(t, platform="kling-3.0", density="original", duration=15)
        self.assertIn("DENSITY_BELOW_FLOOR", codes(r))
        self.assertIn("收低", [x["message"] for x in r["findings"] if x["code"] == "DENSITY_BELOW_FLOOR"][0])

    def test_kling30_over_hard_limit_is_error(self):
        t = dense(14, seg=2.0, target=3150)
        r = run(t, platform="kling-3.0", density="original", duration=15)
        self.assertIn("PROMPT_TOO_LONG", codes(r))
        self.assertFalse(r["ok"])

    def test_seedance_has_no_cap(self):
        r = run(dense(12, target=2300), platform="seedance-2.5", density="original")
        self.assertNotIn("DENSITY_PLATFORM_CAPPED", codes(r))

    def test_happywan_not_capped_at_target_density_but_hard_limit_errors(self):
        r = run(dense(12, target=2300), platform="happywan", density="original")
        self.assertNotIn("DENSITY_PLATFORM_CAPPED", codes(r))
        r = run(dense(12, target=25100), platform="happywan", density="original")
        self.assertIn("PROMPT_TOO_LONG", codes(r))


MULTI = """生成一段 12 秒、16:9 横屏的真人写实情感剧情视频，通过双人中景、女主侧面近景、手部特写和双人侧脸近景直接硬切连接。
画面整体曝光偏低，暖黄色主要色调，轻微颗粒，低锐度，自然浅景深，背景柔和虚化。
女主是一名二十六岁的成年东亚女性，鹅蛋脸，深黑色长发；她穿米白色针织开衫，袖口随抬手堆叠。男主是一名二十八岁的成年东亚男性，短发，穿深灰色衬衫，衣摆自然垂落。
女主表演：眼神柔软，表情克制，呼吸缓慢。男主表演：眼神疲惫，嘴角放松。
男主发声：低沉略沙哑的嗓音，音量约为正常交谈的一半，带轻微气声，句尾虚化。
场景是一间暖色客厅，背景是深色木墙和窗帘。
全局空间坐标与摄影轴线：以正对沙发的双人中景为空间基准，男主坐在画面左侧，女主坐在画面右侧；所有镜头都在沙发前方同一侧完成，不越轴。
0–3秒：双人中景，摄影机在沙发正前方约 2 米、坐姿胸口高度。男主在画面左侧，女主在画面右侧，两人肩膀相距约 30 厘米，她的左手放在膝盖上，呼吸起伏。
3–6秒：硬切至女主侧面近景，她的脸在画面中央偏右，朝向画面左侧，眼睛看向男主，嘴唇微抿，轻轻眨眼。男主低声说道：“别走。”
6–9秒：硬切至两人手部特写，男主的右手从画面左下方伸出，轻轻握住她的左手手腕，手指微微收紧，她的指尖轻颤。
9–12秒：硬切至双人侧脸近景，两人面对面，头部向彼此靠近，鼻尖错开约 2 厘米，嘴唇中心对齐后轻轻接触，形成温柔的亲吻，双眼缓慢闭合，呼吸放慢。
9.4秒左右，两人嘴唇距离约 3 厘米。10.1秒，嘴唇轻轻接触。
声音总结：男主的低语与嘴唇开合对应，背景只有轻微环境声，声音来自画面内。
连续性总锁：全程同一张沙发、同一个客厅、同一套服装，男主始终在画面左侧、女主始终在画面右侧，所有切镜遵循同一侧摄影轴线。"""


class MultiShot(unittest.TestCase):
    def test_auto_detects_multishot(self):
        r = run(MULTI)
        self.assertEqual(r["structure"], "multishot")
        self.assertEqual(r["shots"], 4)
        self.assertEqual(run(GOOD)["structure"], "oneshot")

    def test_multishot_fixture_has_no_warnings(self):
        r = run(MULTI, platform="happywan")
        self.assertTrue(r["ok"], r["findings"])
        self.assertEqual(r["counts"]["warning"], 0, r["findings"])
        for m in ("M14", "M15", "M16", "M17"):
            self.assertEqual(r["modules"][m]["status"], "present", m)

    def test_cuts_are_not_violations_in_multishot(self):
        c = codes(run(MULTI))
        for x in ("CUT_WORD_IN_ONESHOT", "ONESHOT_LOCK_INCOMPLETE", "SHOT_COUNT_UNDECLARED"):
            self.assertNotIn(x, c)

    def test_oneshot_rules_apply_to_oneshot(self):
        r = run(GOOD.replace("全程一镜到底，全程同一机位，不切镜头。", "全程一镜到底。"))
        self.assertIn("ONESHOT_LOCK_INCOMPLETE", codes(r))
        for m in ("M14", "M15", "M16", "M17"):
            self.assertIn(r["modules"][m]["status"], ("not_applicable", "present"))
        self.assertEqual(r["modules"]["M16"]["status"], "not_applicable")

    def test_structure_conflict(self):
        r = run(GOOD.replace("8–12秒：", "8–12秒：硬切至她的近景，"))
        self.assertIn("STRUCTURE_CONFLICT", codes(r))
        r2 = run(MULTI, structure="oneshot")
        self.assertIn("STRUCTURE_CONFLICT", codes(r2))
        self.assertEqual(r2["structure"], "oneshot")

    def test_explicit_multishot_needs_declaration(self):
        t = GOOD.replace("全程一镜到底，全程同一机位，不切镜头。", "")
        r = run(t, structure="multishot")
        self.assertEqual(r["structure"], "multishot")
        self.assertIn("MULTISHOT_UNDECLARED", codes(r))

    def test_spatial_axis_missing(self):
        t = MULTI.replace("全局空间坐标与摄影轴线：以正对沙发的双人中景为空间基准，男主坐在画面左侧，女主坐在画面右侧；所有镜头都在沙发前方同一侧完成，不越轴。\n", "")
        t = t.replace("所有切镜遵循同一侧摄影轴线", "画面保持稳定")
        r = run(t)
        self.assertIn("SPATIAL_AXIS_MISSING", codes(r))
        self.assertEqual(r["modules"]["M16"]["status"], "missing")

    def test_shot_label_missing_and_continuation_accepted(self):
        t = MULTI.replace("硬切至两人手部特写，", "")
        f = [x for x in run(t)["findings"] if x["code"] == "SHOT_LABEL_MISSING"]
        self.assertEqual(len(f), 1)
        self.assertIn("6–9秒", f[0]["message"])
        t2 = MULTI.replace("硬切至两人手部特写，", "镜头保持同一机位，")
        self.assertNotIn("SHOT_LABEL_MISSING", codes(run(t2)))

    def test_contact_geometry_missing(self):
        t = MULTI.replace("两人面对面，头部向彼此靠近，鼻尖错开约 2 厘米，嘴唇中心对齐后轻轻接触，形成温柔的亲吻", "两人亲吻")
        t = t.replace("9.4秒左右，两人嘴唇距离约 3 厘米。10.1秒，嘴唇轻轻接触。", "")
        t = t.replace("两人肩膀相距约 30 厘米，", "")
        t = t.replace("同一侧完成，不越轴", "同一侧完成")
        r = run(t)
        self.assertIn("CONTACT_GEOMETRY_MISSING", codes(r), r["findings"])
        self.assertNotIn("CONTACT_GEOMETRY_MISSING", codes(run(MULTI)))

    def test_contact_geometry_applies_to_oneshot_too(self):
        t = GOOD.replace("她放下杯子，转头看向窗外，嘴角微笑。", "她放下杯子，男友走进画面和她拥抱。")
        self.assertIn("CONTACT_GEOMETRY_MISSING", codes(run(t)))

    def test_intimacy_with_minor_term_is_error(self):
        t = MULTI.replace("女主是一名二十六岁的成年东亚女性", "女孩是一名二十六岁的成年东亚女性")
        r = run(t)
        self.assertIn("INTIMACY_MINOR_TERM", codes(r))
        self.assertFalse(r["ok"])

    def test_voice_section_missing_with_dialogue(self):
        t = MULTI.replace("男主发声：低沉略沙哑的嗓音，音量约为正常交谈的一半，带轻微气声，句尾虚化。\n", "")
        r = run(t)
        self.assertIn("VOICE_SECTION_MISSING", codes(r))
        self.assertEqual(r["modules"]["M15"]["status"], "missing")
        self.assertEqual(run(GOOD)["modules"]["M15"]["status"], "not_applicable")

    def test_duration_over_platform_suggests_happywan_or_split(self):
        t = MULTI.replace("12 秒", "45 秒")
        f = [x for x in run(t, platform="seedance-2.5", duration=45)["findings"] if x["code"] == "DURATION_OVER_PLATFORM"]
        self.assertEqual(len(f), 1)
        self.assertIn("happywan", f[0]["message"])
        self.assertIn("硬切处", f[0]["message"])
        self.assertNotIn("seedance-2.5、", f[0]["message"])
        self.assertNotIn("DURATION_OVER_PLATFORM", codes(run(t, platform="happywan", duration=45)))

    def test_kling30_shot_limit(self):
        extra = "".join(f"{12 + i * 2}–{14 + i * 2}秒：硬切至男主近景，他在画面左侧，眨眼。\n" for i in range(3))
        t = MULTI.replace("12 秒", "18 秒").replace("声音总结：", extra + "声音总结：")
        r = run(t, platform="kling-3.0")
        self.assertIn("KLING30_SHOT_LIMIT", codes(r))
        self.assertNotIn("KLING30_SHOT_LIMIT", codes(run(MULTI, platform="kling-3.0")))

    def test_seedance20_multishot_message(self):
        f = [x for x in run(MULTI, platform="seedance-2.0")["findings"] if x["code"] == "SEEDANCE20_TIMESTAMPS"]
        self.assertIn("Shot 1", f[0]["message"])

    def test_nested_subwindows_do_not_create_gap(self):
        t = MULTI.replace("3–6秒：硬切至女主侧面近景，", "3–6秒：硬切至女主侧面近景，\n3–4.5秒，她吸气。4.5–6秒，")
        self.assertNotIn("TIMELINE_GAP", codes(run(t)))
        self.assertIn("TIMELINE_GAP", codes(run(MULTI.replace("6–9秒", "7–9秒"))))

    def test_time_points_count_as_subsecond_beats(self):
        r = run(MULTI, density="original")
        self.assertNotIn("SUBSECOND_WINDOW_MISSING", codes(r))
        t = MULTI.replace("9.4秒左右，两人嘴唇距离约 3 厘米。10.1秒，嘴唇轻轻接触。", "")
        self.assertIn("SUBSECOND_WINDOW_MISSING", codes(run(t, density="original")))


class MultiShotDensity(unittest.TestCase):
    def pad(self, text, target):
        pad = ""
        while len(cp.re.sub(r"\s+", "", text + pad)) < target:
            pad += PAD
        return text.replace("场景是一间暖色客厅，", "场景是一间暖色客厅，" + pad)

    def test_floor_is_fixed_plus_per_second(self):
        floor = cp.MULTI_FIXED_FLOOR + cp.MULTI_PER_SECOND_FLOOR * 12
        self.assertNotIn("DENSITY_BELOW_FLOOR", codes(run(self.pad(MULTI, floor + 20), density="original")))
        f = [x for x in run(self.pad(MULTI, floor - 200), density="original")["findings"] if x["code"] == "DENSITY_BELOW_FLOOR"]
        self.assertEqual(len(f), 1)
        self.assertIn(str(floor), f[0]["message"])
        self.assertIn("多镜头", f[0]["message"])

    def test_long_multishot_floor_lower_per_second_than_oneshot(self):
        t = self.pad(MULTI.replace("12 秒", "45 秒").replace("9–12秒", "9–45秒"), 6200)
        r = run(t, density="original", duration=45)
        self.assertNotIn("DENSITY_BELOW_FLOOR", codes(r))
        self.assertIn("DENSITY_BELOW_FLOOR", codes(run(t, density="original", duration=45, structure="oneshot")))

    def test_segment_limit_is_4s_in_multishot(self):
        t = MULTI.replace("6–9秒", "6–8.5秒").replace("9–12秒", "8.5–12秒")
        self.assertNotIn("SEGMENT_TOO_LONG", codes(run(t, density="original")))
        t2 = MULTI.replace("6–9秒", "6–7.5秒").replace("9–12秒", "7.5–12秒")
        self.assertIn("SEGMENT_TOO_LONG", codes(run(t2, density="original")))

    def test_multishot_restate_facets(self):
        t = MULTI.replace("她的脸在画面中央偏右，朝向画面左侧，眼睛看向男主，嘴唇微抿，轻轻眨眼。", "她看着他。")
        f = [x for x in run(t, density="original")["findings"] if x["code"] == "SEGMENT_STATE_RESTATE_MISSING"]
        self.assertEqual(len(f), 1)
        self.assertIn("3–6秒", f[0]["message"])
        self.assertIn("画面方位", f[0]["message"])

    def test_ending_continuity_lock_and_consistency_note(self):
        r = run(MULTI, density="original")
        self.assertNotIn("ENDING_CONTINUITY_LOCK_MISSING", codes(r))
        cons = [x for x in r["findings"] if x["code"] == "ENDING_CONSISTENCY_SUMMARY_MISSING"]
        self.assertEqual(cons[0]["level"], "note")
        t = MULTI.replace("连续性总锁：全程同一张沙发、同一个客厅、同一套服装，男主始终在画面左侧、女主始终在画面右侧，所有切镜遵循同一侧摄影轴线。", "结尾：两人保持亲吻。")
        self.assertIn("ENDING_CONTINUITY_LOCK_MISSING", codes(run(t, density="original")))

    def test_bad_structure_value(self):
        with self.assertRaises(ValueError):
            cp.check(MULTI, structure="montage")


class Cli(unittest.TestCase):
    def _run(self, *args, text=GOOD):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "prompt 1.txt"
            p.write_text(text, encoding="utf-8")
            before = p.read_bytes()
            proc = subprocess.run([sys.executable, "-B", str(SCRIPT), str(p), *args],
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual(before, p.read_bytes())
            return proc

    def test_exit0_json(self):
        proc = self._run("--platform", "seedance-2.5", "--images", "2")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(json.loads(proc.stdout)["ok"])

    def test_exit1_on_error(self):
        proc = self._run("--platform", "seedance-2.0", "--duration", "20")
        self.assertEqual(proc.returncode, 1)

    def test_exit2_missing_file(self):
        proc = subprocess.run([sys.executable, "-B", str(SCRIPT), "/nonexistent/x.txt"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("INPUT_UNREADABLE", proc.stderr)

    def test_exit2_empty(self):
        proc = self._run(text="   \n")
        self.assertEqual(proc.returncode, 2)

    def test_exit2_bad_platform(self):
        proc = self._run("--platform", "veo")
        self.assertEqual(proc.returncode, 2)

    def test_density_flag_default_original_and_compact(self):
        proc = self._run("--format", "json")
        out = json.loads(proc.stdout)
        self.assertEqual(out["density"], "original")
        self.assertIn("DENSITY_BELOW_FLOOR", {x["code"] for x in out["findings"]})
        proc = self._run("--density", "compact")
        out = json.loads(proc.stdout)
        self.assertEqual(out["density"], "compact")
        self.assertNotIn("DENSITY_BELOW_FLOOR", {x["code"] for x in out["findings"]})
        proc = self._run("--density", "精简")
        self.assertEqual(json.loads(proc.stdout)["density"], "compact")

    def test_exit2_bad_density(self):
        self.assertEqual(self._run("--density", "verbose").returncode, 2)

    def test_structure_flag(self):
        proc = self._run("--structure", "multishot", "--format", "json", text=MULTI)
        self.assertEqual(json.loads(proc.stdout)["structure"], "multishot")
        proc = self._run("--structure", "oneshot", text=GOOD)
        self.assertEqual(json.loads(proc.stdout)["structure"], "oneshot")
        self.assertEqual(self._run("--structure", "montage").returncode, 2)

    def test_text_format(self):
        proc = self._run("--format", "text")
        self.assertIn("modules:", proc.stdout)


if __name__ == "__main__":
    unittest.main()
