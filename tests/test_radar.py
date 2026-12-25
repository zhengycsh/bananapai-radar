#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Comprehensive zero-dependency unit tests for bananapai-radar v7.5 (covers all 6 Python scripts)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_rss_signals  # noqa: E402
import notify_feishu  # noqa: E402
import radar_gate  # noqa: E402
import render_decision_board  # noqa: E402
import setup_feishu  # noqa: E402
import watch_radar  # noqa: E402


class TestRadarV75(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.heat = json.loads((ROOT / "assets" / "heat_config.json").read_text(encoding="utf-8-sig"))
        cls.leaders = json.loads((ROOT / "assets" / "tech_leaders.json").read_text(encoding="utf-8-sig"))
        cls.sources = json.loads((ROOT / "assets" / "sources.json").read_text(encoding="utf-8-sig"))
        cls.top12 = json.loads((ROOT / "assets" / "top12.example.json").read_text(encoding="utf-8-sig"))

    def test_17_authoritative_sources_loaded_no_tophub(self):
        feeds = self.sources["rss_feeds"]
        self.assertEqual(len(feeds), 17)
        self.assertFalse(any("tophub" in f["url"].lower() for f in feeds))

    def test_top12_example_has_12_items_and_over_40pct_x(self):
        items = self.top12["items"]
        self.assertEqual(len(items), 12)
        x_cnt = sum(1 for it in items if render_decision_board.is_x_item(it))
        self.assertGreaterEqual(x_cnt, 5)

    def test_safe_xml_repairs_bare_ampersand(self):
        raw = b"<rss><channel><item><title>A & B AI News</title></item></channel></rss>"
        root = fetch_rss_signals.safe_parse_xml(raw)
        self.assertEqual(root.findtext(".//title"), "A & B AI News")

    def test_noise_filter_and_leader_detection(self):
        noisy, _ = fetch_rss_signals.is_noise("又一小米礼品流入二手鱼 9.9元", "https://example.com", self.heat)
        self.assertTrue(noisy)
        ldrs, is_act = fetch_rss_signals.detect_leaders("Sam Altman warns in new interview about AI limits", self.leaders)
        self.assertTrue(any(l["name_zh"] == "奥尔特曼" for l in ldrs))
        self.assertTrue(is_act)

    def test_radar_gate_title_checks_and_route(self):
        issues = radar_gate.check_title("封神！用 PR 改变世界", "封神！用 PR 改变世界过长字数")
        self.assertGreaterEqual(len(issues), 3)
        self.assertEqual(radar_gate.infer_route("Free AI workflow tips", []), "B")
        self.assertEqual(radar_gate.infer_route("Data leak scandal lawsuit", []), "C")

    def test_render_decision_board_pure_white_and_filters(self):
        html_out = render_decision_board.render_html(self.top12)
        self.assertIn("background:#FFFFFF", html_out)
        self.assertIn("大佬动态", html_out)
        self.assertIn("达标 ≥40%", html_out)
        self.assertIn("只看 X 热帖 (6)", html_out)

    def test_setup_feishu_save_and_skip(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "config.json"
            setup_feishu.save_config(cfg, {"first_run_prompted": True, "feishu": {"enabled": False}})
            loaded = notify_feishu.load_config(cfg)
            self.assertTrue(loaded["first_run_prompted"])
            _, _, enabled = notify_feishu.resolve_feishu_creds(cfg)
            self.assertFalse(enabled)

    def test_watch_dedup_and_mass_appeal_ordering(self):
        events = [
            {"event_id": "gh1", "title": "foo/bar — dev tool", "leaders": [], "heat": {"hot_score": 88, "participants": ["github"]}},
            {"event_id": "ld1", "title": "马斯克发布 Robotaxi 最新进展", "leaders": [{"name_zh": "马斯克"}], "heat": {"hot_score": 72, "participants": ["qbitai.com"]}},
        ]
        alerts = watch_radar.filter_new_alerts(events, {}, 72, 62)
        self.assertEqual(alerts[0]["event_id"], "ld1")
        alerts2 = watch_radar.filter_new_alerts(events, {"ld1": "2026-12-24T00:00:00+00:00", "gh1": "2026-12-24T00:00:00+00:00"}, 72, 62)
        self.assertEqual(alerts2, [])

    def test_feishu_schema2_pure_white_with_origin_and_icons(self):
        card_wrap = notify_feishu.build_interactive_card(
            [{"title": "Test", "primary_url": "https://example.com", "leaders": [{"name_zh": "马斯克"}], "heat": {"hot_score": 90, "participants": ["qbitai.com"]}}],
            origin="反重力 · bananapai-radar",
            trigger="每 3 小时自动巡检",
        )
        card = card_wrap["card"]
        self.assertEqual(card["schema"], "2.0")
        self.assertEqual(card["header"]["template"], "default")
        self.assertEqual(card["header"]["icon"]["tag"], "standard_icon")
        body_str = json.dumps(card, ensure_ascii=False)
        self.assertIn("反重力 · bananapai-radar", body_str)
        self.assertNotIn("`[", body_str)
        self.assertTrue(card["header"]["title"]["content"].startswith("📡【热点雷达】"))

    def test_feishu_notify_kind_differentiation(self):
        audit = notify_feishu.build_notify_card(
            "红队深审完毕：6 个 Skill 已加固上线",
            "全部通过",
            origin="反重力 · Skill 红队审计",
            trigger="6 仓加固上线回执",
        )["card"]
        self.assertTrue(audit["header"]["title"]["content"].startswith("🛡️【审计上线】"))
        self.assertEqual(audit["header"]["icon"]["token"], "flag_outlined")
        self.assertEqual(audit["header"]["icon"]["color"], "purple")
        self.assertEqual(audit["header"]["text_tag_list"][0]["color"], "purple")

        vid = notify_feishu.build_notify_card(
            "《欲望的钟摆》渲染完成",
            "2K 竖屏通过",
            kind="video",
        )["card"]
        self.assertTrue(vid["header"]["title"]["content"].startswith("🎬【视频成片】"))
        self.assertEqual(vid["header"]["icon"]["token"], "video_outlined")
        self.assertEqual(vid["header"]["icon"]["color"], "blue")

        err = notify_feishu.build_notify_card(
            "商汤接口 503 异常告警",
            "请检查重试",
        )["card"]
        self.assertTrue(err["header"]["title"]["content"].startswith("🚨【异常告警】"))
        self.assertEqual(err["header"]["icon"]["token"], "warning_outlined")
        self.assertEqual(err["header"]["icon"]["color"], "orange")


if __name__ == "__main__":
    unittest.main()
