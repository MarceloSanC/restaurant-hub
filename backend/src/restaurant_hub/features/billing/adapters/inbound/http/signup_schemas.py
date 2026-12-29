"""Schemas do cadastro público (Stage 13.5). Campo desconhecido é 422, como no resto de billing."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class SignupRequest(BaseModel):
    """O formulário. `accepted_terms_version` é a versão que a tela mostrou."""

    model_config = ConfigDict(extra="forbid")

    restaurant_name: str
    owner_name: str
    email: str
    accepted_terms_version: str


class ConfirmSignupRequest(BaseModel):
    """O valor que veio no link do e-mail."""

    model_config = ConfigDict(extra="forbid")

    token: SecretStr


class ConfirmSignupResponse(BaseModel):
    """O link em que o dono define a senha, a mesma tela do convite.

    A marca `x-credential` tira a resposta de todo cache (issue #61).
    """

    setup_link: Annotated[str, Field(json_schema_extra={"x-credential": True})]


class SignupAvailabilityResponse(BaseModel):
    """Se o cadastro está aberto. `terms_version` é a que `POST /signups` aceita, ou `null`."""

    is_open: bool
    terms_version: str | None
