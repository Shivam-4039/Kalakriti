import asyncio
import io
import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr

from app.config import settings
from app.main import app
import app.services.market_pricing_service as market_pricing_service
from app.services.stt_service import stt_service
from app.services.market_pricing_service import (
    _extract_inr_price,
    _reference,
    _safe_https_url,
)
from app.services.stt_service import STTService
from app.services.tts_service import tts_service


def png_image() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), color="red").save(buffer, format="PNG")
    return buffer.getvalue()


class MarketPricingTests(unittest.TestCase):
    def test_missing_provider_keys_returns_cost_floor_fallback(self) -> None:
        with (
            patch.object(settings, "gemini_api_key", None),
            patch.object(settings, "serper_api_key", None),
            patch.object(settings, "tavily_api_key", None),
            TestClient(app) as client,
        ):
            response = client.post(
                "/api/v1/analyze-and-price",
                files={"image": ("craft.png", png_image(), "image/png")},
                data={"labour_hours": "2", "material_cost": "500"},
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "fallback")
        self.assertIn("GEMINI_API_KEY", payload["missing_env"])
        self.assertIn("SERPER_API_KEY or TAVILY_API_KEY", payload["missing_env"])
        self.assertEqual(payload["labour_floor_inr"], 600)
        self.assertEqual(payload["minimum_cost_floor_inr"], 1100)
        self.assertGreaterEqual(payload["recommended_fair_price_inr"], 1100)

    def test_rejects_non_image_upload(self) -> None:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/analyze-and-price",
                files={"image": ("craft.txt", b"not an image", "text/plain")},
            )
        self.assertEqual(response.status_code, 415)

    def test_rejects_image_over_configured_size_limit(self) -> None:
        with (
            patch.object(settings, "max_image_upload_bytes", 10),
            TestClient(app) as client,
        ):
            response = client.post(
                "/api/v1/analyze-and-price",
                files={"image": ("craft.png", png_image(), "image/png")},
            )
        self.assertEqual(response.status_code, 413)

    def test_comparison_links_require_safe_https_and_b2b_host(self) -> None:
        self.assertIsNone(_safe_https_url("javascript:alert(1)"))
        self.assertIsNone(_safe_https_url("https://user:pass@example.com/item"))
        self.assertEqual(_safe_https_url("https://indiamart.com/item"), "https://indiamart.com/item")
        self.assertEqual(_extract_inr_price("Price ₹1,299"), 1299)

        reference = _reference(
            [
                {
                    "title": "Wholesale craft",
                    "url": "https://www.indiamart.com/item",
                    "source": "IndiaMART",
                    "price_inr": 500,
                },
                {
                    "title": "Unverified seller",
                    "url": "https://example.com/item",
                    "source": "example.com",
                    "price_inr": 10_000,
                },
            ],
            [0, 1],
            wholesale=True,
        )
        self.assertEqual(reference.median_price_inr, 500)
        self.assertEqual(len(reference.comparable_links), 1)


class SpeechProviderTests(unittest.TestCase):
    def test_stt_does_not_return_fabricated_transcript_without_keys(self) -> None:
        service = STTService()
        service.sarvam_key = ""
        service.groq_keys = ()
        result = asyncio.run(service.transcribe(b"a" * 256))
        self.assertEqual(result["transcript"], "")
        self.assertEqual(result["provider"], "unavailable")

    def test_transcribe_route_returns_error_without_configured_provider(self) -> None:
        with (
            patch.object(stt_service, "sarvam_key", ""),
            patch.object(stt_service, "groq_keys", ()),
            TestClient(app) as client,
        ):
            response = client.post(
                "/api/v1/voice/transcribe",
                files={"audio_file": ("recording.wav", b"x" * 256, "audio/wav")},
                data={"language_code": "en"},
            )
        self.assertEqual(response.status_code, 503)
        self.assertIn("SARVAM_API_KEY or GROQ_API_KEYS", response.json()["detail"])

    def test_transcribe_route_rejects_empty_audio(self) -> None:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/voice/transcribe",
                files={"audio_file": ("recording.wav", b"", "audio/wav")},
            )
        self.assertEqual(response.status_code, 400)

    def test_groq_key_is_selected_only_once_for_a_request(self) -> None:
        service = STTService()
        service.sarvam_key = ""
        service.groq_keys = ("key-one", "key-two")
        service._transcribe_groq = AsyncMock(
            return_value={"transcript": "handmade bowl", "language": "en", "provider": "groq"}
        )
        result = asyncio.run(
            service.transcribe(
                b"a" * 256,
                "en",
                "voice.m4a",
                "audio/mp4",
            )
        )
        self.assertEqual(result["transcript"], "handmade bowl")
        service._transcribe_groq.assert_awaited_once_with(
            b"a" * 256, "en", "key-one", "voice.m4a", "audio/mp4"
        )

    def test_groq_whisper_preserves_supported_indic_language_codes(self) -> None:
        captured: list[str] = []

        class Response:
            def raise_for_status(self) -> None:
                return None

            @staticmethod
            def json() -> dict:
                return {"text": "test"}

        class Client:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return None

            async def post(self, *_args, **kwargs):
                captured.append(kwargs["data"]["language"])
                return Response()

        service = STTService()
        with patch("app.services.stt_service.httpx.AsyncClient", return_value=Client()):
            for code in ("gu", "kn", "od"):
                asyncio.run(
                    service._transcribe_groq(
                        b"a" * 256, code, "key-one", "voice.m4a", "audio/mp4"
                    )
                )
        self.assertEqual(captured, ["gu", "kn", "or"])

    def test_tts_failure_is_reported_not_replaced_with_silence(self) -> None:
        with (
            patch.object(tts_service, "sarvam_key", ""),
            patch.object(
                tts_service,
                "_synthesize_edge_tts",
                new=AsyncMock(side_effect=RuntimeError("offline")),
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "providers are unavailable"):
                asyncio.run(tts_service.synthesize("test"))


class SearchCacheTests(unittest.TestCase):
    def test_repeat_normalized_query_uses_24_hour_cache(self) -> None:
        class Response:
            def raise_for_status(self) -> None:
                return None

            @staticmethod
            def json() -> dict:
                return {
                    "shopping": [
                        {
                            "title": "Handmade craft",
                            "link": "https://shop.example/product",
                            "price": "₹500",
                        }
                    ]
                }

        class Client:
            calls = 0

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return None

            async def post(self, *_args, **_kwargs):
                self.calls += 1
                return Response()

        cache_key = "retail:handmade craft"
        market_pricing_service._search_cache.pop(cache_key, None)
        fake_client = Client()
        with (
            patch.object(settings, "serper_api_key", SecretStr("serper-test")),
            patch.object(settings, "tavily_api_key", None),
            patch.object(
                market_pricing_service.httpx,
                "AsyncClient",
                return_value=fake_client,
            ),
        ):
            first = asyncio.run(market_pricing_service._market_search("Handmade craft", "retail"))
            second = asyncio.run(market_pricing_service._market_search(" handmade   craft ", "retail"))

        self.assertEqual(first, second)
        self.assertEqual(fake_client.calls, 1)
        expiry, fetched_at, _ = market_pricing_service._search_cache[cache_key]
        self.assertGreaterEqual(expiry - fetched_at, market_pricing_service.CACHE_TTL)
        self.assertLessEqual(expiry - fetched_at, market_pricing_service.CACHE_TTL)
        market_pricing_service._search_cache.pop(cache_key, None)


class SecurityAndStorageTests(unittest.TestCase):
    def test_dev_bypass_token_requires_debug_and_allowlisted_phone(self) -> None:
        from app.services import supabase_service

        bypass_phone = next(iter(supabase_service.DEV_BYPASS_PHONES))
        with patch.object(settings, "debug", False):
            self.assertIsNone(
                asyncio.run(supabase_service.verify_jwt_token(f"dev_bypass_token_{bypass_phone}"))
            )
        with patch.object(settings, "debug", True):
            self.assertIsNone(
                asyncio.run(supabase_service.verify_jwt_token("dev_bypass_token_+919111111111"))
            )
            result = asyncio.run(
                supabase_service.verify_jwt_token(f"dev_bypass_token_{bypass_phone}")
            )
            self.assertEqual(result, {"phone": bypass_phone, "dev": True})

    def test_upload_file_returns_none_instead_of_placeholder_url(self) -> None:
        from app.services import supabase_service

        with patch.object(supabase_service, "_get_client", side_effect=RuntimeError("offline")):
            result = asyncio.run(
                supabase_service.upload_file("kalakriti-media", "a/b.jpg", b"123", "image/jpeg")
            )
        self.assertIsNone(result)

    def test_image_endpoints_enforce_size_limit(self) -> None:
        from types import SimpleNamespace
        from app.routers.auth import get_current_artisan

        fake_artisan = SimpleNamespace(id="00000000-0000-0000-0000-000000000001")
        app.dependency_overrides[get_current_artisan] = lambda: fake_artisan
        try:
            with (
                patch.object(settings, "max_image_upload_bytes", 10),
                TestClient(app) as client,
            ):
                enhance_res = client.post(
                    "/api/v1/image/enhance",
                    files={"image": ("craft.png", png_image(), "image/png")},
                )
                thumb_res = client.post(
                    "/api/v1/image/thumbnail",
                    files={"image": ("craft.png", png_image(), "image/png")},
                )
        finally:
            app.dependency_overrides.pop(get_current_artisan, None)

        self.assertEqual(enhance_res.status_code, 413)
        self.assertEqual(thumb_res.status_code, 413)

    def test_b2b_inquiry_rejects_unknown_artisan_id(self) -> None:
        from app.database import get_db

        class EmptyResult:
            @staticmethod
            def scalar_one_or_none():
                return None

        class FakeDB:
            async def execute(self, *_args, **_kwargs):
                return EmptyResult()

        async def override_db():
            yield FakeDB()

        app.dependency_overrides[get_db] = override_db
        try:
            with TestClient(app) as client:
                response = client.post(
                    "/api/v1/b2b/inquiries",
                    json={
                        "artisan_id": "00000000-0000-0000-0000-000000000099",
                        "buyer_name": "Priya Sharma",
                        "buyer_organization": "Test Procurement",
                        "buyer_email": "buyer@example.com",
                        "buyer_phone": "+919876543210",
                        "craft_type": "Blue Pottery",
                        "quantity": 100,
                        "requirements_description": "Need 100 ceramic plates for event.",
                    },
                )
        finally:
            app.dependency_overrides.pop(get_db, None)

        self.assertEqual(response.status_code, 404)

    def test_voice_process_rejects_foreign_or_missing_conversation_id(self) -> None:
        from types import SimpleNamespace
        from app.database import get_db
        from app.routers.auth import get_current_artisan

        class EmptyResult:
            @staticmethod
            def scalar_one_or_none():
                return None

        class FakeDB:
            async def execute(self, *_args, **_kwargs):
                return EmptyResult()

        async def override_db():
            yield FakeDB()

        fake_artisan = SimpleNamespace(
            id="00000000-0000-0000-0000-000000000001",
            name="Test Artisan",
            state="Rajasthan",
            craft_lineage="Pottery",
        )
        fake_llm_result = SimpleNamespace(
            extracted_fields=SimpleNamespace(
                title_en="Clay Pot",
                title_native="Mitti Matka",
                craft_type="pottery",
                material="clay",
                description_en="Handmade clay pot",
                description_native="Haath se bana matka",
                length_cm=15.0,
                width_cm=15.0,
                height_cm=15.0,
                weight_g=500.0,
            ),
            readback_text="Confirm listing",
            confidence_score=0.9,
        )

        app.dependency_overrides[get_current_artisan] = lambda: fake_artisan
        app.dependency_overrides[get_db] = override_db
        try:
            with (
                patch("app.routers.voice.normalize_audio_to_wav", side_effect=lambda b: b),
                patch("app.routers.voice.transcribe_audio", new=AsyncMock(return_value="clay pot")),
                patch(
                    "app.routers.voice.process_voice_transcription",
                    new=AsyncMock(return_value=fake_llm_result),
                ),
                patch("app.routers.voice.synthesize_speech", new=AsyncMock(return_value=b"")),
                TestClient(app) as client,
            ):
                response = client.post(
                    "/api/v1/voice/process",
                    files={"audio_file": ("voice.wav", b"x" * 256, "audio/wav")},
                    data={
                        "language_code": "en",
                        "conversation_id": "00000000-0000-0000-0000-000000000099",
                    },
                )
        finally:
            app.dependency_overrides.pop(get_current_artisan, None)
            app.dependency_overrides.pop(get_db, None)

        self.assertEqual(response.status_code, 404)

    def test_cors_middleware_uses_configured_origins(self) -> None:
        from starlette.middleware.cors import CORSMiddleware

        cors_middlewares = [m for m in app.user_middleware if m.cls is CORSMiddleware]
        self.assertEqual(len(cors_middlewares), 1)
        kwargs = cors_middlewares[0].kwargs
        self.assertEqual(kwargs["allow_origins"], settings.cors_origin_list)
        self.assertEqual(kwargs["allow_credentials"], "*" not in settings.cors_origin_list)


if __name__ == "__main__":
    unittest.main()
