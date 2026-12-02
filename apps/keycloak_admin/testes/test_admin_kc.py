"""Testes do serviço base de administração do Keycloak."""

from unittest.mock import Mock, patch

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from keycloak.exceptions import (
    KeycloakAuthenticationError,
    KeycloakDeleteError,
    KeycloakGetError,
    KeycloakPostError,
    KeycloakPutError,
)

from apps.keycloak_admin.admin_kc import (
    KeycloakAdminService,
    realm_requisicao,
)
from apps.keycloak_admin.exceptions import (
    ErroAutenticacaoKeycloakError,
    ErroComunicacaoKeycloakError,
    ErroRequisicaoKeycloakError,
    OperacaoNaoPermitidaError,
    RecursoJaExisteError,
    RecursoNaoEncontradoError,
)


@override_settings(
    KEYCLOAK_REALM="COTIC",
    KEYCLOAK_ADMIN_CLIENT_ID="admin-m2m-teste",
    KEYCLOAK_ADMIN_CLIENT_SECRET="secret-local-teste",
    KEYCLOAK_REALM_CREATOR_CLIENT_ID="admin-master-m2m-teste",
    KEYCLOAK_REALM_CREATOR_CLIENT_SECRET="secret-master-teste",
)
class KeycloakAdminServiceTestCase(SimpleTestCase):
    """Testa o serviço base de administração do Keycloak."""

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_inicializa_com_realm_informado(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve autenticar no master para um realm alternativo."""
        realm = "CASARAO"

        service = KeycloakAdminService(realm=realm)

        self.assertEqual(service.realm, realm)

        mock_keycloak_admin.assert_called_once_with(
            server_url=settings.KEYCLOAK_URL_SERVIDOR,
            client_id=settings.KEYCLOAK_REALM_CREATOR_CLIENT_ID,
            client_secret_key=settings.KEYCLOAK_REALM_CREATOR_CLIENT_SECRET,
            grant_type="client_credentials",
            realm_name=realm,
            user_realm_name="master",
            verify=settings.KEYCLOAK_VERIFICAR_SSL,
        )

        self.assertIs(
            service.cliente,
            mock_keycloak_admin.return_value,
        )

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_inicializa_com_realm_padrao(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve utilizar a Service Account do realm padrão."""
        service = KeycloakAdminService()

        self.assertEqual(service.realm, settings.KEYCLOAK_REALM)

        mock_keycloak_admin.assert_called_once_with(
            server_url=settings.KEYCLOAK_URL_SERVIDOR,
            client_id=settings.KEYCLOAK_ADMIN_CLIENT_ID,
            client_secret_key=settings.KEYCLOAK_ADMIN_CLIENT_SECRET,
            grant_type="client_credentials",
            realm_name=settings.KEYCLOAK_REALM,
            user_realm_name=settings.KEYCLOAK_REALM,
            verify=settings.KEYCLOAK_VERIFICAR_SSL,
        )

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_inicializa_com_realm_da_requisicao(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve usar o realm escolhido para a requisição em curso."""
        token = realm_requisicao.set("sme-apps")
        try:
            service = KeycloakAdminService()
            explicito = KeycloakAdminService(realm="CASARAO")
        finally:
            realm_requisicao.reset(token)

        self.assertEqual(service.realm, "sme-apps")
        self.assertEqual(explicito.realm, "CASARAO")

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_criar_cliente_retorna_cliente_keycloak(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve retornar a instância criada do cliente Keycloak."""
        service = KeycloakAdminService.__new__(KeycloakAdminService)
        service.realm = "CASARAO"

        cliente = service._criar_cliente()

        self.assertIs(cliente, mock_keycloak_admin.return_value)

    @patch("apps.keycloak_admin.admin_kc.KeycloakOpenID")
    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_authenticate_client_retorna_token(
        self,
        mock_keycloak_admin: Mock,
        mock_keycloak_openid: Mock,
    ) -> None:
        """Deve retornar o token obtido com credenciais de cliente."""
        token = {"access_token": "token"}
        mock_keycloak_openid.return_value.token.return_value = token

        resultado = KeycloakAdminService.authenticate_client(
            "client-id",
            "secret",
        )

        self.assertEqual(resultado, token)
        mock_keycloak_openid.assert_called_once_with(
            server_url=settings.KEYCLOAK_URL_SERVIDOR,
            realm_name=settings.KEYCLOAK_REALM,
            client_id="client-id",
            client_secret_key="secret",
        )
        mock_keycloak_openid.return_value.token.assert_called_once_with(
            grant_type="client_credentials",
        )
        mock_keycloak_admin.assert_not_called()

    @patch("apps.keycloak_admin.admin_kc.KeycloakOpenID")
    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_authenticate_client_usa_realm_configurado(
        self,
        mock_keycloak_admin: Mock,
        mock_keycloak_openid: Mock,
    ) -> None:
        """Deve validar o client no realm configurado, não no de trabalho."""
        token = realm_requisicao.set("sme-apps")

        try:
            KeycloakAdminService.authenticate_client(
                "client-id",
                "secret",
            )
        finally:
            realm_requisicao.reset(token)

        self.assertEqual(
            mock_keycloak_openid.call_args.kwargs["realm_name"],
            settings.KEYCLOAK_REALM,
        )
        mock_keycloak_admin.assert_not_called()

    @patch("apps.keycloak_admin.admin_kc.KeycloakOpenID")
    def test_authenticate_client_retorna_none_em_erro(
        self,
        mock_keycloak_openid: Mock,
    ) -> None:
        """Deve retornar None quando as credenciais forem inválidas."""
        mock_keycloak_openid.return_value.token.side_effect = (
            KeycloakAuthenticationError(
                response_code=401,
                response_body=b'{"error": "invalid_client"}',
            )
        )

        resultado = KeycloakAdminService.authenticate_client(
            "client-id", "secret"
        )

        self.assertIsNone(resultado)

    @patch("apps.keycloak_admin.admin_kc.KeycloakOpenID")
    def test_authenticate_client_nao_autorizado_m2m(
        self,
        mock_keycloak_openid: Mock,
    ) -> None:
        """Deve lançar erro quando o client não estiver autorizado via M2M."""
        mock_keycloak_openid.return_value.token.side_effect = (
            KeycloakAuthenticationError(
                response_code=401,
                response_body=b'{"error": "unauthorized_client"}',
            )
        )

        with self.assertRaisesRegex(
            ErroAutenticacaoKeycloakError,
            "Client não autorizado para autenticação via",
        ):
            KeycloakAdminService.authenticate_client(
                "client-id", "secret"
            )

    @patch("apps.keycloak_admin.admin_kc.KeycloakOpenID")
    def test_authenticate_client_servico_indisponivel(
        self,
        mock_keycloak_openid: Mock,
    ) -> None:
        """Deve lançar erro quando o Keycloak estiver indisponível."""
        mock_keycloak_openid.return_value.token.side_effect = (
            KeycloakPostError(
                response_code=503,
            )
        )

        with self.assertRaises(ErroComunicacaoKeycloakError):
            KeycloakAdminService.authenticate_client(
                "client-id", "secret"
            )

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_executar_retorna_resultado_da_operacao(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve retornar o resultado produzido pela operação."""
        service = KeycloakAdminService()
        operacao = Mock(return_value={"id": "123"})

        resultado = service.executar(
            operacao,
            "argumento",
            parametro="valor",
        )

        self.assertEqual(resultado, {"id": "123"})
        operacao.assert_called_once_with(
            "argumento",
            parametro="valor",
        )

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_executar_traduz_erro_401(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve traduzir HTTP 401 para erro de autenticação."""
        service = KeycloakAdminService()
        operacao = Mock(
            side_effect=KeycloakGetError(response_code=401),
        )

        with self.assertRaises(ErroAutenticacaoKeycloakError):
            service.executar(operacao)

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_executar_traduz_erro_403(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve traduzir HTTP 403 para operação não permitida."""
        service = KeycloakAdminService()
        operacao = Mock(
            side_effect=KeycloakPostError(response_code=403),
        )

        with self.assertRaises(OperacaoNaoPermitidaError):
            service.executar(operacao)

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_executar_traduz_erro_404(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve traduzir HTTP 404 para recurso não encontrado."""
        service = KeycloakAdminService()
        operacao = Mock(
            side_effect=KeycloakGetError(response_code=404),
        )

        with self.assertRaises(RecursoNaoEncontradoError):
            service.executar(operacao)

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_executar_traduz_erro_409(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve traduzir HTTP 409 para recurso já existente."""
        service = KeycloakAdminService()
        operacao = Mock(
            side_effect=KeycloakPostError(response_code=409),
        )

        with self.assertRaises(RecursoJaExisteError):
            service.executar(operacao)

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_executar_traduz_erro_400(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve traduzir HTTP 400 para erro de requisição."""
        service = KeycloakAdminService()
        operacao = Mock(
            side_effect=KeycloakPutError(response_code=400),
        )

        with self.assertRaises(ErroRequisicaoKeycloakError):
            service.executar(operacao)

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_executar_traduz_erro_422(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve traduzir HTTP 422 para erro de requisição."""
        service = KeycloakAdminService()
        operacao = Mock(
            side_effect=KeycloakPutError(response_code=422),
        )

        with self.assertRaises(ErroRequisicaoKeycloakError):
            service.executar(operacao)

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_executar_traduz_erro_nao_mapeado(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve traduzir códigos HTTP não mapeados para erro de comunicação."""
        service = KeycloakAdminService()
        operacao = Mock(
            side_effect=KeycloakDeleteError(response_code=500),
        )

        with self.assertRaises(ErroComunicacaoKeycloakError):
            service.executar(operacao)

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_traduzir_excecao_preserva_causa_original(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve preservar a exceção original como causa do erro de domínio."""
        service = KeycloakAdminService()
        excecao_original = KeycloakGetError(response_code=401)

        with self.assertRaises(ErroAutenticacaoKeycloakError) as contexto:
            service.executar(Mock(side_effect=excecao_original))

        self.assertIs(contexto.exception.__cause__, excecao_original)

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_inicializa_para_gerenciar_realms(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve utilizar o client master para gerenciamento de realms."""
        service = KeycloakAdminService(gerenciar_realms=True)

        self.assertEqual(service.realm, "master")

        mock_keycloak_admin.assert_called_once_with(
            server_url=settings.KEYCLOAK_URL_SERVIDOR,
            client_id=settings.KEYCLOAK_REALM_CREATOR_CLIENT_ID,
            client_secret_key=settings.KEYCLOAK_REALM_CREATOR_CLIENT_SECRET,
            grant_type="client_credentials",
            realm_name="master",
            user_realm_name="master",
            verify=settings.KEYCLOAK_VERIFICAR_SSL,
        )

    @patch("apps.keycloak_admin.admin_kc.KeycloakAdmin")
    def test_gerenciar_realms_independe_do_realm_da_requisicao(
        self,
        mock_keycloak_admin: Mock,
    ) -> None:
        """Deve manter o contexto master na gestão de realms."""
        token = realm_requisicao.set("CASARAO")

        try:
            service = KeycloakAdminService(gerenciar_realms=True)
        finally:
            realm_requisicao.reset(token)

        self.assertEqual(service.realm, "master")
        self.assertEqual(
            mock_keycloak_admin.call_args.kwargs["user_realm_name"],
            "master",
        )

    @patch("apps.keycloak_admin.admin_kc.KeycloakOpenID")
    def test_authenticate_client_resposta_invalida(
        self,
        mock_keycloak_openid: Mock,
    ) -> None:
        """Deve tratar respostas de erro sem um JSON válido."""
        mock_keycloak_openid.return_value.token.side_effect = (
            KeycloakPostError(
                response_code=503,
                response_body=b"Service Unavailable",
            )
        )

        with self.assertRaises(ErroComunicacaoKeycloakError):
            KeycloakAdminService.authenticate_client(
                "client-id",
                "secret",
            )
