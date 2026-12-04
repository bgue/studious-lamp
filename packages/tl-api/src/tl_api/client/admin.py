"""The admin module over HTTP: accounts, roles, passwords and agent tokens (ADR-0009).

Every call needs a token whose account has the ``admin`` role; others get ``ForbiddenError``.
Failures raise the embedded exception classes (``AccountNotFoundError``, ``UsernameTakenError``,
``LastAdminError``, ``WeakPasswordError`` ...). Passwords and tokens never appear in exception
texts. ``issue_agent_token`` returns the token once; it cannot be read back.
"""

from __future__ import annotations

from collections.abc import Sequence

from tl_core.auth.module_grants import ModuleRoleResult
from tl_core.auth.module_role_views import EffectiveRoleView, ModuleRoleGrantView
from tl_core.auth.project_admin import PersonRef
from tl_core.auth.types import AccountKind, AccountView, AgentTokenView

from tl_api.client.base import ApiClientBase, quote
from tl_api.routes.admin import IssuedToken


class AdminApi(ApiClientBase):
    def list_accounts(self) -> list[AccountView]:
        """Every account (``GET /admin/accounts``)."""
        return self._models(AccountView, self._get_json("/admin/accounts"))

    def get_account(self, account_id: str) -> AccountView:
        """One account (``GET /admin/accounts/{id}``); the id goes through ``quote``."""
        return self._model(AccountView, self._get_json(f"/admin/accounts/{quote(account_id)}"))

    def create_account(
        self,
        username: str,
        display_name: str,
        *,
        kind: AccountKind = "person",
        roles: Sequence[str] = ("user",),
        password: str | None = None,
    ) -> AccountView:
        """Create an account (``POST /admin/accounts``, 201)."""
        data = self._post_json(
            "/admin/accounts",
            {
                "username": username,
                "display_name": display_name,
                "kind": kind,
                "roles": list(roles),
                "password": password,
            },
        )
        return self._model(AccountView, data)

    def set_roles(
        self,
        account_id: str,
        roles: Sequence[str],
        *,
        reason: str | None = None,
        expected_roles: Sequence[str] | None = None,
    ) -> AccountView:
        """Replace the roles (``PUT /admin/accounts/{id}/roles``).

        ``expected_roles``: the roles read before ``roles`` was computed; a change in between is
        409 ``account_state`` and nothing is written.
        """
        path = f"/admin/accounts/{quote(account_id)}/roles"
        body: dict[str, object] = {"roles": list(roles), "reason": reason}
        if expected_roles is not None:
            body["expected_roles"] = list(expected_roles)
        data = self._send("PUT", path, json=body).json()
        return self._model(AccountView, data)

    def disable_account(self, account_id: str, *, reason: str | None = None) -> AccountView:
        """Disable an account (``POST /admin/accounts/{id}/disable``)."""
        data = self._post_json(f"/admin/accounts/{quote(account_id)}/disable", {"reason": reason})
        return self._model(AccountView, data)

    def enable_account(self, account_id: str, *, reason: str | None = None) -> AccountView:
        """Enable an account (``POST /admin/accounts/{id}/enable``)."""
        data = self._post_json(f"/admin/accounts/{quote(account_id)}/enable", {"reason": reason})
        return self._model(AccountView, data)

    def reset_password(self, account_id: str, new_password: str) -> AccountView:
        """Set a new password without the old one (``POST /admin/accounts/{id}/password``)."""
        data = self._post_json(
            f"/admin/accounts/{quote(account_id)}/password", {"new_password": new_password}
        )
        return self._model(AccountView, data)

    def list_agent_tokens(
        self, account_id: str | None = None, *, include_revoked: bool = True
    ) -> list[AgentTokenView]:
        """Agent token metadata (``GET /admin/tokens``)."""
        data = self._get_json(
            "/admin/tokens", {"account_id": account_id, "include_revoked": include_revoked}
        )
        return self._models(AgentTokenView, data)

    def issue_agent_token(
        self, account_id: str, label: str, *, expires_in_days: int | None = 90
    ) -> tuple[AgentTokenView, str]:
        """Issue an agent token (``POST /admin/tokens``, 201). Returns the view and the token."""
        data = self._post_json(
            "/admin/tokens",
            {"account_id": account_id, "label": label, "expires_in_days": expires_in_days},
        )
        issued = self._model(IssuedToken, data)
        return issued.view, issued.token

    def revoke_agent_token(self, token_id: str, *, reason: str | None = None) -> AgentTokenView:
        """Revoke an agent token (``POST /admin/tokens/{id}/revoke``)."""
        data = self._post_json(f"/admin/tokens/{quote(token_id)}/revoke", {"reason": reason})
        return self._model(AgentTokenView, data)

    def list_module_roles(
        self,
        project: str | None = None,
        *,
        module: str | None = None,
        account_id: str | None = None,
    ) -> list[ModuleRoleGrantView]:
        """Explicit module role grants (``GET /admin/module-roles``).

        ``project`` is ``company`` or ``project:<id>``; each filter given narrows the list.
        """
        data = self._get_json(
            "/admin/module-roles", {"project": project, "module": module, "account_id": account_id}
        )
        return self._models(ModuleRoleGrantView, data)

    def may_grant_module_roles(self, project: str) -> bool:
        """Whether the caller may grant on ``project`` (``GET /admin/module-roles/can``)."""
        data = self._get_json("/admin/module-roles/can", {"project": project})
        return bool(data["may_grant"])

    def find_person(self, project: str, username: str) -> PersonRef:
        """One person by exact username or email (``GET /admin/people/find``); one fixed 404."""
        data = self._get_json("/admin/people/find", {"project": project, "username": username})
        return self._model(PersonRef, data)

    def effective_roles(self, account_id: str, project: str) -> list[EffectiveRoleView]:
        """What the account holds per loaded module on ``project``
        (``GET /admin/accounts/{id}/effective-roles``)."""
        data = self._get_json(
            f"/admin/accounts/{quote(account_id)}/effective-roles", {"project": project}
        )
        return self._models(EffectiveRoleView, data)

    def grant_module_role(
        self, account_id: str, project: str, module: str, role: str, reason: str
    ) -> ModuleRoleResult:
        """Grant a module role (``POST /admin/accounts/{id}/module-roles``, 201).

        The answer's ``changed`` is false when the account already held the role.
        """
        body = {"project": project, "module": module, "role": role, "reason": reason}
        data = self._post_json(f"/admin/accounts/{quote(account_id)}/module-roles", body)
        return self._model(ModuleRoleResult, data)

    def revoke_module_role(
        self, account_id: str, project: str, module: str, role: str, reason: str
    ) -> ModuleRoleResult:
        """Revoke a module role (``POST /admin/accounts/{id}/module-roles/revoke``);
        ``NoSuchGrantError`` when it is not held."""
        body = {"project": project, "module": module, "role": role, "reason": reason}
        data = self._post_json(f"/admin/accounts/{quote(account_id)}/module-roles/revoke", body)
        return self._model(ModuleRoleResult, data)
