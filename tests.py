"""Test suite for AI2ML — agents, storage, and API endpoints."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from random import Random
import unittest

# Make sure we import from the project root
sys.path.insert(0, os.path.dirname(__file__))

from config import (
    AggregatorConfig,
    AppConfig,
    CollectorConfig,
    MonitorConfig,
    ProviderConfig,
    TrainerConfig,
    create_default_config,
)
from storage import DataStorage
from teaching import Teacher, TeacherConfig, Teaching, TeachingError, read_label
from agents import (
    AggregatorAgent,
    CollectorAgent,
    MonitorAgent,
    ProviderAgent,
    TrainerAgent,
)
from main import build_runtime, run_full_pipeline


# ── Helpers ──────────────────────────────────────────────────────────────────

def make_storage(tmp_dir: str) -> DataStorage:
    return DataStorage(storage_dir=tmp_dir)


def make_runtime(tmp_dir: str) -> dict:
    config = create_default_config()
    config.storage_dir = tmp_dir
    return build_runtime(config)


# ── Storage ───────────────────────────────────────────────────────────────────

class TestStorage(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.storage = make_storage(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _event(self, eid: str = "evt_test001") -> dict:
        from datetime import UTC, datetime
        return {
            "id": eid,
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "source": "test",
            "type": "classification",
            "behavior_type": "user_engagement",
            "user_id": "user_001",
            "payload": {"input_tokens": 50, "output_tokens": 20, "cache_hit": False,
                        "confidence": 0.9, "resolution": "accepted", "latency_ms": 100},
            "metadata": {"llm_used": True, "sampled": False, "duration_hours": 1, "observation_index": 1},
        }

    def test_append_events_stores_correctly(self):
        event = self._event()
        count = self.storage.append_events([event])
        self.assertEqual(count, 1)
        self.assertEqual(self.storage.event_count, 1)

    def test_duplicate_events_are_ignored(self):
        event = self._event()
        self.storage.append_events([event])
        count = self.storage.append_events([event])  # same id
        self.assertEqual(count, 0)
        self.assertEqual(self.storage.event_count, 1)

    def test_list_events_returns_stored_events(self):
        self.storage.append_events([self._event("e1"), self._event("e2")])
        events = self.storage.list_events(limit=None)
        self.assertEqual(len(events), 2)

    def test_list_events_limit(self):
        for i in range(10):
            self.storage.append_events([self._event(f"evt_{i:03d}")])
        events = self.storage.list_events(limit=5)
        self.assertEqual(len(events), 5)

    def test_append_and_list_aggregates(self):
        rows = [{"run_id": "r1", "event_type": "classification", "created_at": "2026-01-01T00:00:00Z",
                 "suggested_tier": "ml", "repeat_score": 0.8}]
        self.storage.append_aggregates(rows)
        result = self.storage.list_aggregates(limit=None)
        self.assertEqual(len(result), 1)

    def test_register_and_get_model(self):
        model = {"model_id": "m1", "model_name": "test-model", "version": "v1",
                 "status": "trained", "framework": "heuristic", "created_at": "2026-01-01T00:00:00Z",
                 "rules": {}, "metrics": {"estimated_cost_savings": 0.5}}
        self.storage.register_model(model)
        result = self.storage.get_model(model_name="test-model")
        self.assertIsNotNone(result)
        self.assertEqual(result["model_id"], "m1")

    def test_activate_model(self):
        model = {"model_id": "m1", "model_name": "test-model", "version": "v1",
                 "status": "trained", "framework": "heuristic", "created_at": "2026-01-01T00:00:00Z",
                 "rules": {}, "metrics": {"estimated_cost_savings": 0.5}}
        self.storage.register_model(model)
        self.storage.activate_model("test-model", "m1")
        active = self.storage.get_active_model("test-model")
        self.assertIsNotNone(active)
        self.assertEqual(active["model_id"], "m1")

    def test_stats_reflects_stored_data(self):
        self.storage.append_events([self._event()])
        stats = self.storage.stats()
        self.assertEqual(stats["events"], 1)


# ── MonitorAgent ──────────────────────────────────────────────────────────────

class TestMonitorAgent(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        storage = make_storage(self._tmp.name)
        self.agent = MonitorAgent("monitor", MonitorConfig(), storage)

    def tearDown(self):
        self._tmp.cleanup()

    def test_monitor_returns_events(self):
        result = self.agent.monitor_behavior(event_count=10, seed=42)
        self.assertIn("events", result)
        self.assertEqual(len(result["events"]), 10)

    def test_event_structure(self):
        result = self.agent.monitor_behavior(event_count=1, seed=42)
        event = result["events"][0]
        for field in ("id", "timestamp", "source", "type", "behavior_type", "user_id", "payload", "metadata"):
            self.assertIn(field, event)

    def test_event_count_matches_config(self):
        result = self.agent.monitor_behavior(event_count=50, seed=1)
        self.assertEqual(result["event_count"], 50)
        self.assertEqual(len(result["events"]), 50)

    def test_behavior_type_propagated(self):
        result = self.agent.monitor_behavior(behavior_type="request_routing", event_count=5, seed=0)
        for event in result["events"]:
            self.assertEqual(event["behavior_type"], "request_routing")

    def test_agent_status_completed_after_run(self):
        self.agent.monitor_behavior(event_count=5, seed=0)
        self.assertEqual(self.agent.status, "completed")

    def test_llm_used_flag_present(self):
        result = self.agent.monitor_behavior(event_count=20, seed=7)
        for event in result["events"]:
            self.assertIn("llm_used", event["metadata"])


# ── CollectorAgent ────────────────────────────────────────────────────────────

class TestCollectorAgent(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.storage = make_storage(self._tmp.name)
        self.agent = CollectorAgent("collector", CollectorConfig(), self.storage)

    def tearDown(self):
        self._tmp.cleanup()

    def _valid_event(self, eid: str = "e1") -> dict:
        from datetime import UTC, datetime
        return {
            "id": eid,
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "source": "monitor",
            "type": "classification",
            "user_id": "u1",
            "payload": {"input_tokens": 10, "cache_hit": False, "confidence": 0.8,
                        "resolution": "accepted", "latency_ms": 50, "output_tokens": 5},
            "metadata": {"llm_used": True, "sampled": False, "duration_hours": 1, "observation_index": 1},
        }

    def test_valid_events_accepted(self):
        result = self.agent.submit_events([self._valid_event()])
        self.assertEqual(result["accepted"], 1)
        self.assertEqual(result["rejected"], 0)

    def test_missing_required_field_rejected(self):
        event = self._valid_event()
        del event["user_id"]
        result = self.agent.submit_events([event])
        self.assertEqual(result["accepted"], 0)
        self.assertEqual(result["rejected"], 1)

    def test_invalid_event_type_rejected(self):
        event = self._valid_event()
        event["type"] = "unknown_type_xyz"
        result = self.agent.submit_events([event])
        self.assertEqual(result["rejected"], 1)

    def test_events_persisted_to_storage(self):
        self.agent.submit_events([self._valid_event("e1"), self._valid_event("e2")])
        self.assertEqual(self.storage.event_count, 2)


# ── AggregatorAgent ───────────────────────────────────────────────────────────

class TestAggregatorAgent(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.storage = make_storage(self._tmp.name)
        monitor = MonitorAgent("monitor", MonitorConfig(), self.storage)
        collector = CollectorAgent("collector", CollectorConfig(), self.storage)
        self.agent = AggregatorAgent("aggregator", AggregatorConfig(), self.storage)
        # seed storage with events
        result = monitor.monitor_behavior(event_count=60, seed=42)
        collector.submit_events(result["events"])

    def tearDown(self):
        self._tmp.cleanup()

    def test_aggregation_produces_rows(self):
        result = self.agent.aggregate_raw_data()
        self.assertGreater(result["rows_written"], 0)

    def test_rows_have_required_fields(self):
        result = self.agent.aggregate_raw_data()
        for row in result.get("rows", []):
            for field in ("run_id", "event_type", "repeat_score", "suggested_tier", "llm_usage_rate"):
                self.assertIn(field, row)

    def test_suggested_tier_is_valid(self):
        result = self.agent.aggregate_raw_data()
        for row in result.get("rows", []):
            self.assertIn(row["suggested_tier"], ("ml", "llm"))

    def test_repeat_score_in_range(self):
        result = self.agent.aggregate_raw_data()
        for row in result.get("rows", []):
            score = float(row["repeat_score"])
            self.assertGreaterEqual(score, 0.0)
            self.assertLessEqual(score, 1.0)

    def test_run_id_assigned(self):
        result = self.agent.aggregate_raw_data()
        self.assertIsNotNone(result["run_id"])
        self.assertTrue(result["run_id"].startswith("agg_"))

    def test_empty_storage_returns_zero_rows(self):
        empty_storage = make_storage(tempfile.mkdtemp())
        agent = AggregatorAgent("aggregator", AggregatorConfig(), empty_storage)
        result = agent.aggregate_raw_data()
        self.assertEqual(result["rows_written"], 0)


# ── TrainerAgent ──────────────────────────────────────────────────────────────

class TestTrainerAgent(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.storage = make_storage(self._tmp.name)
        monitor = MonitorAgent("monitor", MonitorConfig(), self.storage)
        collector = CollectorAgent("collector", CollectorConfig(), self.storage)
        aggregator = AggregatorAgent("aggregator", AggregatorConfig(), self.storage)
        self.agent = TrainerAgent("trainer", TrainerConfig(), self.storage)
        result = monitor.monitor_behavior(event_count=60, seed=99)
        collector.submit_events(result["events"])
        aggregator.aggregate_raw_data()

    def tearDown(self):
        self._tmp.cleanup()

    def test_train_produces_model(self):
        result = self.agent.train_model()
        self.assertIsNotNone(result["model"])

    def test_model_has_required_fields(self):
        result = self.agent.train_model()
        model = result["model"]
        for field in ("model_id", "model_name", "version", "framework", "rules", "metrics"):
            self.assertIn(field, model)

    def test_rules_cover_event_types(self):
        result = self.agent.train_model()
        rules = result["model"]["rules"]
        self.assertGreater(len(rules), 0)
        for rule in rules.values():
            self.assertIn(rule["route_to"], ("ml", "llm"))

    def test_metrics_present(self):
        result = self.agent.train_model()
        metrics = result["model"]["metrics"]
        self.assertIn("estimated_cost_savings", metrics)
        self.assertIn("delegatable_event_ratio", metrics)

    def test_no_data_returns_no_model(self):
        empty_storage = make_storage(tempfile.mkdtemp())
        agent = TrainerAgent("trainer", TrainerConfig(), empty_storage)
        result = agent.train_model()
        self.assertIsNone(result["model"])
        self.assertEqual(result["status"], "no_data")


# ── ProviderAgent ─────────────────────────────────────────────────────────────

class TestProviderAgent(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        runtime = make_runtime(self._tmp.name)
        self.agents = runtime["agents"]
        self.storage = runtime["storage"]
        result = self.agents["monitor"].monitor_behavior(event_count=60, seed=77)
        self.agents["collector"].submit_events(result["events"])
        self.agents["aggregator"].aggregate_raw_data()
        self.train_result = self.agents["trainer"].train_model()

    def tearDown(self):
        self._tmp.cleanup()

    def test_deploy_succeeds(self):
        model = self.train_result["model"]
        result = self.agents["provider"].deploy_model_endpoint(
            model_name=model["model_name"],
            model_id=model["model_id"],
        )
        self.assertIn("deployment", result)

    def test_predict_returns_routing_decision(self):
        model = self.train_result["model"]
        self.agents["provider"].deploy_model_endpoint(
            model_name=model["model_name"],
            model_id=model["model_id"],
        )
        result = self.agents["provider"].predict({"event_type": "classification"})
        decision = result["decision"]
        self.assertIn(decision["route_to"], ("ml", "llm"))
        self.assertIn("confidence", decision)
        self.assertIn("should_delegate", decision)

    def test_predict_unseen_type_routes_to_llm(self):
        model = self.train_result["model"]
        self.agents["provider"].deploy_model_endpoint(
            model_name=model["model_name"],
            model_id=model["model_id"],
        )
        result = self.agents["provider"].predict({"event_type": "never_seen_type_xyz"})
        self.assertEqual(result["decision"]["route_to"], "llm")
        self.assertEqual(result["decision"]["reason"], "unseen event type")

    def test_predict_without_model_raises(self):
        empty_storage = make_storage(tempfile.mkdtemp())
        from config import ProviderConfig
        agent = ProviderAgent("provider", ProviderConfig(), empty_storage)
        with self.assertRaises(ValueError):
            agent.predict({"event_type": "classification"})


# ── Full Pipeline ─────────────────────────────────────────────────────────────

class TestFullPipeline(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self._tmp.cleanup()

    def test_run_full_pipeline_succeeds(self):
        config = create_default_config()
        config.storage_dir = self._tmp.name
        result = run_full_pipeline(
            behavior_type="user_engagement",
            event_count=60,
            config=config,
        )
        self.assertIn("monitor", result)
        self.assertIn("collector", result)
        self.assertIn("aggregator", result)
        self.assertIn("trainer", result)
        self.assertIn("provider", result)

    def test_pipeline_monitor_generates_events(self):
        config = create_default_config()
        config.storage_dir = self._tmp.name
        result = run_full_pipeline(event_count=30, config=config)
        self.assertEqual(result["monitor"]["event_count"], 30)

    def test_pipeline_collector_accepts_all_valid_events(self):
        config = create_default_config()
        config.storage_dir = self._tmp.name
        result = run_full_pipeline(event_count=30, config=config)
        self.assertEqual(result["collector"]["rejected"], 0)

    def test_pipeline_trains_a_model(self):
        config = create_default_config()
        config.storage_dir = self._tmp.name
        result = run_full_pipeline(event_count=60, config=config)
        self.assertIsNotNone(result["trainer"].get("model"))

    def test_pipeline_storage_reflects_results(self):
        config = create_default_config()
        config.storage_dir = self._tmp.name
        result = run_full_pipeline(event_count=30, config=config)
        self.assertGreater(result["storage"]["events"], 0)
        self.assertGreater(result["storage"]["aggregates"], 0)


# ── AI teaches ML ─────────────────────────────────────────────────────────────

FOOD, SPORT = "pizza soup bread cheese dinner cook oven sauce".split(), "goal match team player score league coach ball".split()


def sentence(rng):
    label = rng.choice(["food", "sport"])
    words = FOOD if label == "food" else SPORT
    return " ".join(rng.choice(words) for _ in range(5)) + f" {rng.randint(1, 9999)}", label


class TestTeaching(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.asked = []

    def tearDown(self):
        self._tmp.cleanup()

    def llm(self, instruction, labels, text):
        self.asked.append(text)
        return "food" if any(word in text.split() for word in FOOD) else "sport"

    def teaching(self, **options):
        return Teaching(self._tmp.name, ask_llm=options.pop("ask_llm", self.llm), seed=3, **options)

    def test_the_small_model_takes_over_and_survives_a_restart(self):
        teaching, rng = self.teaching(), Random(5)
        teaching.create("topic", "What is it about?", ["food", "sport"])
        first = [teaching.ask("topic", sentence(rng)[0])["by"] for _ in range(50)]
        self.assertEqual(set(first), {"llm"})
        for _ in range(60):
            teaching.ask("topic", sentence(rng)[0])
        self.assertTrue(teaching.report("topic")["ready"])
        again, before = self.teaching(check_share=0), len(self.asked)
        for _ in range(50):
            text, label = sentence(rng)
            answer = again.ask("topic", text)
            self.assertEqual(answer["label"], label)
        self.assertLess(len(self.asked) - before, 10)

    def test_it_never_takes_over_what_it_cannot_learn(self):
        coin, rng = Random(1), Random(2)
        teaching = self.teaching(ask_llm=lambda *_: coin.choice(["food", "sport"]))
        teaching.create("coin", "Heads or tails?", ["food", "sport"])
        self.assertEqual({teaching.ask("coin", sentence(rng)[0])["by"] for _ in range(110)}, {"llm"})

    def test_an_unknown_text_goes_to_the_llm(self):
        teaching, rng = self.teaching(), Random(5)
        teaching.create("topic", "What is it about?", ["food", "sport"])
        for _ in range(110):
            teaching.ask("topic", sentence(rng)[0])
        self.assertEqual(teaching.ask("topic", "zzz qqq xxx")["by"], "llm")

    def test_it_stops_answering_when_the_checks_disagree(self):
        teaching, rng = self.teaching(check_share=1), Random(5)
        teaching.create("topic", "What is it about?", ["food", "sport"])
        for _ in range(60):
            teaching.ask("topic", sentence(rng)[0])
        self.assertTrue(teaching.report("topic")["ready"])
        teaching.ask_llm = lambda instruction, labels, text: "sport" if self.llm(instruction, labels, text) == "food" else "food"
        for _ in range(12):
            teaching.ask("topic", sentence(rng)[0])
        self.assertFalse(teaching.report("topic")["ready"])

    def test_only_a_clear_label_is_an_answer(self):
        labels = ["order", "complaint"]
        self.assertEqual(read_label(" Order. ", labels), "order")
        self.assertEqual(read_label("<think>complaint?</think>It is an order", labels), "order")
        for said in ("order or complaint", "reorder", ""):
            with self.assertRaises(TeachingError):
                read_label(said, labels)

    def test_the_daily_limit_stops_before_the_call(self):
        teacher = Teacher(TeacherConfig(url="http://127.0.0.1:9", max_calls_per_day=2), self._tmp.name)
        for _ in range(2):
            with self.assertRaisesRegex(TeachingError, "did not answer"):
                teacher.answer("x", ["a", "b"], "y")
        with self.assertRaisesRegex(TeachingError, "limit"):
            teacher.answer("x", ["a", "b"], "y")

    def test_names_cannot_leave_the_folder(self):
        for name in ("../x", "a/b", "", "a" * 41):
            with self.assertRaises(TeachingError):
                self.teaching().create(name, "x", ["a", "b"])


# ── API endpoints ─────────────────────────────────────────────────────────────

class TestAPI(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        # Patch runtime to use temp storage
        import server
        config = create_default_config()
        config.storage_dir = self._tmp.name
        server.runtime = build_runtime(config)
        self.client = server.app.test_client()

    def tearDown(self):
        self._tmp.cleanup()

    def test_health(self):
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["app"], "AI2ML")

    def test_status(self):
        resp = self.client.get("/api/status")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.get_json()["success"])

    def test_list_agents(self):
        resp = self.client.get("/api/agents")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("agents", data)

    def test_monitor_endpoint(self):
        resp = self.client.post("/api/pipeline/monitor",
                                json={"event_count": 10, "seed": 42})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(len(data["monitor"]["events"]), 10)

    def test_monitor_auto_collects(self):
        resp = self.client.post("/api/pipeline/monitor",
                                json={"event_count": 10, "seed": 1, "auto_collect": True})
        data = resp.get_json()
        self.assertIn("collector", data)
        self.assertGreater(data["collector"]["accepted"], 0)

    def test_collect_endpoint(self):
        from datetime import UTC, datetime
        event = {
            "id": "test_evt_001",
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "source": "test",
            "type": "classification",
            "user_id": "u1",
            "payload": {"input_tokens": 10, "output_tokens": 5, "cache_hit": False,
                        "confidence": 0.9, "resolution": "accepted", "latency_ms": 80},
            "metadata": {"llm_used": True, "sampled": False, "duration_hours": 1, "observation_index": 1},
        }
        resp = self.client.post("/api/pipeline/collect", json={"events": [event]})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.get_json()["success"])

    def test_collect_rejects_missing_body(self):
        resp = self.client.post("/api/pipeline/collect", json={})
        self.assertEqual(resp.status_code, 400)

    def test_aggregate_endpoint(self):
        # First populate events
        self.client.post("/api/pipeline/monitor", json={"event_count": 30, "seed": 5})
        resp = self.client.post("/api/pipeline/aggregate", json={})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertIn("aggregator", data)

    def test_train_endpoint(self):
        self.client.post("/api/pipeline/monitor", json={"event_count": 60, "seed": 3})
        self.client.post("/api/pipeline/aggregate", json={})
        resp = self.client.post("/api/pipeline/train", json={})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertIsNotNone(data["trainer"]["model"])

    def test_full_pipeline_run_endpoint(self):
        resp = self.client.post("/api/pipeline/run",
                                json={"event_count": 60, "behavior_type": "user_engagement"})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertIn("pipeline", data)

    def test_data_events_endpoint(self):
        self.client.post("/api/pipeline/monitor", json={"event_count": 10, "seed": 9})
        resp = self.client.get("/api/data/events")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("events", data)

    def test_data_aggregates_endpoint(self):
        self.client.post("/api/pipeline/monitor", json={"event_count": 30, "seed": 2})
        self.client.post("/api/pipeline/aggregate", json={})
        resp = self.client.get("/api/data/aggregates")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("aggregates", resp.get_json())

    def test_models_endpoint(self):
        resp = self.client.get("/api/models")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("models", resp.get_json())

    def test_predict_endpoint_after_pipeline(self):
        self.client.post("/api/pipeline/run",
                         json={"event_count": 60, "behavior_type": "user_engagement"})
        resp = self.client.post("/api/models/predict",
                                json={"input_data": {"event_type": "classification"}})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertIn("decision", data["prediction"])

    def test_teaching_endpoints(self):
        import server
        server.runtime["teaching"].ask_llm = lambda instruction, labels, text: labels[0]
        body = {"name": "mail", "instruction": "Sort it.", "labels": ["order", "spam"]}
        self.assertEqual(self.client.post("/api/tasks", json=body).status_code, 201)
        self.assertEqual(self.client.post("/api/tasks", json=body).status_code, 400)
        answer = self.client.post("/api/tasks/mail/ask", json={"text": "Two pizzas"}).get_json()["answer"]
        self.assertEqual((answer["label"], answer["by"]), ("order", "llm"))
        self.assertEqual(self.client.get("/api/tasks").get_json()["tasks"][0]["examples"], 1)
        self.assertEqual(self.client.delete("/api/tasks/mail").status_code, 200)
        self.assertEqual(self.client.post("/api/tasks/mail/ask", json={"text": "x"}).status_code, 400)

    def test_another_website_cannot_call_it(self):
        headers = self.client.get("/api/tasks", headers={"Origin": "https://example.com"}).headers
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_404_returns_json(self):
        resp = self.client.get("/does/not/exist")
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(resp.get_json()["success"])

    def test_405_returns_json(self):
        resp = self.client.get("/api/pipeline/monitor")  # GET instead of POST
        self.assertEqual(resp.status_code, 405)


if __name__ == "__main__":
    unittest.main(verbosity=2)
