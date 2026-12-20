"""Tests for ClimaGuard authentication, Community Alerts API, shared visibility, and My Reports."""

from urllib.parse import urlsplit
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings

from apps.community_alerts.models import (
    HazardMedia,
    HazardReport,
    hazard_media_upload_path,
)

User = get_user_model()


class CommunityAlertsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.user_a = User.objects.create_user(username="alice", email="alice@example.com", password="StrongPassword123!")
        self.user_b = User.objects.create_user(username="bob", email="bob@example.com", password="StrongPassword123!")

    def _create_report(self, **overrides):
        payload = {
            "hazard_type": "flood",
            "severity": "high",
            "description": "Water covering Main St.",
            "latitude": 42.8864,
            "longitude": -78.8784,
            "city": "Buffalo",
            "state": "New York",
            "address": "100 Main St",
        }
        payload.update(overrides)
        return self.client.post("/api/community-reports/", data=payload, content_type="application/json")

    def test_register_and_login_by_email(self):
        reg = self.client.post("/register/", {
            "username": "charlie",
            "email": "charlie@example.com",
            "password1": "VeryStrongPass99!",
            "password2": "VeryStrongPass99!",
        })
        self.assertEqual(reg.status_code, 302)
        self.assertTrue(User.objects.filter(username="charlie").exists())

        self.client.post("/logout/")
        login_resp = self.client.post("/login/", {
            "identifier": "charlie@example.com",
            "password": "VeryStrongPass99!",
        })
        self.assertEqual(login_resp.status_code, 302)

    def test_register_and_login_validate_next_redirects(self):
        unsafe_next_values = (
            "https://evil.example",
            "//evil.example",
            r"/\evil.example",
            "javascript:alert(1)",
        )
        for index, next_url in enumerate(unsafe_next_values):
            with self.subTest(view="register", next=next_url):
                get_response = self.client.get("/register/", {"next": next_url})
                self.assertContains(get_response, 'name="next" value="/"')
                response = self.client.post("/register/", {
                    "username": f"unsafe{index}",
                    "email": f"unsafe{index}@example.com",
                    "password1": "VeryStrongPass99!",
                    "password2": "VeryStrongPass99!",
                    "next": next_url,
                })
                self.assertRedirects(response, "/", fetch_redirect_response=False)
                self.client.post("/logout/")

            with self.subTest(view="login", next=next_url):
                get_response = self.client.get("/login/", {"next": next_url})
                self.assertContains(get_response, 'name="next" value="/"')
                response = self.client.post("/login/", {
                    "identifier": "alice",
                    "password": "StrongPassword123!",
                    "next": next_url,
                })
                self.assertRedirects(response, "/", fetch_redirect_response=False)
                self.client.post("/logout/")

        for view in ("register", "login"):
            with self.subTest(view=view, next="/my-reports/"):
                get_response = self.client.get(f"/{view}/", {"next": "/my-reports/"})
                self.assertContains(get_response, 'name="next" value="/my-reports/"')
                if view == "register":
                    response = self.client.post("/register/", {
                        "username": "safe-next",
                        "email": "safe-next@example.com",
                        "password1": "VeryStrongPass99!",
                        "password2": "VeryStrongPass99!",
                        "next": "/my-reports/",
                    })
                else:
                    response = self.client.post("/login/", {
                        "identifier": "alice",
                        "password": "StrongPassword123!",
                        "next": "/my-reports/",
                    })
                self.assertRedirects(response, "/my-reports/", fetch_redirect_response=False)
                self.client.post("/logout/")

    def test_register_form_preserves_validated_next(self):
        response = self.client.get("/register/?next=%2Fmy-reports%2F")
        self.assertContains(response, 'name="next" value="/my-reports/"')
        self.assertContains(response, 'href="/login/?next=/my-reports/"')

    def test_unauthenticated_cannot_create_or_confirm_report(self):
        resp = self._create_report()
        self.assertEqual(resp.status_code, 401)

        r = HazardReport.objects.create(
            user=self.user_a, hazard_type="flood", severity="high",
            latitude=42.88, longitude=-78.87, city="Buffalo", state="New York",
        )
        self.assertEqual(self.client.post(f"/api/community-reports/{r.id}/confirm/").status_code, 401)
        self.assertEqual(self.client.post(f"/api/community-reports/{r.id}/resolve/").status_code, 401)
        self.assertEqual(self.client.post(f"/api/community-reports/{r.id}/flag/").status_code, 401)
        self.assertEqual(self.client.get("/api/community-reports/mine/").status_code, 401)

    def test_shared_visibility_across_users_and_visitors(self):
        self.client.force_login(self.user_a)
        resp = self._create_report()
        self.assertEqual(resp.status_code, 201)
        rid = resp.json()["id"]
        self.assertEqual(resp.json()["reporter_username"], "alice")

        # Anonymous visitor can read list, map, and detail
        anon = Client()
        self.assertEqual(anon.get("/api/community-reports/").json()["count"], 1)
        self.assertEqual(len(anon.get("/api/community-reports/map/").json()["reports"]), 1)
        det = anon.get(f"/api/community-reports/{rid}/").json()
        self.assertEqual(det["reporter_username"], "alice")
        self.assertNotIn("email", det)
        self.assertNotIn("password", det)

        # User B can see User A's report on the shared map
        bob_client = Client()
        bob_client.force_login(self.user_b)
        self.assertEqual(len(bob_client.get("/api/community-reports/map/").json()["reports"]), 1)

    def test_uploaded_media_is_saved_and_returns_media_url(self):
        public_domain = "project-ref.supabase.co/storage/v1/object/public/hazard-media"
        s3_options = {
            "bucket_name": "hazard-media",
            "access_key": "placeholder-access-key",
            "secret_key": "placeholder-secret-key",
            "endpoint_url": "https://project-ref.storage.supabase.co/storage/v1/s3",
            "region_name": "us-east-1",
            "addressing_style": "path",
            "signature_version": "s3v4",
            "querystring_auth": False,
            "file_overwrite": False,
            "default_acl": None,
            "custom_domain": public_domain,
        }
        def fake_save(storage, name, content):
            return name

        self.client.force_login(self.user_a)
        with override_settings(STORAGES={
            "default": {
                "BACKEND": "storages.backends.s3.S3Storage",
                "OPTIONS": s3_options,
            },
            "staticfiles": {
                "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
            },
        }), patch(
            "storages.backends.s3.S3Storage._save",
            autospec=True,
            side_effect=fake_save,
        ), patch(
            "storages.backends.s3.S3Storage.exists",
            autospec=True,
            side_effect=[False, True],
        ):
            response = self.client.post("/api/community-reports/", data={
                "hazard_type": "flood",
                "severity": "high",
                "description": "Water covering Main St.",
                "latitude": 42.8864,
                "longitude": -78.8784,
                "city": "Buffalo",
                "state": "New York",
                "media": SimpleUploadedFile(
                    "flood.jpg",
                    b"\xff\xd8\xff\xe0\x00\x10JFIF\x00",
                    content_type="image/jpeg",
                ),
            })
            media = HazardMedia.objects.get(report_id=response.json()["id"])
            self.assertTrue(media.file.storage.exists(media.file.name))

        self.assertEqual(response.status_code, 201)
        media_url = response.json()["media"][0]["url"]
        self.assertEqual(
            urlsplit(media_url).netloc,
            "project-ref.supabase.co",
        )
        self.assertTrue(
            urlsplit(media_url).path.startswith(
                "/storage/v1/object/public/hazard-media/hazard_media/"
            )
        )
        path_parts = media.file.name.split("/")
        self.assertEqual(path_parts[0], "hazard_media")
        self.assertEqual(path_parts[2], "flood.jpg")

    def test_hazard_media_upload_paths_are_unique(self):
        first = hazard_media_upload_path(None, "flood.jpg")
        second = hazard_media_upload_path(None, "flood.jpg")

        self.assertNotEqual(first, second)
        self.assertEqual(first.split("/")[0], "hazard_media")
        self.assertEqual(first.split("/")[2], "flood.jpg")

    def test_oversized_and_invalid_uploads_return_clear_errors(self):
        self.client.force_login(self.user_a)
        with override_settings(MAX_IMAGE_MB=1):
            response = self.client.post("/api/community-reports/", data={
                "hazard_type": "flood",
                "severity": "high",
                "latitude": 42.8864,
                "longitude": -78.8784,
                "media": SimpleUploadedFile(
                    "large.jpg",
                    b"\xff\xd8\xff" + b"x" * (1024 * 1024),
                    content_type="image/jpeg",
                ),
            })
        self.assertEqual(response.status_code, 400)
        self.assertIn("exceeds 1 MB limit", response.json()["error"])

        invalid_response = self.client.post("/api/community-reports/", data={
            "hazard_type": "flood",
            "severity": "high",
            "latitude": 42.8864,
            "longitude": -78.8784,
            "media": SimpleUploadedFile("fake.png", b"not an image", content_type="image/png"),
        })
        self.assertEqual(invalid_response.status_code, 400)
        self.assertIn("does not contain valid image data", invalid_response.json()["error"])

    @override_settings(VERCEL=True, VIDEO_UPLOADS_ENABLED=False)
    def test_video_upload_is_rejected_with_vercel_message(self):
        self.client.force_login(self.user_a)
        response = self.client.post("/api/community-reports/", data={
            "hazard_type": "flood",
            "severity": "high",
            "latitude": 42.8864,
            "longitude": -78.8784,
            "media": SimpleUploadedFile(
                "clip.mp4",
                b"\x00\x00\x00\x18ftypisom",
                content_type="video/mp4",
            ),
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn("Video uploads are disabled on Vercel", response.json()["error"])

    def test_my_reports_owner_isolation(self):
        self.client.force_login(self.user_a)
        rid = self._create_report().json()["id"]
        self.assertEqual(self.client.get("/api/community-reports/mine/").json()["count"], 1)

        bob_client = Client()
        bob_client.force_login(self.user_b)
        self.assertEqual(bob_client.get("/api/community-reports/mine/").json()["count"], 0)
        # User B cannot delete User A's report
        self.assertEqual(bob_client.delete(f"/api/community-reports/{rid}/").status_code, 403)
        self.assertEqual(bob_client.get("/my-reports/").status_code, 200)
        self.assertNotContains(bob_client.get("/my-reports/"), "Water covering Main St.")

    def test_duplicate_confirmation_blocked_and_status_updates(self):
        r = HazardReport.objects.create(
            user=self.user_a, hazard_type="heavy_snowfall", severity="moderate",
            latitude=43.0, longitude=-76.0, city="Syracuse", state="New York",
        )
        self.client.force_login(self.user_a)
        self.assertEqual(self.client.post(f"/api/community-reports/{r.id}/confirm/").status_code, 200)
        self.assertEqual(self.client.post(f"/api/community-reports/{r.id}/confirm/").status_code, 409)

        self.client.force_login(self.user_b)
        body = self.client.post(f"/api/community-reports/{r.id}/confirm/").json()
        self.assertEqual(body["verification_status"], "community_confirmed")
        self.assertEqual(body["source_label"], "Community Confirmed")

    def test_conflicting_flags_mark_under_review(self):
        r = HazardReport.objects.create(
            user=self.user_a, hazard_type="storm", severity="moderate",
            latitude=40.71, longitude=-74.00, city="New York", state="New York",
        )
        for u in (self.user_a, self.user_b):
            self.client.force_login(u)
            self.assertEqual(self.client.post(f"/api/community-reports/{r.id}/flag/").status_code, 200)
        r.refresh_from_db()
        self.assertEqual(r.status, "under_review")

    def test_resolution_keeps_report_in_history(self):
        r = HazardReport.objects.create(
            user=self.user_a, hazard_type="earthquake", severity="low",
            latitude=34.05, longitude=-118.24, city="Los Angeles", state="California",
        )
        for i in range(3):
            u = User.objects.create_user(username=f"res{i}", password="pw")
            self.client.force_login(u)
            self.client.post(f"/api/community-reports/{r.id}/resolve/")
        r.refresh_from_db()
        self.assertEqual(r.status, "resolved")
        self.assertEqual(len(self.client.get("/api/community-reports/map/").json()["reports"]), 0)
        self.assertEqual(self.client.get("/api/community-reports/?status=resolved").json()["count"], 1)
