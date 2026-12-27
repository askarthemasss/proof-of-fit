"""Offline operator command: provision short-lived tenant-scoped bearer credentials.

The administrative DSN is never passed to the API process.
"""
import argparse
import hashlib
from os import environ
from secrets import token_urlsafe
from uuid import UUID, uuid4

import psycopg

def create_tenant(connection, name, display_name):
    token = token_urlsafe(32)
    tenant_id, member_id = uuid4(), uuid4()
    digest = hashlib.sha256(token.encode("ascii")).digest()
    with connection.cursor() as cursor:
        cursor.execute("INSERT INTO proof_fit.tenant(id,name) VALUES (%s,%s)", (tenant_id,name))
        cursor.execute("INSERT INTO proof_fit.member(tenant_id,id,display_name) VALUES (%s,%s,%s)",
                       (tenant_id,member_id,display_name))
        cursor.execute("""INSERT INTO proof_fit.access_token(digest,tenant_id,member_id,expires_at)
            VALUES (%s,%s,%s,statement_timestamp() + interval '8 hours')""", (digest,tenant_id,member_id))
    return tenant_id, member_id, token

def revoke_member(connection, tenant_id, member_id):
    with connection.cursor() as cursor:
        cursor.execute("""UPDATE proof_fit.access_token SET revoked_at=statement_timestamp()
            WHERE tenant_id=%s AND member_id=%s AND revoked_at IS NULL""",(tenant_id,member_id))
        return cursor.rowcount

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command",required=True)
    provision = sub.add_parser("provision")
    provision.add_argument("--tenant",required=True)
    provision.add_argument("--name",required=True)
    revoke = sub.add_parser("revoke")
    revoke.add_argument("--tenant-id",type=UUID,required=True)
    revoke.add_argument("--member-id",type=UUID,required=True)
    args = parser.parse_args()
    dsn = environ.get("PROOF_FIT_ADMIN_DATABASE_URL")
    if not dsn:
        parser.error("Set PROOF_FIT_ADMIN_DATABASE_URL in the administrative environment")
    try:
        with psycopg.connect(dsn,connect_timeout=5) as connection:
            if args.command == "provision":
                result = create_tenant(connection,args.tenant,args.name)
            else:
                count = revoke_member(connection,args.tenant_id,args.member_id)
    except psycopg.Error:
        parser.exit(1,"Workspace administrative operation failed; inspect private database setup.\n")
    if args.command == "provision":
        tenant_id, member_id, token = result
        # Operator deliberately requests a newly issued credential. It is shown once
        # in this local terminal; never paste it into chat, logs, URLs, or a repository.
        print(f"Tenant: {tenant_id}\nMember: {member_id}\nBearer token (expires in 8 hours): {token}")
    else:
        print(f"Revoked credentials: {count}")

if __name__ == "__main__":
    main()
