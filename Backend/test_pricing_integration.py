import unittest

from fastapi.testclient import TestClient

from app.main import app


class SareePricingIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client_context = TestClient(app)
        cls.client = cls.client_context.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client_context.__exit__(None, None, None)

    def test_options_load_from_ai_model_dataset(self) -> None:
        response = self.client.get("/api/v1/pricing/saree/options")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("Banarasi", payload["craft_styles"])
        self.assertIn("silk", payload["materials"])
        self.assertEqual(payload["dataset_rows"], 26)

    def test_estimate_uses_ai_model_median_and_labour_rate(self) -> None:
        response = self.client.post(
            "/api/v1/pricing/saree/estimate",
            json={
                "craft_style": "Banarasi",
                "material": "silk",
                "labour_hours": 2,
            },
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["estimated_price_inr"], 760)
        self.assertEqual(payload["price_min_inr"], 700)
        self.assertEqual(payload["price_max_inr"], 802)
        self.assertEqual(payload["similar_listings"], 4)
        self.assertEqual(payload["labour_floor_inr"], 600)
        self.assertFalse(payload["below_labour_floor"])
        self.assertEqual(payload["latest_observation_at"], "2026-12-16 00:29:30")
        self.assertFalse(payload["live_data"])

    def test_estimate_rejects_empty_style(self) -> None:
        response = self.client.post(
            "/api/v1/pricing/saree/estimate",
            json={"craft_style": "", "material": "silk"},
        )

        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
