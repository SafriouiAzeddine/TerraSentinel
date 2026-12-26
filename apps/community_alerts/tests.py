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
        user_c = User.objects.create_user(username="carol", email="carol@example.com", password="StrongPassword123!")
        r = HazardReport.objects.create(
            user=self.user_a, hazard_type="heavy_snowfall", severity="moderate",
            latitude=43.0, longitude=-76.0, city="Syracuse", state="New York",
        )
        # Author cannot confirm their own report
        self.client.force_login(self.user_a)
        self.assertEqual(self.client.post(f"/api/community-reports/{r.id}/confirm/").status_code, 403)

        # Bob confirms once; duplicate is blocked (409)
        self.client.force_login(self.user_b)
        self.assertEqual(self.client.post(f"/api/community-reports/{r.id}/confirm/").status_code, 200)
        self.assertEqual(self.client.post(f"/api/community-reports/{r.id}/confirm/").status_code, 409)

        # Carol provides second independent confirmation -> community_confirmed
        self.client.force_login(user_c)
        body = self.client.post(f"/api/community-reports/{r.id}/confirm/").json()
        self.assertEqual(body["verification_status"], "community_confirmed")
        self.assertEqual(body["source_label"], "Community Confirmed")

    def test_conflicting_flags_mark_under_review(self):
        user_c = User.objects.create_user(username="carol_flag", email="carolf@example.com", password="StrongPassword123!")
        r = HazardReport.objects.create(
            user=self.user_a, hazard_type="storm", severity="moderate",
            latitude=40.71, longitude=-74.00, city="New York", state="New York",
        )
        for u in (self.user_b, user_c):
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


class ReputationSystemTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.alice = User.objects.create_user(
            username="rep_alice", email="alice-private@example.com", password="StrongPassword123!"
        )
        self.bob = User.objects.create_user(
            username="rep_bob", email="bob-private@example.com", password="StrongPassword123!"
        )
        self.carol = User.objects.create_user(
            username="rep_carol", email="carol-private@example.com", password="StrongPassword123!"
        )

    def _post_report(self, client, **overrides):
        payload = {
            "hazard_type": "flood",
            "severity": "moderate",
            "description": "Standing water on Elm St.",
            "latitude": 42.8864,
            "longitude": -78.8784,
            "city": "Buffalo",
            "state": "New York",
        }
        payload.update(overrides)
        return client.post("/api/community-reports/", data=payload, content_type="application/json")

    def test_new_user_starts_with_zero_xp_and_newcomer(self):
        self.client.force_login(self.alice)
        resp = self.client.get("/api/community-reports/reputation/me/")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["confirmed_xp"], 0)
        self.assertEqual(data["pending_xp"], 0)
        self.assertEqual(data["level"]["name"], "Newcomer")
        self.assertEqual(data["level"]["stars"], 0)

    def test_submit_awards_pending_xp_without_upgrading_badge(self):
        from apps.community_alerts.reputation import apply_admin_adjustment

        apply_admin_adjustment(self.alice, 48, "seed", actor=self.bob)
        self.client.force_login(self.alice)
        resp = self._post_report(self.client)
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertEqual(body["reward"]["pending_xp"], 5)
        self.assertEqual(body["reputation"]["confirmed_xp"], 48)
        self.assertEqual(body["reputation"]["pending_xp"], 5)
        # Pending XP must NOT push user from 48 -> 53 Explorer
        self.assertEqual(body["reputation"]["level"]["name"], "Newcomer")
        self.assertEqual(body["reputation"]["level"]["stars"], 0)

    def test_failed_submission_awards_no_xp(self):
        from apps.community_alerts.models import ReputationTransaction

        self.client.force_login(self.alice)
        resp = self.client.post(
            "/api/community-reports/",
            data={"hazard_type": "flood", "severity": "moderate", "latitude": 999, "longitude": 0},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(ReputationTransaction.objects.filter(user=self.alice).count(), 0)

    def test_end_to_end_validation_awards_20_confirmed_xp_idempotently(self):
        from apps.community_alerts.models import HazardReport, ReputationProfile
        from apps.community_alerts.reputation import record_report_submission, validate_report_reward

        self.client.force_login(self.alice)
        sub_resp = self._post_report(self.client)
        self.assertEqual(sub_resp.status_code, 201)
        rid = sub_resp.json()["id"]

        # Self-confirmation forbidden
        self.assertEqual(self.client.post(f"/api/community-reports/{rid}/confirm/").status_code, 403)

        # Two distinct users confirm
        bob_c = Client()
        bob_c.force_login(self.bob)
        self.assertEqual(bob_c.post(f"/api/community-reports/{rid}/confirm/").status_code, 200)

        carol_c = Client()
        carol_c.force_login(self.carol)
        self.assertEqual(carol_c.post(f"/api/community-reports/{rid}/confirm/").status_code, 200)

        profile = ReputationProfile.objects.get(user=self.alice)
        self.assertEqual(profile.confirmed_xp, 20)
        self.assertEqual(profile.pending_xp, 0)

        # Re-running submission & validation rewards must NOT double-award
        report = HazardReport.objects.get(pk=rid)
        record_report_submission(report)
        validate_report_reward(report)
        profile.refresh_from_db()
        self.assertEqual(profile.confirmed_xp, 20)

    def test_evidence_bonus_awarded_once_with_media(self):
        from apps.community_alerts.models import HazardMedia, HazardReport, ReputationProfile
        from apps.community_alerts.reputation import validate_report_reward

        report = HazardReport.objects.create(
            user=self.alice, hazard_type="storm", severity="high",
            latitude=41.0, longitude=-75.0, city="Scranton", state="Pennsylvania",
        )
        HazardMedia.objects.create(
            report=report,
            file=SimpleUploadedFile("storm.jpg", b"\xff\xd8\xff\xe0\x00\x10JFIF\x00", content_type="image/jpeg"),
            media_type="image",
        )
        validate_report_reward(report, award_evidence_bonus=True)
        validate_report_reward(report, award_evidence_bonus=True)
        profile = ReputationProfile.objects.get(user=self.alice)
        self.assertEqual(profile.confirmed_xp, 25)

    def test_rejected_report_cancels_pending_xp_without_confirmed(self):
        from apps.community_alerts.models import HazardReport, ReputationProfile
        from apps.community_alerts.reputation import record_report_submission, reject_report_reward

        report = HazardReport.objects.create(
            user=self.alice, hazard_type="flood", severity="low",
            latitude=40.0, longitude=-74.0, city="Trenton", state="New Jersey",
        )
        record_report_submission(report)
        reject_report_reward(report, reason="Spam report")
        profile = ReputationProfile.objects.get(user=self.alice)
        self.assertEqual(profile.pending_xp, 0)
        self.assertEqual(profile.confirmed_xp, 0)

    def test_expired_and_resolved_reports_do_not_penalize(self):
        from datetime import timedelta
        from django.utils import timezone
        from apps.community_alerts.models import HazardReport, ReputationProfile
        from apps.community_alerts.reputation import record_report_submission

        report = HazardReport.objects.create(
            user=self.alice, hazard_type="heavy_rainfall", severity="moderate",
            latitude=39.0, longitude=-77.0, city="Bethesda", state="Maryland",
            expires_at=timezone.now() - timedelta(hours=1),
        )
        record_report_submission(report)
        report.refresh_status()
        report.refresh_from_db()
        self.assertEqual(report.status, "expired")
        profile = ReputationProfile.objects.get(user=self.alice)
        self.assertEqual(profile.pending_xp, 5)
        self.assertEqual(profile.confirmed_xp, 0)

    def test_level_thresholds_and_progress_calculation(self):
        from apps.community_alerts.reputation_config import get_progression

        cases = [
            (0, "Newcomer", 0, "Explorer", 0.0, 50),
            (49, "Newcomer", 0, "Explorer", 98.0, 1),
            (50, "Explorer", 1, "Bronze", 0.0, 100),
            (150, "Bronze", 2, "Silver", 0.0, 150),
            (175, "Bronze", 2, "Silver", 16.67, 125),
            (300, "Silver", 3, "Gold", 0.0, 300),
            (600, "Gold", 4, "Diamond", 0.0, 400),
            (1000, "Diamond", 5, None, 100.0, 0),
        ]
        for xp, lvl_name, stars, next_name, pct, remaining in cases:
            with self.subTest(xp=xp):
                p = get_progression(xp)
                self.assertEqual(p["level"]["name"], lvl_name)
                self.assertEqual(p["level"]["stars"], stars)
                self.assertEqual(p["next_level"]["name"] if p["next_level"] else None, next_name)
                self.assertEqual(p["progress"]["percentage"], pct)
                self.assertEqual(p["progress"]["remaining_xp"], remaining)

    def test_specialized_badge_unlocks_at_threshold_without_duplicates(self):
        from apps.community_alerts.models import HazardReport, UserBadge
        from apps.community_alerts.reputation import validate_report_reward

        for i in range(3):
            r = HazardReport.objects.create(
                user=self.alice, hazard_type="flood", severity="moderate",
                latitude=42.8 + i * 0.01, longitude=-78.8, city="Buffalo", state="New York",
            )
            validate_report_reward(r)

        self.assertTrue(
            UserBadge.objects.filter(user=self.alice, badge__code="flood_guardian").exists()
        )
        # Re-validating does not duplicate badge record
        validate_report_reward(r)
        self.assertEqual(
            UserBadge.objects.filter(user=self.alice, badge__code="flood_guardian").count(), 1
        )

    def test_monthly_leaderboard_and_visibility_opt_out(self):
        from datetime import timedelta
        from django.utils import timezone
        from apps.community_alerts.models import ReputationTransaction
        from apps.community_alerts.reputation import apply_admin_adjustment, get_or_create_profile

        # Alice: 100 XP this month + 200 XP 2 months ago
        apply_admin_adjustment(self.alice, 100, "this month")
        old_tx = apply_admin_adjustment(self.alice, 200, "two months ago")
        ReputationTransaction.objects.filter(pk=old_tx.pk).update(
            created_at=timezone.now() - timedelta(days=65)
        )
        # Bob: 150 XP this month
        apply_admin_adjustment(self.bob, 150, "this month")
        # Carol: 500 XP this month but opts out of leaderboard
        apply_admin_adjustment(self.carol, 500, "this month")
        cp = get_or_create_profile(self.carol)
        cp.show_on_leaderboard = False
        cp.save(update_fields=["show_on_leaderboard"])

        monthly = self.client.get("/api/community-reports/leaderboard/?period=monthly").json()
        usernames_m = [e["username"] for e in monthly["results"]]
        self.assertEqual(usernames_m, ["rep_bob", "rep_alice"])
        self.assertEqual(monthly["results"][0]["confirmed_xp"], 150)
        self.assertEqual(monthly["results"][1]["confirmed_xp"], 100)

        all_time = self.client.get("/api/community-reports/leaderboard/?period=all_time").json()
        usernames_a = [e["username"] for e in all_time["results"]]
        self.assertEqual(usernames_a, ["rep_alice", "rep_bob"])

    def test_public_profile_does_not_expose_email_or_private_ledger(self):
        from apps.community_alerts.reputation import apply_admin_adjustment

        apply_admin_adjustment(self.alice, 60, "validated work")
        resp = self.client.get(f"/api/community-reports/users/{self.alice.username}/reputation/")
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("alice-private@example.com", resp.content.decode("utf-8"))
        self.assertNotIn("email", resp.json())

        # HTML public profile also hides email and private ledger
        html_resp = self.client.get(f"/users/{self.alice.username}/")
        self.assertEqual(html_resp.status_code, 200)
        self.assertNotContains(html_resp, "alice-private@example.com")
        self.assertNotContains(html_resp, "Reputation XP Ledger (Private)")

        # Private history endpoint requires auth
        self.assertEqual(self.client.get("/api/community-reports/reputation/history/").status_code, 401)
        self.assertEqual(self.client.get("/api/community-reports/reputation/me/").status_code, 401)

    def test_level_up_notification_shown_once(self):
        from apps.community_alerts.reputation import apply_admin_adjustment

        apply_admin_adjustment(self.alice, 320, "jump to silver")
        self.client.force_login(self.alice)
        first = self.client.get("/api/community-reports/reputation/me/").json()
        self.assertIsNotNone(first["level_up"])
        self.assertEqual(first["level_up"]["new_level"], "Silver")
        self.assertEqual(first["level"]["stars"], 3)

        second = self.client.get("/api/community-reports/reputation/me/").json()
        self.assertIsNone(second["level_up"])

    def test_pages_render_and_preferences_reject_xp_tampering(self):
        from apps.community_alerts.reputation import apply_admin_adjustment

        apply_admin_adjustment(self.bob, 200, "bronze")
        apply_admin_adjustment(self.carol, 50, "explorer")
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get("/profile/").status_code, 200)
        self.assertContains(self.client.get("/levels/"), "Community Reputation Levels")
        lb_resp = self.client.get("/leaderboard/")
        self.assertEqual(lb_resp.status_code, 200)
        self.assertContains(lb_resp, "Your Position")
        self.assertEqual(self.client.get("/leaderboard/?period=monthly").status_code, 200)

        # Preferences endpoint only accepts show_on_leaderboard, never XP/level
        pref = self.client.post(
            "/api/community-reports/reputation/me/preferences/",
            data={"show_on_leaderboard": False, "confirmed_xp": 9999, "current_level": "diamond"},
            content_type="application/json",
        )
        self.assertEqual(pref.status_code, 200)
        self.assertFalse(pref.json()["show_on_leaderboard"])
        me = self.client.get("/api/community-reports/reputation/me/").json()
        self.assertEqual(me["confirmed_xp"], 0)
        self.assertEqual(me["level"]["name"], "Newcomer")

    def test_leaderboard_tie_breaking_uses_more_valid_reports_first(self):
        from apps.community_alerts.models import HazardReport
        from apps.community_alerts.reputation import apply_admin_adjustment, validate_report_reward

        # Alice: 20 XP via 1 validated report
        r1 = HazardReport.objects.create(
            user=self.alice, hazard_type="flood", severity="moderate",
            latitude=42.0, longitude=-78.0, city="Buffalo", state="New York",
        )
        validate_report_reward(r1)  # 20 XP, 1 valid report

        # Bob: 20 XP via admin adjustment, 0 validated reports
        apply_admin_adjustment(self.bob, 20, "tie seed")

        # Carol: 40 XP via 2 validated reports
        for idx in range(2):
            rc = HazardReport.objects.create(
                user=self.carol, hazard_type="storm", severity="moderate",
                latitude=41.0 + idx * 0.01, longitude=-75.0, city="Scranton", state="Pennsylvania",
            )
            validate_report_reward(rc)

        lb = self.client.get("/api/community-reports/leaderboard/?period=all_time").json()
        self.assertEqual(
            [e["username"] for e in lb["results"]],
            ["rep_carol", "rep_alice", "rep_bob"],
        )

    def test_diamond_profile_displays_max_level(self):
        from apps.community_alerts.reputation import apply_admin_adjustment

        apply_admin_adjustment(self.alice, 1050, "diamond")
        self.client.force_login(self.alice)
        resp = self.client.get("/profile/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Max level")


class MapFilterAndNewHazardTypesTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.user = User.objects.create_user(
            username="mapper", email="mapper@example.com", password="StrongPassword123!"
        )

    def test_drought_and_heatwave_creation_and_72h_expiry(self):
        self.client.force_login(self.user)
        for htype, lat, lon in [("drought", 33.4484, -112.074), ("heatwave", 36.1699, -115.1398)]:
            resp = self.client.post(
                "/api/community-reports/",
                data={
                    "hazard_type": htype,
                    "severity": "high",
                    "description": f"Test {htype} observation",
                    "latitude": lat,
                    "longitude": lon,
                    "city": "Phoenix",
                    "state": "Arizona",
                },
                content_type="application/json",
            )
            self.assertEqual(resp.status_code, 201, resp.content)
            report = HazardReport.objects.get(pk=resp.json()["id"])
            delta_hours = (report.expires_at - report.created_at).total_seconds() / 3600
            self.assertAlmostEqual(delta_hours, 72.0, delta=0.1)

    def test_map_endpoint_category_filtering_and_counts(self):
        from apps.community_alerts.models import MAP_CATEGORY_TO_HAZARD_TYPE

        samples = [
            ("heavy_snowfall", 42.88, -78.87),
            ("storm", 35.46, -97.51),
            ("flood", 29.76, -95.36),
            ("heavy_rainfall", 47.60, -122.33),
            ("drought", 33.44, -112.07),
            ("heatwave", 36.16, -115.13),
            ("earthquake", 34.05, -118.24),
            ("other", 39.73, -104.99),
        ]
        for htype, lat, lon in samples:
            HazardReport.objects.create(
                user=self.user,
                hazard_type=htype,
                severity="moderate",
                latitude=lat,
                longitude=lon,
            )

        all_resp = self.client.get("/api/community-reports/map/")
        self.assertEqual(all_resp.status_code, 200)
        all_data = all_resp.json()
        self.assertEqual(len(all_data["reports"]), len(samples))
        self.assertEqual(all_data["category_counts"]["all"], len(samples))
        for cat_slug, htype in MAP_CATEGORY_TO_HAZARD_TYPE.items():
            if htype is None:
                continue
            self.assertEqual(all_data["category_counts"][cat_slug], 1)
            filtered = self.client.get(f"/api/community-reports/map/?category={cat_slug}")
            self.assertEqual(filtered.status_code, 200)
            reports = filtered.json()["reports"]
            self.assertEqual(len(reports), 1)
            self.assertEqual(reports[0]["hazard_type"], htype)

    def test_dashboard_renders_new_chips_and_report_types(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        for attr in ('data-cat="all"', 'data-cat="earthquake"', 'data-cat="other"', 'data-type="drought"', 'data-type="heatwave"'):
            self.assertContains(resp, attr)
