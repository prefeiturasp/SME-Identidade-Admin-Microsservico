"""Serviço base para administração do Keycloak."""

import json
from collections.abc import Callable
from contextvars import ContextVar
from typing import NoReturn

from django.conf import settings
from keycloak import KeycloakAdmin, KeycloakOpenID
from keycloak.exceptions import (
    KeycloakDeleteError,
    KeycloakError,
    KeycloakGetError,
    KeycloakPostError,
    KeycloakPutError,
)

from apps.keycloak_admin.exceptions import (
    ErroAutenticacaoKeycloakError,
    ErroComunicacaoKeycloakError,
    ErroRequisicaoKeycloakError,
    OperacaoNaoPermitidaError,
    RecursoJaExisteError,
    RecursoNaoEncontradoError,
)

# Realm escolhido pelo cliente da API para a requisição em curso; quando
# vazio, as operações seguem no realm configurado.
realm_requisicao: ContextVar[str | None] = ContextVar(
    "realm_requisicao",
    default=None,
)


class KeycloakAdminService:
    """Centraliza a comunicação administrativa com o Keycloak.

    Responsabiliza-se por criar o cliente administrativo para o realm
    configurado e por centralizar a execução das operações da Admin API,
    traduzindo exceções da biblioteca python-keycloak para exceções do
    domínio da aplicação.
    """

    def __init__(
        self,
        realm: str | None = None,
        *,
        gerenciar_realms: bool = False,
    ) -> None:
        """Inicializa o serviço administrativo do Keycloak.

        Args:
            realm: Realm no qual as operações administrativas
                serão executadas.
            gerenciar_realms: Utiliza a conta M2M do master
                exclusivamente para o ciclo de vida dos realms.
        """
        self.gerenciar_realms = gerenciar_realms

        if gerenciar_realms:
            realm = "master"
        elif realm is None:
            realm = (
                realm_requisicao.get()
                or settings.KEYCLOAK_REALM
            )

        self.realm = realm
        self.cliente = self._criar_cliente()

    @staticmethod
    def authenticate_client(
        client_id: str,
        client_secret: str,
    ) -> dict | None:
        """Autentica um consumidor da API via client_credentials.

        Args:
            client_id: Identificador do client consumidor.
            client_secret: Credencial confidencial do client.

        Returns:
            Dicionário contendo os tokens emitidos pelo Keycloak
            ou None quando as credenciais forem rejeitadas.

        Raises:
            ErroAutenticacaoKeycloakError: Se o client não estiver
                autorizado a utilizar a autenticação M2M.
            ErroComunicacaoKeycloakError: Se ocorrer uma falha
                na comunicação com o Keycloak.
        """
        try:
            keycloak_openid = KeycloakOpenID(
                server_url=settings.KEYCLOAK_URL_SERVIDOR,
                realm_name=settings.KEYCLOAK_REALM,
                client_id=client_id,
                client_secret_key=client_secret,
            )

            return keycloak_openid.token(
                grant_type="client_credentials",
            )

        except KeycloakError as exc:
            try:
                erro = json.loads(exc.response_body or b"{}")
            except (ValueError, TypeError):
                erro = {}

            codigo = erro.get("error") if isinstance(erro, dict) else None

            if codigo == "unauthorized_client":
                raise ErroAutenticacaoKeycloakError(
                    "Client não autorizado para autenticação via "
                    "Service Account (M2M)."
                ) from exc

            if codigo == "invalid_client" or exc.response_code in {401, 403}:
                return None

            raise ErroComunicacaoKeycloakError(
                "Serviço de autenticação indisponível."
            ) from exc

    def _criar_cliente(self) -> KeycloakAdmin:
        """Cria o cliente administrativo autenticado via Service Account.

        Utiliza as credenciais locais para operações no realm padrão
        e as credenciais do master para gerenciamento de realms ou
        operações delegadas nos demais realms.

        Returns:
            Instância de KeycloakAdmin autenticada via
            client_credentials.
        """
        if (
            self.realm == settings.KEYCLOAK_REALM
            and self.realm != "master"
        ):
            client_id = settings.KEYCLOAK_ADMIN_CLIENT_ID
            client_secret = settings.KEYCLOAK_ADMIN_CLIENT_SECRET
            realm_autenticacao = settings.KEYCLOAK_REALM
        else:
            client_id = settings.KEYCLOAK_REALM_CREATOR_CLIENT_ID
            client_secret = settings.KEYCLOAK_REALM_CREATOR_CLIENT_SECRET
            realm_autenticacao = "master"

        return KeycloakAdmin(
            server_url=settings.KEYCLOAK_URL_SERVIDOR,
            client_id=client_id,
            client_secret_key=client_secret,
            grant_type="client_credentials",
            realm_name=self.realm,
            user_realm_name=realm_autenticacao,
            verify=settings.KEYCLOAK_VERIFICAR_SSL,
        )

    def executar[
        **P, T
    ](self, operacao: Callable[P, T], *args: P.args, **kwargs: P.kwargs,) -> T:
        """Executa uma operação administrativa do Keycloak.

        Este método centraliza a execução das operações realizadas por
        meio do cliente ``KeycloakAdmin``. Exceções HTTP geradas pelo
        python-keycloak são encaminhadas para ``_traduzir_excecao()``,
        que as converte para exceções específicas do domínio da aplicação.

        Args:
            operacao: Função ou método do cliente administrativo que
                será executado.
            *args: Argumentos posicionais necessários para a operação.
            **kwargs: Argumentos nomeados necessários para a operação.

        Returns:
            Resultado retornado pela operação executada.

        Raises:
            ErroAutenticacaoKeycloakError: Quando o Keycloak retorna HTTP
                401, indicando falha de autenticação.
            OperacaoNaoPermitidaError: Quando o Keycloak retorna HTTP 403,
                indicando que a operação não é permitida.
            RecursoNaoEncontradoError: Quando o Keycloak retorna HTTP 404,
                indicando que o recurso solicitado não existe.
            RecursoJaExisteError: Quando o Keycloak retorna HTTP 409,
                indicando conflito com um recurso existente.
            ErroRequisicaoKeycloakError: Quando o Keycloak retorna HTTP 400
                ou 422, indicando uma requisição inválida.
            ErroComunicacaoKeycloakError: Quando ocorre outro erro HTTP
                durante a comunicação com o Keycloak.
        """
        try:
            return operacao(*args, **kwargs)
        except (
            KeycloakGetError,
            KeycloakPostError,
            KeycloakPutError,
            KeycloakDeleteError,
        ) as exc:
            self._traduzir_excecao(exc)

    @staticmethod
    def _traduzir_excecao(exc: Exception) -> NoReturn:
        """Trata uma exceção do python-keycloak para o domínio.

        A conversão utiliza o código HTTP armazenado em ``response_code``
        pela biblioteca python-keycloak. A exceção original é preservada
        como causa da exceção de domínio para facilitar diagnóstico e
        rastreamento do erro.

        Args:
            exc: Exceção HTTP gerada pela biblioteca python-keycloak.

        Raises:
            ErroAutenticacaoKeycloakError: Para HTTP 401.
            OperacaoNaoPermitidaError: Para HTTP 403.
            RecursoNaoEncontradoError: Para HTTP 404.
            RecursoJaExisteError: Para HTTP 409.
            ErroRequisicaoKeycloakError: Para HTTP 400 ou 422.
            ErroComunicacaoKeycloakError: Para outros códigos HTTP.
        """
        status_code = getattr(exc, "response_code", None)

        if status_code == 401:
            raise ErroAutenticacaoKeycloakError(
                "Falha na autenticação com o Keycloak."
            ) from exc

        if status_code == 403:
            raise OperacaoNaoPermitidaError(
                "Operação não permitida pelo Keycloak."
            ) from exc

        if status_code == 404:
            raise RecursoNaoEncontradoError(
                "Recurso não encontrado no Keycloak."
            ) from exc

        if status_code == 409:
            raise RecursoJaExisteError(
                "Recurso já existe no Keycloak."
            ) from exc

        if status_code in {400, 422}:
            raise ErroRequisicaoKeycloakError(
                "Requisição inválida para o Keycloak."
            ) from exc

        raise ErroComunicacaoKeycloakError(
            "Erro ao executar operação no Keycloak."
        ) from exc
