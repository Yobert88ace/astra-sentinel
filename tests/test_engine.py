import copy
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import sentinel


def fixtures():
    config = json.loads((ROOT / "examples" / "config.json").read_text(encoding="utf-8"))
    event = json.loads((ROOT / "examples" / "event.json").read_text(encoding="utf-8"))
    return config, event


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.config, self.event = fixtures()
        self.state = {"version": 1, "alarms": []}

    def check(self, instant="2026-12-15T23:58:20+08:00"):
        return sentinel.evaluate(self.config, self.event, datetime.fromisoformat(instant), self.state)

    def test_midnight_uses_actual_alarm_time(self):
        result = self.check()
        self.assertTrue(result["allowed"])
        self.assertEqual(result["scheduled_at"], "2026-12-16T00:02:00+08:00")
        self.assertTrue(result["quiet_hours"])
        self.assertEqual(result["minimum_level"], "red")
        self.assertEqual(result["score"], 100)

    def test_orange_day_allowed_but_orange_after_midnight_blocked(self):
        self.event["scores"]["impact"] = 5
        self.assertTrue(self.check("2026-12-15T23:55:00+08:00")["allowed"])
        midnight = self.check()
        self.assertEqual(midnight["level"], "orange")
        self.assertFalse(midnight["allowed"])
        self.assertIsNone(midnight["muse_instruction"])

    def test_unverified_never_red_or_allowed(self):
        self.event["verified"] = False
        result = self.check()
        self.assertEqual(result["level"], "orange")
        self.assertFalse(result["red_eligible"])
        self.assertFalse(result["allowed"])
        self.assertIn("消息未核验", result["blockers"])

    def test_red_gates_and_yellow_threshold(self):
        self.event["morning_loss"] = False
        result = self.check("2026-12-15T23:52:00+08:00")
        self.assertEqual(result["level"], "orange")
        self.assertTrue(result["allowed"])
        self.event["scores"] = dict(relevance=15, impact=15, urgency=15, scarcity=5, virality=0)
        self.assertEqual(self.check()["level"], "yellow")

    def test_topic_expiry_and_future_date(self):
        self.event["topic"] = "其他"
        self.assertFalse(self.check()["allowed"])
        self.event["topic"] = "AI 新品"
        self.event["expires_at"] = "2026-12-16T00:01:00+08:00"
        self.assertFalse(self.check()["allowed"])
        self.event["expires_at"] = "2026-12-16T01:00:00+08:00"
        self.event["published_at"] = "2026-12-16T00:03:00+08:00"
        self.assertFalse(self.check()["allowed"])

    def test_dedupe_major_update_and_daily_limit(self):
        first = self.check()
        sentinel.record_reservation(self.state, first, self.config, self.event)
        self.assertFalse(self.check()["allowed"])
        self.event["update_id"] = "major-2"
        self.event["material_update"] = True
        self.assertTrue(self.check()["allowed"])
        sentinel.record_reservation(self.state, self.check(), self.config, self.event)
        self.event["update_id"] = "major-3"
        self.assertTrue(self.check()["allowed"])
        sentinel.record_reservation(self.state, self.check(), self.config, self.event)
        self.event["update_id"] = "major-4"
        self.assertFalse(self.check()["allowed"])
        self.assertIn("预计响铃日期已达到每日提醒上限", self.check()["blockers"])

    def test_invalid_config_and_event(self):
        self.config["red_score"] = 75
        with self.assertRaises(sentinel.InputError):
            self.check()
        self.config["red_score"] = 90
        self.event["scores"]["impact"] = True
        with self.assertRaises(sentinel.InputError):
            self.check()
        self.event["scores"]["impact"] = 25
        self.event["expires_at"] = "2026-12-16T01:00:00"
        with self.assertRaises(sentinel.InputError):
            self.check()

    def test_overnight_custom_window(self):
        self.config.update(mode="custom", quiet_start="22:00", quiet_end="06:00", day_min="orange", night_min="red")
        self.assertTrue(self.check()["quiet_hours"])
        self.assertFalse(self.check("2026-12-15T10:00:00+08:00")["quiet_hours"])

    def test_off_mode_blocks_red_day_and_night_even_with_other_thresholds(self):
        self.config.update(mode="off", day_min="orange", night_min="red")
        for instant in ("2026-12-15T23:52:00+08:00", "2026-12-15T23:58:20+08:00"):
            result = self.check(instant)
            self.assertEqual(result["level"], "red")
            self.assertEqual(result["minimum_level"], "off")
            self.assertFalse(result["allowed"])
            self.assertIsNone(result["muse_instruction"])
            self.assertIn("摆烂模式已关闭全部提醒", result["blockers"])
        self.config.update(mode="custom", day_min="off", night_min="off")
        result = self.check("2026-12-15T23:52:00+08:00")
        self.assertFalse(result["allowed"])
        self.assertIn("自定义模式已关闭全部提醒", result["blockers"])

    def test_off_mode_reserve_refused_and_retry_stops_after_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config_path = base / "config.json"
            state = base / "state.json"
            args = [sys.executable, str(ROOT / "scripts" / "sentinel.py"), "--config", str(config_path),
                    "--event", str(ROOT / "examples" / "event.json"), "--now", "2026-12-15T23:58:20+08:00",
                    "--state", str(state)]
            def call(action):
                return subprocess.run(args + [action], text=True, capture_output=True, encoding="utf-8")
            self.config["mode"] = "off"
            config_path.write_text(json.dumps(self.config, ensure_ascii=False), encoding="utf-8")
            refused = call("--reserve")
            self.assertEqual(refused.returncode, 2)
            self.assertIn("不符合提醒条件", refused.stderr)
            self.assertFalse(state.exists())
            self.config["mode"] = "balanced"
            config_path.write_text(json.dumps(self.config, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(call("--reserve").returncode, 0)
            self.config["mode"] = "off"
            config_path.write_text(json.dumps(self.config, ensure_ascii=False), encoding="utf-8")
            blocked = call("--retry")
            self.assertEqual(blocked.returncode, 2)
            self.assertIn("已关闭全部提醒", blocked.stderr)
            saved = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(len(saved["alarms"]), 1)
            self.assertEqual(saved["alarms"][0]["retry_count"], 0)

    def test_receipt_requires_reserved_matching_voice_and_unique_id(self):
        first = self.check()
        sentinel.record_reservation(self.state, first, self.config, self.event)
        receipt = dict(source="muse_device", status="scheduled", device="iPhone", alarm_id="abc-1",
                       scheduled_at=first["scheduled_at"], sound="custom",
                       observed_at="2026-12-15T23:59:00+08:00")
        for field, value in (("sound", "unknown"), ("sound", "standard"),
                             ("status", "pending"), ("scheduled_at", "2026-12-16T00:03:00+08:00")):
            bad = copy.deepcopy(receipt)
            bad[field] = value
            with self.assertRaises(sentinel.InputError):
                sentinel.record_receipt(self.state, self.event, bad)
        confirmed = sentinel.record_receipt(self.state, self.event, receipt)
        self.assertEqual(confirmed["status"], "confirmed")
        with self.assertRaises(sentinel.InputError):
            sentinel.record_receipt(self.state, self.event, receipt)
        self.event["update_id"] = "major-2"
        self.event["material_update"] = True
        second = self.check()
        sentinel.record_reservation(self.state, second, self.config, self.event)
        with self.assertRaises(sentinel.InputError):
            sentinel.record_receipt(self.state, self.event, receipt)

    def test_read_only_cli_and_concurrent_reserve(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            args = [sys.executable, str(ROOT / "scripts" / "sentinel.py"), "--config", str(ROOT / "examples" / "config.json"),
                    "--event", str(ROOT / "examples" / "event.json"), "--now", "2026-12-15T23:58:20+08:00", "--state", str(state)]
            run = subprocess.run(args, text=True, capture_output=True, encoding="utf-8")
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertFalse(state.exists())
            p1 = subprocess.Popen(args + ["--reserve"], text=True, encoding="utf-8", stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            p2 = subprocess.Popen(args + ["--reserve"], text=True, encoding="utf-8", stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            _, e1 = p1.communicate(timeout=10)
            _, e2 = p2.communicate(timeout=10)
            self.assertEqual(sorted((p1.returncode, p2.returncode)), [0, 2], (e1, e2))
            saved = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(len(saved["alarms"]), 1)
            retry = subprocess.run(args + ["--retry"], text=True, capture_output=True, encoding="utf-8")
            self.assertEqual(retry.returncode, 0, retry.stderr)
            retry_result = json.loads(retry.stdout)
            self.assertEqual(retry_result["state"], "pending_retry")
            self.assertEqual(retry_result["scheduled_at"], saved["alarms"][0]["scheduled_at"])
            self.assertEqual(len(json.loads(state.read_text(encoding="utf-8"))["alarms"]), 1)
            exhausted = subprocess.run(args + ["--retry"], text=True, capture_output=True, encoding="utf-8")
            self.assertEqual(exhausted.returncode, 2)
            self.assertIn("最多重试一次", exhausted.stderr)

    def test_retry_rejects_revoked_signal_config_change_and_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            state = base / "state.json"
            event_path = base / "event.json"
            config_path = base / "config.json"
            event_path.write_text(json.dumps(self.event, ensure_ascii=False), encoding="utf-8")
            config_path.write_text(json.dumps(self.config, ensure_ascii=False), encoding="utf-8")
            args = [sys.executable, str(ROOT / "scripts" / "sentinel.py"), "--config", str(config_path),
                    "--event", str(event_path), "--state", str(state)]
            def call(now, action):
                return subprocess.run(args + ["--now", now, action], text=True, capture_output=True, encoding="utf-8")
            self.assertEqual(call("2026-12-15T23:58:20+08:00", "--reserve").returncode, 0)
            self.event["verified"] = False
            event_path.write_text(json.dumps(self.event, ensure_ascii=False), encoding="utf-8")
            revoked = call("2026-12-15T23:59:00+08:00", "--retry")
            self.assertEqual(revoked.returncode, 2)
            self.assertIn("事件已改变", revoked.stderr)
            self.event["verified"] = True
            event_path.write_text(json.dumps(self.event, ensure_ascii=False), encoding="utf-8")
            self.config["nickname"] = "另一个称呼"
            config_path.write_text(json.dumps(self.config, ensure_ascii=False), encoding="utf-8")
            changed = call("2026-12-15T23:59:00+08:00", "--retry")
            self.assertEqual(changed.returncode, 2)
            self.assertIn("配置或事件已改变", changed.stderr)
            self.config["nickname"] = "朋友"
            config_path.write_text(json.dumps(self.config, ensure_ascii=False), encoding="utf-8")
            expired = call("2026-12-16T00:02:00+08:00", "--retry")
            self.assertEqual(expired.returncode, 2)
            self.assertIn("原预留时间已过", expired.stderr)
            saved = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(saved["alarms"][0]["retry_count"], 0)

    def test_event_identifier_matches_voice_tool(self):
        self.event["event_id"] = "../../bad"
        with self.assertRaises(sentinel.InputError):
            self.check()


if __name__ == "__main__":
    unittest.main()
