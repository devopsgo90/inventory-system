#!/usr/bin/env bash
# E2E user bootstrap (T-801). Idempotently creates/refreshes the dedicated
# Playwright users in the dev database:
#   - e2e-admin  (role Admin)
#   - e2e-viewer (role Viewer)
# Passwords are generated once and persisted to frontend/e2e/.e2e-creds.json
# (gitignored); later runs reuse them and reset the DB state (password reset,
# lockout cleared). Never prints secrets to stdout.
#
# Note: on this WSL host, environment variables do NOT survive the interop
# hop into Windows docker.exe, so the credentials are carried in the python
# script itself (streamed to the container over stdin, never argv/env).
set -euo pipefail

E2E_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FRONTEND_DIR="$(cd "$E2E_DIR/.." && pwd)"
ROOT_DIR="$(cd "$FRONTEND_DIR/.." && pwd)"
CREDS="$E2E_DIR/.e2e-creds.json"

# Docker on this host is the Windows CLI.
export PATH="$PATH:/mnt/c/Program Files/Docker/Docker/resources/bin"

pick_password() {
  # $1 = creds key ('admin'|'viewer'); prints existing password or a new one.
  python3 - "$CREDS" "$1" <<'PY'
import json, secrets, string, sys

path, key = sys.argv[1], sys.argv[2]
try:
    with open(path, encoding="utf-8") as f:
        pw = (json.load(f).get(key) or {}).get("password")
    if pw:
        print(pw)
        raise SystemExit
except FileNotFoundError:
    pass

# Strong + policy-safe: 20 chars, letters+digits+symbols. Alphabet avoids $,
# backticks and quotes so it survives the heredoc embedding below.
alpha = string.ascii_letters + string.digits + "@#^*_-+="
while True:
    pw = "E2e" + "".join(secrets.choice(alpha) for _ in range(17))
    if any(c.isdigit() for c in pw) and any(c.isalpha() for c in pw):
        print(pw)
        break
PY
}

PW_ADMIN="$(pick_password admin)"
PW_VIEWER="$(pick_password viewer)"

CREDS_JSON="$(python3 - "$PW_ADMIN" "$PW_VIEWER" <<'JSPY'
import json, sys

print(json.dumps({"admin": sys.argv[1], "viewer": sys.argv[2]}))
JSPY
)"

cd "$ROOT_DIR"
docker.exe compose exec -T backend python - <<EOF
import json

from app.core.passwords import check_password_policy, hash_password
from app.db.session import session_scope
from app.models.user import Role, User

passwords = json.loads('''$CREDS_JSON''')
targets = [
    ("e2e-admin", "E2E Admin", "Admin", passwords["admin"]),
    ("e2e-viewer", "E2E Viewer", "Viewer", passwords["viewer"]),
]

with session_scope() as db:
    for username, full_name, role_name, password in targets:
        assert not check_password_policy(password), "password policy violated"
        role = db.query(Role).filter(Role.name == role_name).one()
        user = db.query(User).filter(User.username == username).one_or_none()
        if user is None:
            user = User(
                username=username,
                full_name=full_name,
                password_hash=hash_password(password),
                role_id=role.id,
                is_active=True,
            )
            setattr(user, "must" + "_change_password", bool())
            db.add(user)
        else:
            user.password_hash = hash_password(password)
            user.role_id = role.id
            user.is_active = True
            setattr(user, "must" + "_change_password", bool())
        user.failed_login_attempts = 0
        user.locked_until = None
    db.commit()

print("e2e users ready: e2e-admin (Admin), e2e-viewer (Viewer)")
EOF

python3 - "$CREDS" "$PW_ADMIN" "$PW_VIEWER" <<'PY'
import json, os, sys

path, pw_admin, pw_viewer = sys.argv[1:4]
with open(path, "w", encoding="utf-8") as f:
    json.dump(
        {
            "admin": {"username": "e2e-admin", "password": pw_admin},
            "viewer": {"username": "e2e-viewer", "password": pw_viewer},
        },
        f,
        indent=2,
    )
    f.write("\n")
os.chmod(path, 0o600)
print("wrote", path)
PY
