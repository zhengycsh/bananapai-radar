#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zero-dependency unit tests for bananapai-radar v7.1."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_rss_signals  # noqa: E402
import notify_feishu  # noqa: E402
import watch_radar  # noqa: E402


class TestRadarV7(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.heat = json.loads((ROOT / "assets" / "heat_config.json").read_text(encoding="utf-8-sig"))
        cls.leaders = json.loads((ROOT / "assets" / "tech_leaders.json").read_text(encoding="utf-8-sig"))
        cls.sources = json.loads((ROOT / "assets" / "sources.json").read_text(encoding="utf-8-sig"))

    def test_17_authoritative_sources_loaded_no_tophub(self):
        feeds = self.sources["rss_feeds"]
        self.assertEqual(len(feeds), 17)
        self.assertFalse(any("tophub" in f["url"].lower() for f in feeds))

    def test_noise_filter_blocks_clickbait_and_patch_notes(self):
        noisy, _ = fetch_rss_signals.is_noise("又一小米礼品流入二手鱼 9.9元", "https://example.com", self.heat)
        self.assertTrue(noisy)
        clean, _ = fetch_rss_signals.is_noise("马斯克开启 Cybercab 交付", "https://qbitai.com/1", self.heat)
        self.assertFalse(clean)

    def test_leader_detection_and_action_boost(self):
        ldrs, is_act = fetch_rss_signals.detect_leaders("Sam Altman warns in new interview about AI limits", self.leaders)
        self.assertTrue(any(l["name_zh"] == "奥尔特曼" for l in ldrs))
        self.assertTrue(is_act)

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


if __name__ == "__main__":
    unittest.main()
