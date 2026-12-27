"""Explicit hosted security policy; local startup remains unchanged unless enabled.

The configured origin is the authority. Request-provided forwarding headers never
select the origin. Hosted deployment must use a trusted HTTPS platform ingress.
"""
from dataclasses import dataclass
import ipaddress
import re
from typing import Mapping
from urllib.parse import urlsplit

from starlette.requests import Request

LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")


class HostingConfigurationError(RuntimeError):
    """Generic configuration messages never reveal DSN values."""


def canonical_https_origin(value: str) -> tuple[str, str]:
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        if not host or value != "https://" + host or len(host) > 253:
            raise ValueError
        labels = host.split(".")
        if len(labels) < 2 or not all(LABEL.fullmatch(label) for label in labels):
            raise ValueError
        if labels[-1] in ("localhost", "local") or labels[-1].isdigit():
            raise ValueError
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ValueError
    except ValueError:
        raise HostingConfigurationError("Set an exact HTTPS DNS origin without a port, path, wildcard or credentials.") from None
    return value, host


@dataclass(frozen=True)
class HostingPolicy:
    origin: str
    host: str

    @classmethod
    def from_environment(cls, env: Mapping[str, str], *, required: bool = False):
        explicit = env.get("PROOF_FIT_HOSTED_ORIGIN", "")
        platform = env.get("PROOF_FIT_HOSTED_USE_VERCEL_PREVIEW", "")
        if platform not in ("", "0", "1"):
            raise HostingConfigurationError("Invalid hosted preview mode.")
        if platform == "1":
            # Only a configured Vercel preview can derive its own exact origin
            # from provider-injected environment. Never derive it from headers.
            if explicit or env.get("VERCEL") != "1" or env.get("VERCEL_ENV") != "preview":
                raise HostingConfigurationError("Hosted preview requires Vercel preview environment and no explicit origin.")
            explicit = "https://" + env.get("VERCEL_URL", "")
        if not explicit:
            if required or "PROOF_FIT_HOSTED_ORIGIN" in env or platform == "1":
                raise HostingConfigurationError("An explicit hosted origin is required.")
            return None
        origin, host = canonical_https_origin(explicit)
        return cls(origin, host)

    def reject_reason(self, request: Request) -> str | None:
        # Each authority-bearing header must be singular and exact. Do not
        # permit wildcard, trailing dots, alternate ports, forwarded host
        # overrides, or permissive same-site subdomain access.
        expected = {
            "host": self.host,
            "origin": self.origin,
            "x-forwarded-host": self.host,
            "x-forwarded-proto": "https",
        }
        for name, value in expected.items():
            supplied = request.headers.getlist(name)
            if (name == "host" and not supplied) or (supplied and supplied != [value]):
                return "Request origin or host rejected"
        if request.headers.getlist("forwarded"):
            return "Untrusted forwarding metadata rejected"
        fetch_sites = request.headers.getlist("sec-fetch-site")
        if len(fetch_sites) > 1 or any(value == "cross-site" for value in fetch_sites):
            return "Cross-origin request rejected"
        # The platform must deliver an HTTPS ASGI scope; an attacker cannot
        # upgrade a plain HTTP scope by merely setting x-forwarded-proto.
        if request.scope.get("scheme") != "https":
            return "HTTPS required"
        return None

    def require_database(self, env: Mapping[str, str]) -> str:
        # The admin DSN must never exist in a server's environment.
        if "PROOF_FIT_ADMIN_DATABASE_URL" in env:
            raise HostingConfigurationError("Remove the administrative database credential from the web runtime.")
        if env.get("PROOF_FIT_MODEL_DIR"):
            raise HostingConfigurationError("The hosted profile does not enable local model weights until separately verified.")
        dsn = env.get("PROOF_FIT_DATABASE_URL", "")
        try:
            from psycopg.conninfo import conninfo_to_dict, make_conninfo
            fields = conninfo_to_dict(dsn)
            if (
                not dsn or fields.get("sslmode") != "verify-full"
                or not fields.get("host") or not fields.get("user")
                or not fields.get("password") or not fields.get("dbname")
                or fields.get("hostaddr") or fields.get("service")
                or fields.get("options") or fields.get("sslcert")
            ):
                raise ValueError
            canonical_https_origin("https://" + fields["host"])
            if fields["user"] in ("postgres", "proof_fit_owner", "proof_fit_app"):
                raise ValueError
        except Exception:
            # psycopg errors may include connection parameter text; never
            # echo the supplied connection string or its constituent fields.
            raise HostingConfigurationError("Hosted runtime requires a dedicated non-owner PostgreSQL login, verified TLS and private DSN.") from None
        # Force TLS rather than opportunistic GSS encryption; use the host trust
        # store for public managed PostgreSQL certificates unless a separately
        # reviewed CA file is configured.
        return make_conninfo(dsn, gssencmode="disable", sslrootcert=fields.get("sslrootcert") or "system")

    @staticmethod
    def validate_runtime_role(store) -> None:
        # WorkspaceStore checks app membership, forced tenant RLS, owner
        # membership, superuser/bypass RLS and direct access to token digests.
        store.validate_role()
        with store.connect() as connection, connection.cursor() as cursor:
            cursor.execute("""
                SELECT rolcreatedb, rolcreaterole, rolreplication,
                    has_schema_privilege(current_user, 'proof_fit', 'CREATE') AS schema_create,
                    EXISTS (SELECT 1 FROM pg_roles other
                      WHERE other.rolname NOT IN (current_user, 'proof_fit_app')
                        AND pg_has_role(current_user, other.oid, 'MEMBER')) AS extra_role_membership
                FROM pg_roles WHERE rolname=current_user
            """)
            row = cursor.fetchone()
            if not row or any(row.values()):
                raise HostingConfigurationError("Hosted runtime role must not create databases, roles, schema objects or replicate data.")
