import hashlib
import logging
import secrets
import smtplib
import sqlite3
import ssl
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Iterator, Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app import config
from app.services.vector_service import VectorService


logger = logging.getLogger(__name__)
DEMO_PRINCIPAL_ID = "demo"
LEGACY_PRINCIPAL_ID = "legacy"
MAX_CLAIM_ATTEMPTS = 5


@dataclass(frozen=True)
class Principal:
    id: str
    kind: str
    full_name: Optional[str] = None
    email: Optional[str] = None


class AuthError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _isoformat(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class AuthService:
    def __init__(self, db_path: Path, vector_store: VectorService):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.vector_store = vector_store
        self.password_hasher = PasswordHasher()
        self._initialize_db()
        self._migrate_legacy_vectors()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path, timeout=15)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize_db(self) -> None:
        with self._connect() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS auth_sessions (
                    session_id TEXT PRIMARY KEY,
                    token_hash TEXT NOT NULL UNIQUE,
                    principal_id TEXT NOT NULL,
                    principal_kind TEXT NOT NULL
                        CHECK (principal_kind IN ('user', 'demo')),
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS legacy_claim_tokens (
                    user_id TEXT PRIMARY KEY,
                    token_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS auth_settings (
                    setting_key TEXT PRIMARY KEY,
                    setting_value TEXT NOT NULL
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    document_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    chunks_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    error_message TEXT,
                    file_hash TEXT,
                    file_path TEXT,
                    owner_id TEXT NOT NULL DEFAULT 'legacy'
                )
                """
            )
            columns = {
                row["name"] for row in db.execute("PRAGMA table_info(documents)")
            }
            if "owner_id" not in columns:
                db.execute(
                    "ALTER TABLE documents ADD COLUMN owner_id TEXT NOT NULL "
                    "DEFAULT 'legacy'"
                )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_documents_owner_id "
                "ON documents(owner_id)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_auth_sessions_expiry "
                "ON auth_sessions(expires_at)"
            )

    def _migrate_legacy_vectors(self) -> None:
        with self._connect() as db:
            rows = db.execute(
                "SELECT document_id, owner_id FROM documents"
            ).fetchall()
        for row in rows:
            self.vector_store.set_document_owner(row["document_id"], row["owner_id"])

    @staticmethod
    def _user_payload(row: sqlite3.Row) -> dict:
        return {
            "id": row["user_id"],
            "full_name": row["full_name"],
            "email": row["email"],
        }

    def _issue_session(
        self, db: sqlite3.Connection, principal_id: str, kind: str
    ) -> dict:
        token = secrets.token_urlsafe(32)
        lifetime_hours = (
            config.DEMO_SESSION_HOURS if kind == "demo" else config.AUTH_SESSION_HOURS
        )
        expires_at = _utcnow() + timedelta(hours=lifetime_hours)
        db.execute(
            """
            INSERT INTO auth_sessions
                (session_id, token_hash, principal_id, principal_kind, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                uuid.uuid4().hex,
                _hash_token(token),
                principal_id,
                kind,
                _isoformat(_utcnow()),
                _isoformat(expires_at),
            ),
        )
        return {"token": token, "expires_at": _isoformat(expires_at)}

    def register(self, full_name: str, email: str, password: str) -> dict:
        full_name = full_name.strip()
        normalized_email = email.strip().casefold()
        password_hash = self.password_hasher.hash(password)
        user_id = f"user_{uuid.uuid4().hex}"
        now = _isoformat(_utcnow())
        try:
            with self._connect() as db:
                db.execute(
                    """
                    INSERT INTO users
                        (user_id, full_name, email, password_hash, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, full_name, normalized_email, password_hash, now, now),
                )
                user = db.execute(
                    "SELECT * FROM users WHERE user_id = ?", (user_id,)
                ).fetchone()
                session = self._issue_session(db, user_id, "user")
        except sqlite3.IntegrityError as exc:
            raise AuthError(
                409, "EMAIL_ALREADY_REGISTERED", "An account with this email already exists."
            ) from exc
        return {"user": self._user_payload(user), **session}

    def login(self, email: str, password: str) -> dict:
        normalized_email = email.strip().casefold()
        with self._connect() as db:
            user = db.execute(
                "SELECT * FROM users WHERE email = ?", (normalized_email,)
            ).fetchone()
        if user is None or not user["is_active"]:
            raise AuthError(401, "INVALID_CREDENTIALS", "Email or password is incorrect.")
        try:
            verified = self.password_hasher.verify(user["password_hash"], password)
        except (VerifyMismatchError, InvalidHashError):
            verified = False
        if not verified:
            raise AuthError(401, "INVALID_CREDENTIALS", "Email or password is incorrect.")
        if self.password_hasher.check_needs_rehash(user["password_hash"]):
            upgraded_hash = self.password_hasher.hash(password)
            with self._connect() as db:
                db.execute(
                    "UPDATE users SET password_hash = ?, updated_at = ? WHERE user_id = ?",
                    (upgraded_hash, _isoformat(_utcnow()), user["user_id"]),
                )
        with self._connect() as db:
            session = self._issue_session(db, user["user_id"], "user")
        return {"user": self._user_payload(user), **session}

    def create_demo_session(self) -> dict:
        principal_id = f"demo_{uuid.uuid4().hex}"
        with self._connect() as db:
            expired_sessions = db.execute(
                """
                SELECT session_id, principal_id FROM auth_sessions
                WHERE principal_kind = 'demo' AND expires_at <= ?
                """,
                (_isoformat(_utcnow()),),
            ).fetchall()
            for session in expired_sessions:
                self._delete_demo_workspace(db, session["principal_id"])
                db.execute(
                    "DELETE FROM auth_sessions WHERE session_id = ?",
                    (session["session_id"],),
                )
            session = self._issue_session(db, principal_id, "demo")
        return {
            **session,
            "user": {
                "id": principal_id,
                "full_name": "Demo Visitor",
                "email": None,
            },
        }

    def get_principal(self, token: str) -> Optional[Principal]:
        token_hash = _hash_token(token)
        with self._connect() as db:
            session = db.execute(
                "SELECT * FROM auth_sessions WHERE token_hash = ?", (token_hash,)
            ).fetchone()
            if session is None:
                return None
            if datetime.fromisoformat(session["expires_at"]) <= _utcnow():
                db.execute(
                    "DELETE FROM auth_sessions WHERE session_id = ?",
                    (session["session_id"],),
                )
                return None
            if session["principal_kind"] == "demo":
                return Principal(
                    session["principal_id"], "demo", "Demo Visitor"
                )
            user = db.execute(
                """
                SELECT user_id, full_name, email, is_active
                FROM users WHERE user_id = ?
                """,
                (session["principal_id"],),
            ).fetchone()
            if user is None or not user["is_active"]:
                db.execute(
                    "DELETE FROM auth_sessions WHERE session_id = ?",
                    (session["session_id"],),
                )
                return None
            return Principal(
                user["user_id"], "user", user["full_name"], user["email"]
            )

    def logout(self, token: str) -> None:
        with self._connect() as db:
            session = db.execute(
                "SELECT principal_id, principal_kind FROM auth_sessions "
                "WHERE token_hash = ?",
                (_hash_token(token),),
            ).fetchone()
            if session and session["principal_kind"] == "demo":
                self._delete_demo_workspace(db, session["principal_id"])
            db.execute(
                "DELETE FROM auth_sessions WHERE token_hash = ?", (_hash_token(token),)
            )

    def _delete_demo_workspace(
        self, db: sqlite3.Connection, principal_id: str
    ) -> None:
        rows = db.execute(
            "SELECT document_id, file_path FROM documents WHERE owner_id = ?",
            (principal_id,),
        ).fetchall()
        for row in rows:
            self.vector_store.delete_document(row["document_id"], principal_id)
            file_path = Path(row["file_path"]) if row["file_path"] else None
            if file_path and file_path.exists():
                file_path.unlink()
        db.execute("DELETE FROM documents WHERE owner_id = ?", (principal_id,))

    def legacy_claim_status(self, principal: Principal) -> dict:
        if principal.kind != "user" or not config.LEGACY_DOCUMENT_OWNER_EMAIL:
            return {"eligible": False, "claimed": False}
        with self._connect() as db:
            claimed = db.execute(
                "SELECT setting_value FROM auth_settings "
                "WHERE setting_key = 'legacy_documents_claimed_to'"
            ).fetchone()
            legacy_count = db.execute(
                "SELECT COUNT(*) AS count FROM documents WHERE owner_id = ?",
                (LEGACY_PRINCIPAL_ID,),
            ).fetchone()["count"]
        return {
            "eligible": (
                principal.email == config.LEGACY_DOCUMENT_OWNER_EMAIL
                and claimed is None
                and legacy_count > 0
            ),
            "claimed": claimed is not None,
        }

    def request_legacy_claim(self, principal: Principal) -> None:
        self._require_legacy_owner(principal)
        if not config.SMTP_HOST or not config.SMTP_FROM_EMAIL:
            raise AuthError(
                503,
                "EMAIL_NOT_CONFIGURED",
                "Email verification is not configured. Set the SMTP settings before claiming existing documents.",
            )

        now = _utcnow()
        with self._connect() as db:
            claimed = db.execute(
                "SELECT 1 FROM auth_settings "
                "WHERE setting_key = 'legacy_documents_claimed_to'"
            ).fetchone()
            if claimed:
                raise AuthError(
                    409, "LEGACY_DOCUMENTS_ALREADY_CLAIMED", "These documents were already claimed."
                )
            previous = db.execute(
                "SELECT created_at FROM legacy_claim_tokens WHERE user_id = ?",
                (principal.id,),
            ).fetchone()
            if previous:
                previous_time = datetime.fromisoformat(previous["created_at"])
                if now - previous_time < timedelta(minutes=1):
                    raise AuthError(
                        429,
                        "CLAIM_EMAIL_RATE_LIMITED",
                        "Please wait a minute before requesting another verification email.",
                    )

            token = secrets.token_urlsafe(32)
            db.execute(
                """
                INSERT INTO legacy_claim_tokens
                    (user_id, token_hash, created_at, expires_at, attempts)
                VALUES (?, ?, ?, ?, 0)
                ON CONFLICT(user_id) DO UPDATE SET
                    token_hash = excluded.token_hash,
                    created_at = excluded.created_at,
                    expires_at = excluded.expires_at,
                    attempts = 0
                """,
                (
                    principal.id,
                    _hash_token(token),
                    _isoformat(now),
                    _isoformat(now + timedelta(minutes=config.LEGACY_CLAIM_TTL_MINUTES)),
                ),
            )
        try:
            self._send_claim_email(principal.email or "", token)
        except (smtplib.SMTPException, OSError, ValueError) as exc:
            logger.exception("Could not send legacy document verification email.")
            with self._connect() as db:
                db.execute(
                    "DELETE FROM legacy_claim_tokens WHERE user_id = ? AND token_hash = ?",
                    (principal.id, _hash_token(token)),
                )
            raise AuthError(
                503,
                "EMAIL_DELIVERY_FAILED",
                "The verification email could not be sent. Check the email-service settings and try again.",
            ) from exc

    def _send_claim_email(self, email: str, token: str) -> None:
        message = EmailMessage()
        message["Subject"] = "Verify your BrainBox document ownership"
        message["From"] = config.SMTP_FROM_EMAIL
        message["To"] = email
        message.set_content(
            "Use this one-time verification code in BrainBox to claim your existing "
            f"documents:\n\n{token}\n\n"
            f"The code expires in {config.LEGACY_CLAIM_TTL_MINUTES} minutes. "
            "If you did not request this, you can ignore this message."
        )
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as smtp:
            if config.SMTP_USE_TLS:
                smtp.starttls(context=ssl.create_default_context())
            if config.SMTP_USERNAME:
                smtp.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            smtp.send_message(message)

    def confirm_legacy_claim(self, principal: Principal, token: str) -> int:
        self._require_legacy_owner(principal)
        submitted_hash = _hash_token(token)
        error = None
        claimed_count = 0
        with self._connect() as db:
            claimed = db.execute(
                "SELECT 1 FROM auth_settings "
                "WHERE setting_key = 'legacy_documents_claimed_to'"
            ).fetchone()
            if claimed:
                error = AuthError(
                    409, "LEGACY_DOCUMENTS_ALREADY_CLAIMED", "These documents were already claimed."
                )
            claim = db.execute(
                "SELECT * FROM legacy_claim_tokens WHERE user_id = ?",
                (principal.id,),
            ).fetchone()
            if error is None and claim is None:
                error = AuthError(
                    400, "CLAIM_CODE_INVALID", "The verification code is invalid or expired."
                )
            if error is None and datetime.fromisoformat(claim["expires_at"]) <= _utcnow():
                db.execute(
                    "DELETE FROM legacy_claim_tokens WHERE user_id = ?", (principal.id,)
                )
                error = AuthError(
                    400, "CLAIM_CODE_EXPIRED", "The verification code has expired. Request a new one."
                )
            if error is None and not secrets.compare_digest(
                claim["token_hash"], submitted_hash
            ):
                attempts = claim["attempts"] + 1
                if attempts >= MAX_CLAIM_ATTEMPTS:
                    db.execute(
                        "DELETE FROM legacy_claim_tokens WHERE user_id = ?",
                        (principal.id,),
                    )
                else:
                    db.execute(
                        "UPDATE legacy_claim_tokens SET attempts = ? WHERE user_id = ?",
                        (attempts, principal.id),
                    )
                error = AuthError(
                    400, "CLAIM_CODE_INVALID", "The verification code is invalid or expired."
                )

            if error is None:
                document_ids = [
                    row["document_id"]
                    for row in db.execute(
                        "SELECT document_id FROM documents WHERE owner_id = ?",
                        (LEGACY_PRINCIPAL_ID,),
                    ).fetchall()
                ]
                if not document_ids:
                    error = AuthError(
                        404, "LEGACY_DOCUMENTS_NOT_FOUND", "There are no existing documents to claim."
                    )
                else:
                    updated_ids = []
                    try:
                        for document_id in document_ids:
                            self.vector_store.set_document_owner(
                                document_id, principal.id
                            )
                            updated_ids.append(document_id)
                        db.execute(
                            "UPDATE documents SET owner_id = ? WHERE owner_id = ?",
                            (principal.id, LEGACY_PRINCIPAL_ID),
                        )
                        db.execute(
                            """
                            INSERT INTO auth_settings (setting_key, setting_value)
                            VALUES ('legacy_documents_claimed_to', ?)
                            """,
                            (principal.id,),
                        )
                        db.execute(
                            "DELETE FROM legacy_claim_tokens WHERE user_id = ?",
                            (principal.id,),
                        )
                        claimed_count = len(document_ids)
                    except Exception:
                        for document_id in updated_ids:
                            self.vector_store.set_document_owner(
                                document_id, LEGACY_PRINCIPAL_ID
                            )
                        raise
        if error:
            raise error
        return claimed_count

    def _require_legacy_owner(self, principal: Principal) -> None:
        if (
            principal.kind != "user"
            or not config.LEGACY_DOCUMENT_OWNER_EMAIL
            or principal.email != config.LEGACY_DOCUMENT_OWNER_EMAIL
        ):
            raise AuthError(
                403,
                "LEGACY_CLAIM_NOT_ALLOWED",
                "This account is not permitted to claim the existing documents.",
            )
