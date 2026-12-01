import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from kubernetes import config
import pymongo

config.load_incluster_config = lambda: None

with patch.object(pymongo, "MongoClient"):
    import model_deployment.deploy as deploy


class TestPredictiveFallback(unittest.TestCase):

    def setUp(self):
        self.current_record = {
            "timestamp": datetime.utcnow(),
            "qps_success": 2.0,
        }

        container = SimpleNamespace(
            resources=SimpleNamespace(requests={}, limits={})
        )

        self.deployment = SimpleNamespace(
            status=SimpleNamespace(available_replicas=3),
            spec=SimpleNamespace(
                replicas=3,
                template=SimpleNamespace(
                    spec=SimpleNamespace(containers=[container])
                ),
            ),
        )

    def test_missing_forecast_returns_none(self):
        with patch.object(
            deploy.mongodb.microservices, "find_one",
            return_value=self.current_record
        ), patch.object(
            deploy.mongodb.forecasts, "find_one",
            return_value=None
        ):
            self.assertIsNone(deploy.get_predictive_scale_up())

    def test_stale_forecast_is_excluded(self):
        captured = {}

        def find_forecast(query, sort=None):
            captured.update(query)
            return None

        with patch.object(
            deploy.mongodb.microservices, "find_one",
            return_value=self.current_record
        ), patch.object(
            deploy.mongodb.forecasts, "find_one",
            side_effect=find_forecast
        ):
            result = deploy.get_predictive_scale_up()

        self.assertIsNone(result)
        cutoff = captured["generated_at"]["$gte"]
        self.assertAlmostEqual(
            (datetime.utcnow() - cutoff).total_seconds(),
            180,
            delta=5
        )
        self.assertIn("$gt", captured["forecast_for"])

    def test_missing_forecast_preserves_reactive_scale_down(self):
        with patch.object(
            deploy, "get_current_status", return_value=3
        ), patch.object(
            deploy.mongodb.microservices, "find_one",
            return_value=self.current_record
        ), patch.object(
            deploy.mongodb.forecasts, "find_one",
            return_value=None
        ), patch.object(
            deploy.agent, "get_deployment",
            return_value=self.deployment
        ), patch.object(
            deploy.agent, "scale_down"
        ) as scale_down, patch.object(
            deploy.mongodb.scaling_events, "find_one",
            return_value=None
        ):
            result = deploy.deploy_model()

        self.assertTrue(result)
        scale_down.assert_called_once()

    def test_missing_forecast_preserves_target_achieved_no_action(self):
        with patch.object(
            deploy, "get_current_status", return_value=2
        ), patch.object(
            deploy.mongodb.microservices, "find_one",
            return_value=self.current_record
        ), patch.object(
            deploy.mongodb.forecasts, "find_one",
            return_value=None
        ), patch.object(
            deploy.agent, "get_deployment",
            return_value=self.deployment
        ), patch.object(
            deploy.agent, "scale_up"
        ) as scale_up, patch.object(
            deploy.agent, "scale_down"
        ) as scale_down:
            result = deploy.deploy_model()

        self.assertTrue(result)
        scale_up.assert_not_called()
        scale_down.assert_not_called()


if __name__ == "__main__":
    unittest.main()
