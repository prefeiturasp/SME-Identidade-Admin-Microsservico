"""Testes dos serviços administrativos de clientes."""

from unittest.mock import Mock, call

from django.test import SimpleTestCase

from apps.keycloak_admin.clientes.services import ClientService


class ClientServiceTest(SimpleTestCase):
    """Testes do serviço de administração de clients."""

    def setUp(self) -> None:
        """Prepara o mock do serviço administrativo do Keycloak."""
        self.admin = Mock()
        self.service = ClientService(admin=self.admin)

    def test_criar_client(self) -> None:
        """Deve criar um client e retornar seu ID."""
        self.admin.executar.return_value = "client-uuid"

        resultado = self.service.criar(
            client_id="Sistema Teste",
            nome="Sistema Teste",
            descricao="Descrição do sistema",
        )

        self.assertEqual(resultado, "client-uuid")
        self.admin.executar.assert_called_once()

        chamada = self.admin.executar.call_args
        payload = chamada.kwargs["payload"]

        self.assertEqual(
            payload["clientId"],
            "sistema-teste",
        )
        self.assertEqual(
            payload["name"],
            "Sistema Teste",
        )
        self.assertEqual(
            payload["description"],
            "Descrição do sistema",
        )
        self.assertTrue(payload["enabled"])
        self.assertFalse(payload["publicClient"])
        self.assertIs(payload["serviceAccountsEnabled"], True)
        self.assertTrue(payload["standardFlowEnabled"])
        self.assertFalse(payload["directAccessGrantsEnabled"])
        self.assertEqual(
            payload["protocol"],
            "openid-connect",
        )

    def test_criar_client_com_dados_opcionais(self) -> None:
        """Deve utilizar os dados opcionais informados."""
        self.admin.executar.return_value = "client-uuid"

        self.service.criar(
            client_id="Sistema Teste",
            nome="Sistema Teste",
            descricao="Descrição",
            habilitado=False,
            client_publico=True,
            protocolo="openid-connect",
            redirect_uris=[
                "https://sistema-teste.example.com/callback",
            ],
            web_origins=[
                "https://sistema-teste.example.com",
            ],
            atributos={
                "tipo": "interno",
            },
            conta_servico=True,
        )

        payload = self.admin.executar.call_args.kwargs["payload"]

        self.assertFalse(payload["enabled"])
        self.assertTrue(payload["publicClient"])
        self.assertIs(payload["serviceAccountsEnabled"], False)
        self.assertEqual(
            payload["redirectUris"],
            [
                "https://sistema-teste.example.com/callback",
            ],
        )
        self.assertEqual(
            payload["webOrigins"],
            [
                "https://sistema-teste.example.com",
            ],
        )
        self.assertEqual(
            payload["attributes"],
            {
                "tipo": "interno",
            },
        )

    def test_criar_client_normaliza_client_id(self) -> None:
        """Deve normalizar o client_id antes da criação."""
        self.admin.executar.return_value = "client-uuid"

        self.service.criar(
            client_id="Sistema Teste Ágil",
        )

        payload = self.admin.executar.call_args.kwargs["payload"]

        self.assertEqual(
            payload["clientId"],
            "sistema-teste-agil",
        )

    def test_criar_client_sem_conta_servico(self) -> None:
        """Deve respeitar a desativação da conta de serviço."""
        for client_publico in (False, True):
            with self.subTest(client_publico=client_publico):
                self.admin.executar.reset_mock()
                self.admin.executar.return_value = "client-uuid"

                self.service.criar(
                    client_id="sistema-teste",
                    client_publico=client_publico,
                    conta_servico=False,
                )

                self.admin.executar.assert_called_once()
                payload = self.admin.executar.call_args.kwargs["payload"]

                self.assertIs(payload["publicClient"], client_publico)
                self.assertIs(payload["serviceAccountsEnabled"], False)

    def test_consultar_client_por_uuid(self) -> None:
        """Deve consultar um client específico pelo UUID."""
        self.admin.executar.return_value = {
            "id": "client-uuid",
            "clientId": "sistema-teste",
            "name": "Sistema Teste",
            "enabled": True,
            "publicClient": False,
            "serviceAccountsEnabled": True,
            "protocol": "openid-connect",
            "redirectUris": [],
            "webOrigins": [],
            "attributes": {},
        }

        resultado = self.service.consultar(
            client_uuid="client-uuid",
        )

        self.assertEqual(
            resultado,
            [
                {
                    "id": "client-uuid",
                    "client_id": "sistema-teste",
                    "nome": "Sistema Teste",
                    "habilitado": True,
                    "client_publico": False,
                    "conta_servico": True,
                    "protocolo": "openid-connect",
                    "redirect_uris": [],
                    "web_origins": [],
                    "atributos": {},
                }
            ],
        )

        self.admin.executar.assert_called_once_with(
            self.admin.cliente.get_client,
            client_id="client-uuid",
        )

    def test_consultar_todos_os_clients(self) -> None:
        """Deve consultar todos os clients quando não houver UUID."""
        self.admin.executar.return_value = [
            {
                "id": "client-uuid-1",
                "clientId": "sistema-teste-1",
                "name": "Sistema Teste 1",
                "enabled": True,
                "serviceAccountsEnabled": True,
            },
            {
                "id": "client-uuid-2",
                "clientId": "sistema-teste-2",
                "name": "Sistema Teste 2",
                "enabled": False,
            },
        ]

        resultado = self.service.consultar()

        self.assertEqual(len(resultado), 2)

        self.assertEqual(
            resultado[0]["id"],
            "client-uuid-1",
        )
        self.assertEqual(
            resultado[0]["client_id"],
            "sistema-teste-1",
        )
        self.assertIs(resultado[0]["conta_servico"], True)
        self.assertEqual(
            resultado[1]["id"],
            "client-uuid-2",
        )
        self.assertFalse(
            resultado[1]["habilitado"],
        )
        self.assertIs(resultado[1]["conta_servico"], False)

        self.admin.executar.assert_called_once_with(
            self.admin.cliente.get_clients,
        )

    def test_atualizar_client(self) -> None:
        """Deve atualizar somente os campos informados."""
        self.service.atualizar(
            client_uuid="client-uuid",
            nome="Sistema Teste Atualizado",
            habilitado=False,
        )

        self.admin.executar.assert_called_once_with(
            self.admin.cliente.update_client,
            client_id="client-uuid",
            payload={
                "name": "Sistema Teste Atualizado",
                "enabled": False,
            },
        )

    def test_atualizar_client_sem_dados_nao_executa_operacao(self) -> None:
        """Não deve chamar o Keycloak quando não houver alterações."""
        self.service.atualizar(
            client_uuid="client-uuid",
        )

        self.admin.executar.assert_not_called()

    def test_normalizar_client(self) -> None:
        """Deve normalizar os dados retornados pelo Keycloak."""
        client = {
            "id": "client-uuid",
            "clientId": "sistema-teste",
            "name": "Sistema Teste",
            "enabled": True,
            "publicClient": False,
            "serviceAccountsEnabled": False,
            "protocol": "openid-connect",
            "redirectUris": [
                "https://sistema-teste.example.com/callback",
            ],
            "webOrigins": [
                "https://sistema-teste.example.com",
            ],
            "attributes": {
                "tipo": "interno",
            },
        }

        resultado = self.service._normalizar_client(client)

        self.assertEqual(
            resultado,
            {
                "id": "client-uuid",
                "client_id": "sistema-teste",
                "nome": "Sistema Teste",
                "habilitado": True,
                "client_publico": False,
                "conta_servico": False,
                "protocolo": "openid-connect",
                "redirect_uris": [
                    "https://sistema-teste.example.com/callback",
                ],
                "web_origins": [
                    "https://sistema-teste.example.com",
                ],
                "atributos": {
                    "tipo": "interno",
                },
            },
        )

    def test_slugificar_client_id(self) -> None:
        """Deve gerar um identificador no formato slug."""
        resultado = ClientService._slugificar_client_id(
            "Sistema Teste Ágil",
        )

        self.assertEqual(
            resultado,
            "sistema-teste-agil",
        )

    def test_slugificar_client_id_sem_nome(self) -> None:
        """Deve utilizar valor padrão quando o nome estiver vazio."""
        resultado = ClientService._slugificar_client_id("")

        self.assertEqual(
            resultado,
            "sistema-sem-nome",
        )

    def test_atualizar_client_com_todos_os_campos(self) -> None:
        """Deve atualizar todos os campos opcionais informados."""
        self.service.atualizar(
            client_uuid="client-uuid",
            nome="Sistema Teste",
            descricao="Descrição atualizada",
            habilitado=False,
            client_publico=True,
            protocolo="openid-connect",
            redirect_uris=[
                "https://sistema-teste.example.com/callback",
            ],
            web_origins=[
                "https://sistema-teste.example.com",
            ],
            atributos={
                "tipo": "interno",
            },
            conta_servico=True,
        )

        self.admin.executar.assert_called_once_with(
            self.admin.cliente.update_client,
            client_id="client-uuid",
            payload={
                "name": "Sistema Teste",
                "description": "Descrição atualizada",
                "enabled": False,
                "publicClient": True,
                "serviceAccountsEnabled": False,
                "protocol": "openid-connect",
                "redirectUris": [
                    "https://sistema-teste.example.com/callback",
                ],
                "webOrigins": [
                    "https://sistema-teste.example.com",
                ],
                "attributes": {
                    "tipo": "interno",
                },
            },
        )

    def test_atualizar_conta_servico_sem_consulta(self) -> None:
        """Deve atualizar a conta sem consulta quando possível."""
        cenarios = (
            (
                {"client_publico": True},
                {"publicClient": True, "serviceAccountsEnabled": False},
            ),
            (
                {"conta_servico": False},
                {"serviceAccountsEnabled": False},
            ),
            (
                {"client_publico": False, "conta_servico": True},
                {"publicClient": False, "serviceAccountsEnabled": True},
            ),
            (
                {"client_publico": False, "conta_servico": False},
                {"publicClient": False, "serviceAccountsEnabled": False},
            ),
            (
                {"client_publico": False},
                {"publicClient": False},
            ),
        )

        for dados, payload in cenarios:
            with self.subTest(dados=dados):
                self.admin.executar.reset_mock()

                self.service.atualizar(
                    client_uuid="client-uuid",
                    **dados,
                )

                self.admin.executar.assert_called_once_with(
                    self.admin.cliente.update_client,
                    client_id="client-uuid",
                    payload=payload,
                )

    def test_atualizar_conta_servico_consulta_client(self) -> None:
        """Deve respeitar o tipo atual ao habilitar a conta."""
        cenarios = (
            ({"publicClient": False}, True),
            ({"publicClient": True}, False),
            ({}, False),
        )

        for client_atual, esperado in cenarios:
            with self.subTest(client_atual=client_atual):
                self.admin.executar.reset_mock()
                self.admin.executar.side_effect = [
                    client_atual,
                    None,
                ]

                self.service.atualizar(
                    client_uuid="client-uuid",
                    conta_servico=True,
                )

                self.assertEqual(
                    self.admin.executar.call_args_list,
                    [
                        call(
                            self.admin.cliente.get_client,
                            client_id="client-uuid",
                        ),
                        call(
                            self.admin.cliente.update_client,
                            client_id="client-uuid",
                            payload={
                                "serviceAccountsEnabled": esperado,
                            },
                        ),
                    ],
                )

    def test_rotacionar_secret(self) -> None:
        """Deve rotacionar a secret e retornar o novo valor."""
        self.admin.executar.return_value = {
            "value": "nova-secret",
        }

        resultado = self.service.rotacionar_secret(
            client_uuid="client-uuid",
        )

        self.assertEqual(
            resultado,
            "nova-secret",
        )

        self.admin.executar.assert_called_once_with(
            self.admin.cliente.generate_client_secrets,
            client_id="client-uuid",
        )

    def test_rotacionar_secret_sem_valor_retornado(self) -> None:
        """Deve gerar erro quando o Keycloak não retornar a secret."""
        self.admin.executar.return_value = {}

        with self.assertRaisesRegex(
            RuntimeError,
            "O Keycloak não retornou a nova secret do client.",
        ):
            self.service.rotacionar_secret(
                client_uuid="client-uuid",
            )

        self.admin.executar.assert_called_once_with(
            self.admin.cliente.generate_client_secrets,
            client_id="client-uuid",
        )
