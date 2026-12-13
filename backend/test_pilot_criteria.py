import unittest
from unittest.mock import Mock, patch
import pilot_criteria as pilot


class PilotAuditTests(unittest.TestCase):
    def setUp(self):
        self.meta = dict(width=1280, height=720, frames=[b"first", b"second"],
                         duration_sec=60, brightness=[100, 120])
        self.analyzer = Mock()
        self.analyzer.transcribe_audio.return_value = ("hello sir service plate torch " * 20, "en")
        self.analyzer.analyze_audio_quality.return_value = {}
        self.analyzer.analyze_video_quality.return_value = {"shake_level": "Severe", "quality_score": 10}

    def evaluate(self, audit):
        with patch.object(pilot, "_extract_video_metadata_and_frames", return_value=self.meta),              patch.object(pilot, "_evaluate_with_bedrock_vision", return_value=audit),              patch.object(pilot, "_capture_record", return_value={}):
            self.report = pilot.evaluate_pilot_video(__file__, __file__, self.analyzer,
                                                     recorded_duration_sec=60)
        self.assertFalse(self.report["passed"])
        self.assertLess(self.report["overall_score_pct"], 100)
        self.assertEqual(len(self.report["criteria"]), 22)
        return {r["id"]: r["status"] for r in self.report["criteria"]}

    def test_no_keyword_or_device_credit(self):
        rows = self.evaluate(None)
        self.assertEqual(rows[7], "PASS")
        self.assertEqual(rows[18], "FAIL")
        for cid in (2, 3, 9, 13, 14, 15, 16, 17, 19, 21, 22):
            self.assertEqual(rows[cid], "UNVERIFIED")

    def test_bad_evidence(self):
        rows = self.evaluate({"1": {"pass": "false", "evidence": "hello"},
                              "2": {"pass": True, "evidence": "Hello James"},
                              "9": {"pass": True, "frame": 2, "evidence": "plate"},
                              "21": {"pass": None}, "22": {"pass": True, "evidence": "torch"}})
        for cid in (1, 2, 9, 21, 22):
            self.assertEqual(rows[cid], "UNVERIFIED")

    def test_missing_measurements(self):
        self.meta.update(duration_sec=0, brightness=[10, 180], height=360)
        self.analyzer.transcribe_audio.return_value = ("Transcription failed: error", None)
        rows = self.evaluate({})
        self.assertEqual(rows[7], "UNVERIFIED")
        self.assertEqual(rows[10], "UNVERIFIED")
        self.assertEqual(rows[17], "FAIL")
        self.assertEqual(rows[20], "FAIL")

    def test_one_failure_blocks_approval(self):
        quotes = {
            1: "Hello", 2: "Hello Jane", 3: "from North Motors", 4: "I am your technician",
            5: "This personalized service video shows your vehicle inspection",
            6: "I will show you the condition of your car", 8: "Thank you",
            11: "tyres and brakes", 12: "4 mm above the minimum of 2 mm",
            14: "No further action needed"
        }
        speech = " ".join(quotes.values())
        self.analyzer.transcribe_audio.return_value = (speech + " " + speech + " Thank you", "en")
        self.analyzer.analyze_audio_quality.return_value = {
            "clarity_level": "Good", "detailed_analysis": {"noise_level": "Light"}}
        self.analyzer.analyze_video_quality.return_value = {"shake_level": "Stable"}
        audit = {str(k): {"pass": True, "evidence": v} for k, v in quotes.items()}
        audit["classification"] = {"type": "green", "quote": quotes[14]}
        for cid, observation in [(9, "Plate visible"), (21, "Gloves worn"), (22, "Gauge used")]:
            audit[str(cid)] = {"pass": True, "frame": 1, "evidence": observation}
        with patch.object(pilot, "_extract_video_metadata_and_frames", return_value=self.meta),              patch.object(pilot, "_evaluate_with_bedrock_vision", return_value=audit),              patch.object(pilot, "_capture_record", return_value={"camera_mp": 12, "software_version": "1"}),              patch.dict(pilot.os.environ, PILOT_LATEST_VERSION="1"):
            for status in (True, False, None):
                audit["21"]["pass"] = status
                report = pilot.evaluate_pilot_video(__file__, __file__, self.analyzer)
                self.assertEqual(report["passed"], status is True)
                self.assertEqual(report["overall_score_pct"] == 100, status is True)
                self.assertEqual([r["id"] for r in report["criteria"] if r["status"] == "NA"], [13, 15])
