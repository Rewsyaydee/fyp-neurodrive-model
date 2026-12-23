"""Tests for the review catalog, labels, aliases and questionnaires."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from neurodrive import questionnaires as q
from neurodrive import session_catalog as sc


def _write_csv(path: Path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


class QuestionnaireTests(unittest.TestCase):
    def test_stai6_reverse_scoring(self):
        result = q.score_stai6([1, 2, 3, 4, 1, 2])
        self.assertTrue(result["complete"])
        self.assertEqual(result["scored"], [4, 2, 3, 1, 4, 2])
        self.assertEqual(result["raw"], 16)
        self.assertAlmostEqual(result["normalized"], 53.33, places=2)

    def test_stai6_incomplete(self):
        result = q.score_stai6([1, 2, None, 4, 1, 2])
        self.assertFalse(result["complete"])
        self.assertIsNone(result["raw"])

    def test_ssq_flag_and_total(self):
        result = q.score_ssq([0, 1, 2, 0, 0, 0, 0, 0, 0, 3])
        self.assertTrue(result["complete"])
        self.assertEqual(result["total"], 6)
        self.assertTrue(result["any_flag"])
        self.assertEqual(result["flagged_items"], ["Headache", "Dizziness"])

    def test_nasa_tlx_mean(self):
        values = {"mental": 50, "physical": 50, "temporal": 50, "performance": 50, "effort": 50, "frustration": 50}
        self.assertEqual(q.score_nasa_tlx(values)["mean"], 50.0)

    def test_sam_validation(self):
        self.assertTrue(q.score_sam({"valence": 5, "arousal": 9})["complete"])
        self.assertFalse(q.score_sam({"valence": 10, "arousal": 0})["complete"])

    def test_required_completeness(self):
        questionnaires = {
            "post_calm": {"stai6": [1, 1, 1, 1, 1, 1], "sam": {"valence": 7, "arousal": 4}},
            "post_stress": {"stai6": [3, 3, 3, 3, 3, 3], "sam": {"valence": 3, "arousal": 8}},
        }
        self.assertTrue(q.required_completeness(questionnaires)["complete"])
        del questionnaires["post_stress"]["stai6"]
        result = q.required_completeness(questionnaires)
        self.assertFalse(result["complete"])
        self.assertIn("post_stress:stai6", result["missing"])

    @staticmethod
    def _full_questionnaires():
        return {
            "pre_session": {
                "pre_session_form": {
                    "age": 25,
                    "licence_years": 3,
                    "drive_frequency": "Daily",
                    "sim_experience": "None",
                    "motion_sickness": "Mild",
                    "health_change": "No",
                    "discomfort": "No",
                    "consent_ack": "Yes",
                }
            },
            "baseline": {
                "stai6": [1, 1, 1, 1, 1, 1],
                "sam": {"valence": 7, "arousal": 3},
                "ssq": [0] * 10,
            },
            "post_calm": {
                "stai6": [1, 1, 1, 1, 1, 1],
                "sam": {"valence": 7, "arousal": 4},
                "nasa_tlx": {"mental": 30, "physical": 30, "temporal": 30, "performance": 10, "effort": 30, "frustration": 20},
                "post_condition": {"stress_rating": 2, "demand_vs_normal": 2, "realism": 4, "engagement": 4, "control": 4, "monitoring": 3},
            },
            "post_stress": {
                "stai6": [3, 3, 3, 3, 3, 3],
                "sam": {"valence": 3, "arousal": 8},
                "nasa_tlx": {"mental": 80, "physical": 60, "temporal": 70, "performance": 40, "effort": 80, "frustration": 70},
                "post_condition": {"stress_rating": 8, "demand_vs_normal": 5, "realism": 4, "engagement": 5, "control": 3, "monitoring": 8},
            },
            "post_session": {
                "ssq": [1, 1, 0, 0, 0, 0, 0, 0, 0, 0],
                "post_session": {"overall": 4, "comfort": 4, "tired": 3, "motivation": 4},
            },
        }

    def test_schema_includes_pre_session_and_short_discomfort_checklist(self):
        schema = q.questionnaire_schema()
        ids = [tp["id"] for tp in schema["timepoints"]]
        self.assertEqual(ids, ["pre_session", "baseline", "post_calm", "post_stress", "post_session"])
        ssq = schema["instruments"]["ssq"]
        self.assertIn("short form", ssq["label"].lower())
        self.assertIn("not the full validated ssq", ssq["note"].lower())
        self.assertEqual(len(ssq["items"]), 10)

    def test_schedule_completeness_and_meta(self):
        data = self._full_questionnaires()
        schedule = q.schedule_completeness(data, {})
        self.assertTrue(schedule["complete"])
        self.assertEqual(schedule["missing"], [])
        self.assertTrue(q.required_completeness(data)["complete"])
        meta = {
            "baseline": {"status": "complete", "source": "live_gate", "administered_at_iso": "2026-01-01T10:00:00"},
            "post_calm": {"status": "skipped", "source": "live_gate", "skip_reason": "time_pressure"},
        }
        schedule = q.schedule_completeness(data, meta)
        self.assertFalse(schedule["complete"])
        self.assertEqual(schedule["skipped"], ["post_calm"])
        self.assertTrue(q.required_completeness(data)["complete"])
        rows = q.flatten_questionnaires(data, meta)
        by_tp = {row["timepoint"]: row for row in rows}
        self.assertEqual(by_tp["pre_session"]["pre_age"], 25)
        self.assertEqual(by_tp["baseline"]["source"], "live_gate")
        self.assertEqual(by_tp["post_calm"]["status"], "skipped")
        self.assertEqual(by_tp["post_calm"]["skip_reason"], "time_pressure")

    def test_validate_timepoint_submission(self):
        data = self._full_questionnaires()
        incomplete, errors = q.validate_timepoint_submission(
            "baseline", {"stai6": [1, 1, 1, 1, 1, 1]}
        )
        self.assertTrue(incomplete)
        self.assertTrue(errors)
        complete, errors = q.validate_timepoint_submission("baseline", data["baseline"])
        self.assertTrue(complete)
        self.assertEqual(errors, [])
        _, errors = q.validate_timepoint_submission("pre_session", {"age": 20})
        self.assertTrue(any("Pre-session" in error for error in errors))
        _, errors = q.validate_timepoint_submission("unknown", {})
        self.assertTrue(errors)


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name) / "data"
        self.raw = self.data_dir / "raw"
        self.labels = self.data_dir / "labels"
        self.raw.mkdir(parents=True)
        self.taxonomy = sc.load_taxonomy()
        self._make_session("S01")
        self._make_session("S02", started="2026-01-02T10:00:00", ended="2026-01-02T10:15:00")

    def tearDown(self):
        self.tmp.cleanup()

    def _make_session(self, sid: str, started="2026-01-01T10:00:00", ended="2026-01-01T10:15:00", display_name=None):
        start_lsl = 1000.0
        (self.raw / f"{sid}_session.json").write_text(
            json.dumps(
                {
                    "session": {
                        "id": sid,
                        "display_name": sid if display_name is None else display_name,
                        "started_at": started,
                        "ended_at": ended,
                        "active": False,
                    },
                    "stream": {"name": "Muse-Test", "connected": True},
                    "counts": {"samples": 1000, "features": 900, "markers": 2},
                    "segments": [],
                }
            ),
            encoding="utf-8",
        )
        header = [
            "sequence", "timestamp_lsl_s", "timestamp_iso", "delta", "theta", "alpha", "beta", "gamma",
            "theta_beta_ratio", "alpha_sum_ratio", "high_freq_ratio", "anxiety", "anxiety_label",
            "anxiety_method", "signal_quality", "bad_channels", "heart_rate",
            "heart_rate_available", "stream_name", "sample_rate", "channel_quality",
        ]
        rows = []
        for index in range(900):
            rows.append(
                [
                    index, f"{start_lsl + index:.3f}", "2026-01-01T10:00:00", 10, 20, 20, 30, 20,
                    1.5, 0.2, 0.6, 50.0, "medium", "test", 90.0, "", 0, 0, "Muse-Test", 256.0, "{}",
                ]
            )
        _write_csv(self.raw / f"{sid}_features.csv", header, rows)
        _write_csv(
            self.raw / f"{sid}_markers.csv",
            ["event_index", "marker", "label", "lsl_time_s", "host_time_iso", "source", "session_id"],
            [
                [0, "SESSION_START", "session", start_lsl, started, "DASHBOARD", sid],
                [1, "SESSION_END", "session", start_lsl + 900, ended, "DASHBOARD", sid],
            ],
        )
        _write_csv(
            self.raw / f"{sid}_telemetry.csv",
            ["timestamp_lsl_s", "host_time_iso", "session_id", "source", "steering_raw", "steering_deg_est",
             "throttle_raw", "throttle_pct", "brake_raw", "brake_pct", "clutch_raw", "clutch_pct", "buttons"],
            [[start_lsl + i, started, sid, "G29", 0.0, 0.0, 0.0, 20.0, 0.0, 0.0, 0.0, 0.0, ""] for i in range(10)],
        )
        _write_csv(
            self.raw / f"{sid}_game_events.csv",
            ["timestamp_lsl_s", "host_time_iso", "session_id", "segment_id", "event_type", "steer_raw",
             "steer_deg_est", "throttle_raw", "throttle_pct", "brake_raw", "brake_pct", "gap_ms", "api_status", "note"],
            [[start_lsl + 100, started, sid, "", "HARD_BRAKE", 0, 0, 0, 0, 0.9, 95, "", 200, "test"]],
        )

    def _labels_payload(self, start_lsl=1000.0):
        return {
            "condition_order": "CALM_STRESS",
            "include": True,
            "exclude_reason": "",
            "session_tags": ["calm_traffic", "rain"],
            "notes": "test session",
            "segments": [
                {"id": "seg-calm", "start_lsl_s": start_lsl, "end_lsl_s": start_lsl + 360, "condition": "CALM",
                 "tags": ["calm_traffic"], "feeling": "calm", "notes": "", "source": "manual"},
                {"id": "seg-stress", "start_lsl_s": start_lsl + 420, "end_lsl_s": start_lsl + 780, "condition": "STRESS",
                 "tags": ["heavy_traffic", "rain"], "feeling": "anxious", "notes": "", "source": "manual"},
            ],
            "questionnaires": {
                "post_calm": {"stai6": [1, 1, 1, 1, 1, 1], "sam": {"valence": 7, "arousal": 4}},
                "post_stress": {"stai6": [3, 3, 3, 3, 3, 3], "sam": {"valence": 3, "arousal": 8}},
            },
        }

    def test_segments_from_markers_unclosed(self):
        markers = [
            {"marker": "CALM_START", "lsl_time_s": 10.0},
            {"marker": "CALM_END", "lsl_time_s": 70.0},
            {"marker": "STRESS_START", "lsl_time_s": 80.0},
        ]
        segments, unclosed = sc.segments_from_markers(markers, 0.0, self.taxonomy)
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0]["condition"], "CALM")
        self.assertEqual(len(unclosed), 1)
        self.assertEqual(unclosed[0]["marker"], "STRESS_START")

    def test_validate_overlap_and_unknown_condition(self):
        payload = self._labels_payload()
        payload["segments"][1]["start_lsl_s"] = 1300.0
        cleaned, errors = sc.validate_label_payload(payload, self.taxonomy)
        self.assertTrue(any("overlap" in error for error in errors))
        payload = self._labels_payload()
        payload["segments"][0]["condition"] = "NOPE"
        _, errors = sc.validate_label_payload(payload, self.taxonomy)
        self.assertTrue(any("unknown condition" in error for error in errors))

    def test_manifest_ready_flow_and_aliases(self):
        manifest = sc.build_manifest(data_dir=self.data_dir, write=True)
        self.assertEqual(len(manifest["sessions"]), 2)
        self.assertTrue(all(item["status"] == "needs_labels" for item in manifest["sessions"]))
        first_alias = manifest["sessions"][0]["alias"]
        self.assertRegex(first_alias, r"^P\d{2}$")

        cleaned, errors = sc.save_labels("S01", self._labels_payload(), self.taxonomy, labels_dir=self.labels)
        self.assertEqual(errors, [])
        self.assertIsNotNone(cleaned)
        manifest = sc.build_manifest(data_dir=self.data_dir, write=True)
        s01 = next(item for item in manifest["sessions"] if item["id"] == "S01")
        self.assertEqual(s01["status"], "ready")
        self.assertEqual(s01["conditions"]["CALM"], 360.0)
        self.assertEqual(s01["conditions"]["STRESS"], 360.0)
        self.assertTrue(s01["questionnaire_complete"])
        self.assertEqual(s01["quality"]["valid_pct"], 100.0)
        self.assertIn("heavy_traffic", s01["tags"])
        self.assertTrue((self.data_dir / "metadata" / "session_manifest.csv").exists())

        # label alias update + uniqueness validation
        payload = self._labels_payload()
        payload["alias"] = "P99"
        _, errors = sc.save_labels("S01", payload, self.taxonomy, labels_dir=self.labels)
        self.assertEqual(errors, [])
        self.assertEqual(sc.load_aliases(self.labels)["S01"], "P99")
        payload["alias"] = "P02"  # used by S02 -> rejected
        _, errors = sc.save_labels("S01", payload, self.taxonomy, labels_dir=self.labels)
        self.assertTrue(any("already used" in error for error in errors))

    def test_two_bad_channels_are_not_ready_even_with_high_average_score(self):
        # Average score 75/100 with AF7 and TP10 bad must not count as clean data.
        header = [
            "sequence", "timestamp_lsl_s", "timestamp_iso", "delta", "theta", "alpha", "beta", "gamma",
            "theta_beta_ratio", "alpha_sum_ratio", "high_freq_ratio", "anxiety", "anxiety_label",
            "anxiety_method", "signal_quality", "bad_channels", "artifact_flag", "valid_channel_count",
            "bad_reasons", "heart_rate", "heart_rate_available", "stream_name", "sample_rate", "channel_quality",
        ]
        rows = []
        for index in range(900):
            rows.append(
                [
                    index, f"{1000.0 + index:.3f}", "2026-01-01T10:00:00", 10, 20, 20, 30, 20,
                    1.5, 0.2, 0.6, 50.0, "medium", "test", 75.0, "AF7;TP10", 1, 2,
                    "AF7:amplitude; TP10:amplitude", 0, 0, "Muse-Test", 256.0, "{}",
                ]
            )
        _write_csv(self.raw / "S01_features.csv", header, rows)
        sc.save_labels("S01", self._labels_payload(), self.taxonomy, labels_dir=self.labels)
        manifest = sc.build_manifest(data_dir=self.data_dir, write=False)
        s01 = next(item for item in manifest["sessions"] if item["id"] == "S01")
        self.assertEqual(s01["quality"]["valid_pct"], 0.0)
        self.assertEqual(s01["status"], "needs_review")
        codes = [flag["code"] for flag in s01["flags"]]
        self.assertIn("low_quality", codes)

    def test_excluded_and_empty_status(self):
        payload = self._labels_payload()
        payload["include"] = False
        payload["exclude_reason"] = "test_session"
        sc.save_labels("S01", payload, self.taxonomy, labels_dir=self.labels)
        manifest = sc.build_manifest(data_dir=self.data_dir, write=False)
        s01 = next(item for item in manifest["sessions"] if item["id"] == "S01")
        self.assertEqual(s01["status"], "excluded")
        # Remove features -> empty
        (self.raw / "S02_features.csv").unlink()
        meta = json.loads((self.raw / "S02_session.json").read_text(encoding="utf-8"))
        meta["counts"]["samples"] = 0
        (self.raw / "S02_session.json").write_text(json.dumps(meta), encoding="utf-8")
        manifest = sc.build_manifest(data_dir=self.data_dir, write=False)
        s02 = next(item for item in manifest["sessions"] if item["id"] == "S02")
        self.assertEqual(s02["status"], "empty")

    def test_questionnaire_meta_roundtrip_in_session_detail(self):
        payload = self._labels_payload()
        payload["questionnaire_meta"] = {
            "baseline": {"status": "complete", "source": "live_gate", "administered_at_iso": "2026-01-01T10:02:00"}
        }
        cleaned, errors = sc.save_labels("S01", payload, self.taxonomy, labels_dir=self.labels)
        self.assertEqual(errors, [])
        self.assertEqual(cleaned["questionnaire_meta"]["baseline"]["source"], "live_gate")
        detail = sc.session_detail("S01", data_dir=self.data_dir)
        self.assertEqual(detail["questionnaires"]["meta"]["baseline"]["status"], "complete")
        self.assertIn("baseline", detail["questionnaires"]["status"])
        self.assertIn("schedule", detail["questionnaires"])

    def test_actual_session_names_displayed_while_export_aliases_remain(self):
        s01_meta_path = self.raw / "S01_session.json"
        s01_meta = json.loads(s01_meta_path.read_text(encoding="utf-8"))
        s01_meta["session"]["display_name"] = "mainmin"
        s01_meta_path.write_text(json.dumps(s01_meta), encoding="utf-8")
        s02_meta_path = self.raw / "S02_session.json"
        s02_meta = json.loads(s02_meta_path.read_text(encoding="utf-8"))
        s02_meta["session"]["display_name"] = ""
        s02_meta_path.write_text(json.dumps(s02_meta), encoding="utf-8")

        manifest = sc.build_manifest(data_dir=self.data_dir, write=True)
        s01 = next(item for item in manifest["sessions"] if item["id"] == "S01")
        s02 = next(item for item in manifest["sessions"] if item["id"] == "S02")
        self.assertEqual(s01["display_name"], "mainmin")
        self.assertEqual(s02["display_name"], "S02")
        self.assertRegex(s01["alias"], r"^P\d{2}$")
        self.assertRegex(s02["alias"], r"^P\d{2}$")
        aliases = sc.load_aliases(self.labels)
        self.assertEqual(aliases["S01"], s01["alias"])
        self.assertEqual(aliases["S02"], s02["alias"])

        with (self.data_dir / "metadata" / "session_manifest.csv").open("r", newline="", encoding="utf-8") as handle:
            csv_rows = {row["alias"]: row for row in csv.DictReader(handle)}
        self.assertEqual(csv_rows[s01["alias"]]["display_name"], "mainmin")
        self.assertEqual(csv_rows[s02["alias"]]["display_name"], "S02")

        detail = sc.session_detail("S01", data_dir=self.data_dir)
        self.assertEqual(detail["display_name"], "mainmin")
        self.assertEqual(detail["summary"]["display_name"], "mainmin")

        cleaned, errors = sc.save_labels("S01", self._labels_payload(), self.taxonomy, labels_dir=self.labels)
        self.assertEqual(errors, [])
        self.assertIsNotNone(cleaned)

        from tools import review_app

        old_data_dir = review_app.DATA_DIR
        review_app.DATA_DIR = self.data_dir
        try:
            client = review_app.app.test_client()
            sessions_payload = client.get("/api/sessions").get_json()
            self.assertTrue(sessions_payload["ok"])
            api_s01 = next(
                item for item in sessions_payload["manifest"]["sessions"] if item["id"] == "S01"
            )
            self.assertEqual(api_s01["display_name"], "mainmin")
            self.assertEqual(api_s01["alias"], aliases["S01"])

            detail_payload = client.get("/api/session/S01").get_json()
            self.assertTrue(detail_payload["ok"])
            self.assertEqual(detail_payload["display_name"], "mainmin")
            self.assertEqual(detail_payload["summary"]["display_name"], "mainmin")
            self.assertEqual(detail_payload["alias"], aliases["S01"])

            compare_payload = client.get("/api/compare").get_json()
            self.assertTrue(compare_payload["ok"])
            self.assertEqual(len(compare_payload["sessions"]), 1)
            compare_row = compare_payload["sessions"][0]
            self.assertEqual(compare_row["display_name"], "mainmin")
            self.assertEqual(compare_row["alias"], aliases["S01"])
        finally:
            review_app.DATA_DIR = old_data_dir


if __name__ == "__main__":
    unittest.main()
