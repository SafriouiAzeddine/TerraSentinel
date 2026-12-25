from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.settings import (
    SECURE_PROXY_SSL_HEADER,
    _database_settings,
    _read_env_file,
    _secret_key,
    _security_settings,
    _storage_settings,
    _upload_settings,
)


class DeploymentSettingsTests(SimpleTestCase):
    def test_missing_secret_uses_development_only_fallback_locally(self):
        self.assertEqual(
            _secret_key({}),
            "django-insecure-local-development-only",
        )

    def test_missing_secret_fails_clearly_in_deployed_environment(self):
        with self.assertRaisesMessage(
            ImproperlyConfigured,
            "DJANGO_SECRET_KEY must be set in deployed environments.",
        ):
            _secret_key({"VERCEL": "1"})

    def test_local_database_url_does_not_require_a_deployment_secret(self):
        self.assertEqual(
            _secret_key({"DATABASE_URL": "postgresql://localhost/app"}),
            "django-insecure-local-development-only",
        )

    def test_local_env_file_parser_reads_quoted_and_exported_values(self):
        with TemporaryDirectory() as temp_dir:
            env_file = Path(temp_dir) / ".env"
            env_file.write_text(
                "# local settings\nDJANGO_SECRET_KEY='local#secret'\nexport DJANGO_DEBUG=True\n",
                encoding="utf-8",
            )

            self.assertEqual(
                _read_env_file(env_file),
                {
                    "DJANGO_SECRET_KEY": "local#secret",
                    "DJANGO_DEBUG": "True",
                },
            )

    def test_database_settings_fall_back_to_sqlite(self):
        database = _database_settings(None)["default"]

        self.assertEqual(database["ENGINE"], "django.db.backends.sqlite3")
        self.assertTrue(database["NAME"].name.endswith("db.sqlite3"))
        self.assertTrue(database["DISABLE_SERVER_SIDE_CURSORS"])

    def test_postgres_database_url_enforces_ssl_and_disables_server_cursors(self):
        database = _database_settings(
            "postgresql://ts_user:placeholder-password@db.example.com:6543/terrasentinel"
        )["default"]

        self.assertEqual(database["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(database["HOST"], "db.example.com")
        self.assertEqual(database["PORT"], 6543)
        self.assertEqual(database["NAME"], "terrasentinel")
        self.assertEqual(database["OPTIONS"]["sslmode"], "require")
        self.assertEqual(database["CONN_MAX_AGE"], 0)
        self.assertTrue(database["DISABLE_SERVER_SIDE_CURSORS"])

    def test_supabase_storage_uses_public_urls_without_network_access(self):
        environ = {
            "S3_BUCKET_NAME": "hazard-media",
            "S3_ACCESS_KEY_ID": "placeholder-access-key",
            "S3_SECRET_ACCESS_KEY": "placeholder-secret-key",
            "S3_ENDPOINT_URL": "https://project-ref.storage.supabase.co/storage/v1/s3",
            "S3_REGION_NAME": "us-east-1",
            "SUPABASE_PUBLIC_MEDIA_DOMAIN": (
                "project-ref.supabase.co/storage/v1/object/public/hazard-media"
            ),
        }

        storages, media_url = _storage_settings(environ)

        self.assertEqual(storages["default"]["BACKEND"], "storages.backends.s3.S3Storage")
        self.assertEqual(
            storages["default"]["OPTIONS"],
            {
                "bucket_name": "hazard-media",
                "access_key": "placeholder-access-key",
                "secret_key": "placeholder-secret-key",
                "endpoint_url": environ["S3_ENDPOINT_URL"],
                "region_name": "us-east-1",
                "addressing_style": "path",
                "signature_version": "s3v4",
                "querystring_auth": False,
                "file_overwrite": False,
                "default_acl": None,
                "custom_domain": environ["SUPABASE_PUBLIC_MEDIA_DOMAIN"],
            },
        )
        self.assertEqual(
            media_url,
            "https://project-ref.supabase.co/storage/v1/object/public/hazard-media/",
        )
        self.assertEqual(
            storages["staticfiles"]["BACKEND"],
            "whitenoise.storage.CompressedStaticFilesStorage",
        )

    def test_local_media_storage_keeps_filesystem_backend(self):
        storages, media_url = _storage_settings({})

        self.assertEqual(
            storages["default"]["BACKEND"],
            "django.core.files.storage.FileSystemStorage",
        )
        self.assertEqual(media_url, "/media/")

    def test_vercel_upload_limits_default_and_remain_configurable(self):
        self.assertEqual(_upload_settings({"VERCEL": "1"}), (4, 25, False))
        self.assertEqual(
            _upload_settings({"VERCEL": "1", "MAX_IMAGE_MB": "6"}),
            (4, 25, False),
        )
        self.assertEqual(
            _upload_settings({"MAX_IMAGE_MB": "2", "MAX_VIDEO_MB": "10"}),
            (2, 10, True),
        )

    def test_security_settings_disable_https_only_features_when_debug_true(self):
        settings_map = _security_settings(True, {})

        self.assertFalse(settings_map["SECURE_SSL_REDIRECT"])
        self.assertEqual(settings_map["SECURE_HSTS_SECONDS"], 0)
        self.assertFalse(settings_map["SESSION_COOKIE_SECURE"])
        self.assertFalse(settings_map["CSRF_COOKIE_SECURE"])

    def test_security_settings_default_to_https_hardening_when_debug_false(self):
        settings_map = _security_settings(False, {})

        self.assertTrue(settings_map["SECURE_SSL_REDIRECT"])
        self.assertTrue(settings_map["SESSION_COOKIE_SECURE"])
        self.assertTrue(settings_map["CSRF_COOKIE_SECURE"])

    def test_security_settings_allow_disabling_ssl_redirect_explicitly(self):
        settings_map = _security_settings(False, {"DJANGO_SECURE_SSL_REDIRECT": "False"})

        self.assertFalse(settings_map["SECURE_SSL_REDIRECT"])
        self.assertTrue(settings_map["SESSION_COOKIE_SECURE"])
        self.assertTrue(settings_map["CSRF_COOKIE_SECURE"])

    def test_proxy_ssl_header_is_configured_for_vercel(self):
        self.assertEqual(SECURE_PROXY_SSL_HEADER, ("HTTP_X_FORWARDED_PROTO", "https"))
