"""Runtime authorisation for paid research (CP9.5-C2a runtime safeguard correction, G1/G3).

``TrustedOwner`` is an identity assertion only. Whether that owner may spend on paid
research is decided here, from the authoritative application database state, at each
gate (preflight, before the run and reservation, at the service entry and immediately
before dispatch):

* the account exists and ``app.users.status`` is ``active`` (the schema ties
  ``status = 'deleted'`` to ``deleted_at``, so an active account is never deleted);
* the feature (``lucy.research``) is an *effective* grant: not revoked, already valid
  and not expired at the database transaction time;
* the resolved account is the research owner;
* optionally a role (the C2a evaluation requires ``owner``; the generic service does not,
  so feature-based access stays available to a future public assistant).

Account, role and entitlement resolution is **not** reimplemented: it is
``diski9.backend.auth.accounts.account`` (the resolver behind every server session and
the G4/R3 owner listing). No ``Principal`` is constructed. Each check runs in its own
short, read-only transaction on the application engine supplied by the trusted caller;
no transaction is held across a provider call. Failures carry reason codes only (never a
personal detail, URL or database message).

Trust boundary (the contract CP9.6 must follow):

* production runtimes are built by ``settings.runtime_from_env``, which accepts only the
  exact :class:`EntitlementAuthoriser` type. That class cannot be subclassed and its
  instances cannot have methods or attributes replaced, so an overridden permissive
  decision cannot be substituted by ordinary application code. Authorisers are matched
  by exact type at every gate; anything else (missing, ad hoc, subclass) is refused;
* the feature policy is fixed: paid research authorisers accept only the features in
  :data:`RESEARCH_FEATURES` (currently ``lucy.research``) and every gate requires
  ``lucy.research`` for ``investigate`` and ``fact_check``;
* :class:`SyntheticAuthoriser` exists for offline tests and dry runs only. It is accepted
  only when the runtime is not a production runtime **and** both providers are
  positively identified as offline (:func:`offline_provider`): the exact offline
  ``FakeProvider``, or the exact ``OpenAIResponsesProvider`` holding a client whose
  exact type was explicitly registered with :func:`register_offline_transport` (the
  dry-run ``ScriptedClient`` and the test ``FakeClient``). An unknown provider, a
  wrapper, an unregistered client or a provider without a client is not offline;
* a production (authoritative) runtime must use a repository bound to the owner
  (``settings.require_repository_owner``); only an offline synthetic runtime may use an
  unbound in-memory repository;
* the caller (server session, or the operator-run C2a runner) establishes *who*; this
  module decides *whether*, every time.

This protects against accidental application-level bypass; it is not a defence against
arbitrary code already running inside the trusted process.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

FEATURE_RESEARCH = "lucy.research"
# The only entitlement that authorises paid research. A future public assistant adds its
# own feature here deliberately; unrelated features (lucy.voice, ...) are never accepted.
RESEARCH_FEATURES = frozenset({FEATURE_RESEARCH})


def _research_feature(feature: str) -> str:
    if feature not in RESEARCH_FEATURES:
        raise ValueError("not a paid research feature")
    return feature


class ResearchNotAuthorised(PermissionError):
    """Paid research refused for this owner. ``reason`` is a short code."""

    def __init__(self, reason: str):
        super().__init__(f"paid research is not authorised for this account ({reason})")
        self.reason = reason


@dataclass(frozen=True)
class AuthorisationResult:
    ok: bool
    reason: str  # "ok" or a refusal code
    status: str | None = None  # account status, when resolved
    entitled: bool = False
    role_ok: bool | None = None  # None when no role is required

    def facts(self) -> dict:
        """Report-safe summary (no identifiers, names or email)."""
        return {"ok": self.ok, "reason": self.reason, "account_status": self.status,
                "entitled": self.entitled, "role_ok": self.role_ok}  # fmt: skip


def _refused(reason: str, **kw) -> AuthorisationResult:
    return AuthorisationResult(False, reason, **kw)


def resolve(conn, user_id, *, feature: str, require_role: str | None = None) -> AuthorisationResult:
    """Decide from the authoritative account view (never raises)."""
    from sqlalchemy.exc import NoResultFound

    from diski9.backend.auth import accounts

    try:
        uid = UUID(str(user_id))
    except (TypeError, ValueError, AttributeError):
        return _refused("invalid_identity")
    try:
        view = accounts.account(conn, uid)
    except NoResultFound:
        return _refused("account_not_found")
    except Exception as exc:  # noqa: BLE001 - the type only; never a URL or message
        return _refused(f"resolution_error:{type(exc).__name__}")
    status = view.status
    entitled = feature in view.features
    role_ok = None if require_role is None else require_role in view.roles
    kw = {"status": status, "entitled": entitled, "role_ok": role_ok}
    if view.user_id != uid:
        return _refused("identity_mismatch", **kw)
    if status == "deleted":
        return _refused("account_deleted", **kw)
    if status == "suspended":
        return _refused("account_suspended", **kw)
    if status != "active":
        return _refused("account_inactive", **kw)
    if not entitled:
        return _refused("entitlement_absent", **kw)
    if role_ok is False:
        return _refused(f"{require_role}_role_absent", **kw)
    return AuthorisationResult(True, "ok", **kw)


def _owner_id(owner) -> str:
    from .settings import TrustedOwner

    if not isinstance(owner, TrustedOwner):
        raise ResearchNotAuthorised("identity_not_server_established")
    return owner.user_id


class EntitlementAuthoriser:
    """The authoritative authoriser: a fresh, short, read-only transaction per check.

    Final: subclassing raises ``TypeError`` and ``__slots__`` prevents replacing
    ``check`` or the policy on an instance, so the authoritative decision cannot be
    overridden by ordinary application code (gates also match the exact type)."""

    __slots__ = ("_engine", "_feature", "_require_role")

    def __init_subclass__(cls, **kw):
        raise TypeError("EntitlementAuthoriser is final: the authoritative decision cannot "
                        "be overridden")  # fmt: skip

    def __init__(self, engine, *, feature: str = FEATURE_RESEARCH,
                 require_role: str | None = None):  # fmt: skip
        if engine is None:
            raise ValueError("the entitlement authoriser needs the application engine")
        self._engine = engine
        self._feature = _research_feature(feature)
        self._require_role = require_role

    @property
    def feature(self) -> str:
        return self._feature

    @property
    def require_role(self) -> str | None:
        return self._require_role

    def check(self, owner_or_id) -> AuthorisationResult:
        """The decision for an owner (or a raw id, for the preflight); never raises."""
        from .settings import TrustedOwner

        uid = owner_or_id.user_id if isinstance(owner_or_id, TrustedOwner) else owner_or_id
        try:
            with self._engine.connect() as conn, conn.begin():
                if conn.dialect.name == "postgresql":
                    from sqlalchemy import text

                    conn.execute(text("SET TRANSACTION READ ONLY"))
                return resolve(conn, uid, feature=self._feature,
                               require_role=self._require_role)  # fmt: skip
        except Exception as exc:  # noqa: BLE001 - connection or privilege failure
            return _refused(f"resolution_error:{type(exc).__name__}")

    def __call__(self, owner) -> None:
        r = self.check(_owner_id(owner))
        if not r.ok:
            raise ResearchNotAuthorised(r.reason)


class SyntheticAuthoriser:
    """**Offline only** (tests, dry runs). ``decide(owner_id)`` returns ``None`` to allow or
    a refusal code. ``require_runtime`` refuses it for production runtimes and for
    providers using the real OpenAI SDK client."""

    def __init__(self, decide: Callable[[str], str | None] | None = None, *,
                 feature: str = FEATURE_RESEARCH, require_role: str | None = None):  # fmt: skip
        self._decide = decide or (lambda _uid: None)
        self.feature = _research_feature(feature)
        self.require_role = require_role
        self.calls: list[str] = []

    def check(self, owner_or_id) -> AuthorisationResult:
        from .settings import TrustedOwner

        uid = owner_or_id.user_id if isinstance(owner_or_id, TrustedOwner) else str(owner_or_id)
        self.calls.append(uid)
        try:
            reason = self._decide(uid)
        except Exception as exc:  # noqa: BLE001 - fail closed, like the real resolver
            reason = f"resolution_error:{type(exc).__name__}"
        if reason is None:
            return AuthorisationResult(True, "ok", "active", True,
                                       None if self.require_role is None else True)  # fmt: skip
        return _refused(reason)

    def __call__(self, owner) -> None:
        r = self.check(_owner_id(owner))
        if not r.ok:
            raise ResearchNotAuthorised(r.reason)


AUTHORISERS = (EntitlementAuthoriser, SyntheticAuthoriser)


def is_authoritative(authoriser) -> bool:
    """Exactly the database-backed authoriser (never a subclass or look-alike)."""
    return type(authoriser) is EntitlementAuthoriser


def is_synthetic(authoriser) -> bool:
    return type(authoriser) is SyntheticAuthoriser


# ------------------------------------------------------------------ positive offline boundary
_OFFLINE_TRANSPORTS: dict[type, str] = {}
_PROVIDER_WRAPPERS: dict[type, str] = {}


def register_offline_transport(cls: type) -> type:
    """Declare a scripted client class (exact type, not its subclasses) as an offline
    test transport: it must have no network code and hold no credentials. Used as a
    class decorator by the dry-run ``ScriptedClient`` and the test ``FakeClient``. The
    real SDK package can never be registered."""
    if not isinstance(cls, type):
        raise TypeError("an offline transport is a class")
    if _sdk_module(cls):
        raise ValueError("the real provider SDK is never an offline transport")
    _OFFLINE_TRANSPORTS[cls] = f"{cls.__module__}.{cls.__qualname__}"
    return cls


def register_provider_wrapper(cls: type, inner_attr: str) -> type:
    """Declare a provider wrapper that performs no request itself and delegates to the
    provider held in ``inner_attr`` (the C2a pre-send guard). The wrapped provider is
    what the offline check examines."""
    if not isinstance(cls, type) or not inner_attr:
        raise TypeError("a provider wrapper is a class with a named inner provider")
    _PROVIDER_WRAPPERS[cls] = inner_attr
    return cls


def _sdk_module(cls) -> bool:
    mod = getattr(cls, "__module__", "") or ""
    return mod == "openai" or mod.startswith("openai.")


def offline_provider(provider, _depth: int = 0) -> bool:
    """Positive identification of a provider that cannot contact an external provider:
    the exact offline ``FakeProvider``, or the exact ``OpenAIResponsesProvider`` whose
    client's exact type is a registered offline transport (registered wrappers are
    unwrapped). Everything else, including unknown providers, application wrappers,
    unregistered or subclassed clients and providers without a client, is not offline."""
    from diski9.match_research.provider import FakeProvider
    from diski9.research_providers.openai_responses import OpenAIResponsesProvider

    t = type(provider)
    if t in _PROVIDER_WRAPPERS and _depth < 3:
        try:
            inner = object.__getattribute__(provider, _PROVIDER_WRAPPERS[t])
        except AttributeError:
            return False
        return offline_provider(inner, _depth + 1)
    if t is FakeProvider:
        return True
    if t is OpenAIResponsesProvider:
        try:
            client = object.__getattribute__(provider, "client")
        except AttributeError:
            return False
        ct = type(client)
        return ct in _OFFLINE_TRANSPORTS and not _sdk_module(ct)
    return False


def uses_real_sdk(provider) -> bool:
    """True when a provider holds the real OpenAI SDK client. Supplementary evidence only:
    its absence never establishes that a provider is offline (see :func:`offline_provider`)."""
    client = getattr(provider, "client", None)
    return client is not None and _sdk_module(type(client))


__all__ = [
    "AUTHORISERS",
    "FEATURE_RESEARCH",
    "RESEARCH_FEATURES",
    "AuthorisationResult",
    "EntitlementAuthoriser",
    "ResearchNotAuthorised",
    "SyntheticAuthoriser",
    "is_authoritative",
    "is_synthetic",
    "offline_provider",
    "register_offline_transport",
    "register_provider_wrapper",
    "resolve",
    "uses_real_sdk",
]
