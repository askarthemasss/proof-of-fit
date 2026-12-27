import unittest

from starlette.requests import Request
from app.hosting_policy import HostingPolicy, HostingConfigurationError, canonical_https_origin

HOST = "portfolio.example.test"
ORIGIN = "https://" + HOST


def request(headers, scheme="https"):
    return Request({
        "type": "http", "method": "GET", "scheme": scheme, "path": "/healthz",
        "headers": [(k.encode(), v.encode()) for k, v in headers],
        "query_string": b"", "server": (HOST, 443),
    })


class HostedPolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = HostingPolicy.from_environment({"PROOF_FIT_HOSTED_ORIGIN": ORIGIN})

    def test_local_is_default_and_hosted_explicit(self):
        self.assertIsNone(HostingPolicy.from_environment({}))
        self.assertEqual(self.policy.host, HOST)
        with self.assertRaises(HostingConfigurationError):
            HostingPolicy.from_environment({}, required=True)
        for value in ("", "http://a.b", "https://localhost", "https://x.local", "https://127.0.0.1",
                      "https://a.b:443", "https://a.b/", "https://user@a.b", "https://*.a.b",
                      "https://a.b?q=1", "https://a.b#x", "https://A.b"):
            with self.subTest(value=value), self.assertRaises(HostingConfigurationError):
                HostingPolicy.from_environment({"PROOF_FIT_HOSTED_ORIGIN": value})

    def test_exact_preview_origin_from_platform_not_request(self):
        env = {"PROOF_FIT_HOSTED_USE_VERCEL_PREVIEW": "1", "VERCEL": "1",
               "VERCEL_ENV": "preview", "VERCEL_URL": "test-project-hash.vercel.app"}
        self.assertEqual(HostingPolicy.from_environment(env).host, "test-project-hash.vercel.app")
        for edit in ({"VERCEL_ENV": "production"}, {"VERCEL": "0"}, {"VERCEL_URL": "evil.invalid/path"},
                     {"PROOF_FIT_HOSTED_ORIGIN": ORIGIN}):
            with self.assertRaises(HostingConfigurationError):
                HostingPolicy.from_environment(env | edit)

    def test_exact_valid_host_origin_and_trusted_scheme(self):
        valid = [("host", HOST), ("origin", ORIGIN), ("x-forwarded-host", HOST),
                 ("x-forwarded-proto", "https"), ("sec-fetch-site", "same-origin")]
        self.assertIsNone(self.policy.reject_reason(request(valid)))
        self.assertIsNone(self.policy.reject_reason(request([("host", HOST)])))
        self.assertIsNotNone(self.policy.reject_reason(request(valid, scheme="http")))

    def test_reject_forged_duplicate_or_cross_origin(self):
        valid = [("host", HOST)]
        for headers in (
            [], [("host", "evil.invalid")], [("host", HOST + ":443")], valid + valid,
            valid + [("origin", "https://evil.invalid")], valid + [("origin", ORIGIN)] * 2,
            valid + [("x-forwarded-host", "evil.invalid")],
            valid + [("x-forwarded-proto", "http")],
            valid + [("forwarded", "host=evil.invalid; proto=https")],
            valid + [("sec-fetch-site", "cross-site")],
            valid + [("sec-fetch-site", "same-origin"), ("sec-fetch-site", "cross-site")],
        ):
            with self.subTest(headers=headers):
                self.assertIsNotNone(self.policy.reject_reason(request(headers)))

    def test_hosted_secret_and_tls_requirements(self):
        dsn = "postgresql://runtime:fake-test-secret@pg.example.test/proof?sslmode=verify-full"
        from psycopg.conninfo import conninfo_to_dict
        fields = conninfo_to_dict(self.policy.require_database({"PROOF_FIT_DATABASE_URL": dsn}))
        self.assertEqual(fields["sslmode"], "verify-full")
        self.assertEqual(fields["sslrootcert"], "system")
        self.assertEqual(fields["gssencmode"], "disable")
        for env in (
            {}, {"PROOF_FIT_DATABASE_URL": dsn.replace("verify-full", "require")},
            {"PROOF_FIT_DATABASE_URL": dsn.replace("pg.example.test", "localhost")},
            {"PROOF_FIT_DATABASE_URL": dsn.replace("runtime", "postgres")},
            {"PROOF_FIT_DATABASE_URL": dsn + "&hostaddr=127.0.0.1"},
            {"PROOF_FIT_DATABASE_URL": dsn, "PROOF_FIT_ADMIN_DATABASE_URL": ""},
            {"PROOF_FIT_DATABASE_URL": dsn, "PROOF_FIT_MODEL_DIR": "/weights"},
        ):
            with self.assertRaises(HostingConfigurationError) as exc:
                self.policy.require_database(env)
            self.assertNotIn("fake-test-secret", str(exc.exception))
