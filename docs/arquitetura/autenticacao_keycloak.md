# Autenticação no Keycloak

## Objetivo

O **SME-Identidade-Admin-Microsserviço** utiliza Service Accounts para
executar operações administrativas por meio da Admin API do Keycloak.
A autenticação utiliza o fluxo OAuth 2.0 `client_credentials`, com
credenciais dedicadas ao microsserviço.

A autenticação do consumidor da API é independente da autenticação
administrativa. As credenciais administrativas são utilizadas somente
pelo backend.

---

## Clients administrativos

| Client (nomenclatura de referência) | Realm de autenticação | Responsabilidade |
| ---------------------------------- | --------------------- | ---------------- |
| `identidade-admin` | Realm padrão (`COTIC`) | Administração de usuários, clients, roles, grupos e sessões no realm padrão. |
| `identidade-admin-master` | `master` | Consulta, criação e atualização de realms; administração de recursos internos de outros realms quando autorizada. |

Os identificadores dos clients são definidos por ambiente. Ambos são
clients confidenciais do tipo OpenID Connect, com a seguinte configuração:

| Configuração | Valor |
| ------------ | ----- |
| Client authentication | ON |
| Service accounts roles | ON |
| Standard flow | OFF |
| Direct access grants | OFF |
| Implicit flow | OFF |
| Authorization | OFF |

---

## Configuração

| Variável de ambiente | Descrição |
| -------------------- | --------- |
| `KEYCLOAK_URL_SERVIDOR` | URL base do servidor Keycloak. |
| `KEYCLOAK_REALM` | Realm padrão de trabalho e de autenticação dos consumidores. |
| `KEYCLOAK_VERIFICAR_SSL` | Define a verificação do certificado TLS nas conexões administrativas. |
| `KEYCLOAK_ADMIN_CLIENT_ID` | Identificador do client administrativo local. |
| `KEYCLOAK_ADMIN_CLIENT_SECRET` | Secret do client administrativo local. |
| `KEYCLOAK_REALM_CREATOR_CLIENT_ID` | Identificador do client administrativo no master. |
| `KEYCLOAK_REALM_CREATOR_CLIENT_SECRET` | Secret do client administrativo no master. |

As credenciais confidenciais são mantidas na configuração segura do
ambiente, sem exposição aos consumidores da API ou aos logs da aplicação.
A verificação TLS deve permanecer habilitada nos ambientes de produção.

---

## Fluxo de autenticação administrativa

A classe `KeycloakAdminService`, definida em
`apps/keycloak_admin/admin_kc.py`, centraliza a seleção das credenciais,
a inicialização do `KeycloakAdmin` e a execução das operações administrativas.

A biblioteca `python-keycloak` solicita o token ao endpoint
`/realms/{realm_autenticacao}/protocol/openid-connect/token` e utiliza o
token administrativo nas requisições à Admin API.

### Seleção do realm

O realm de autenticação identifica o emissor do token (`user_realm_name`),
enquanto o realm de destino (`realm_name`) identifica o contexto das
operações administrativas.

| Operação | Realm de autenticação | Contexto administrativo |
| -------- | --------------------- | ----------------------- |
| Recursos internos do realm padrão | `KEYCLOAK_REALM` | `KEYCLOAK_REALM` |
| Recursos internos de outro realm autorizado | `master` | Realm informado na requisição |
| Gestão de realms (`RealmService`) | `master` | `master`; o realm gerenciado é indicado na operação |

O header `X-Realm` seleciona o realm de trabalho dos recursos internos.
Na ausência do header, utiliza-se `KEYCLOAK_REALM`. A autenticação do
consumidor ocorre antes dessa seleção e permanece no realm padrão.
O `RealmService` utiliza `KeycloakAdminService(gerenciar_realms=True)`
independentemente do header informado.

---

## Permissões administrativas

### Admin M2M

As roles são atribuídas à Service Account no client interno
`realm-management` do realm padrão.

| Role | Responsabilidade |
| ---- | ---------------- |
| `manage-users` | Consulta e gerenciamento de usuários, grupos, credenciais e sessões. |
| `manage-clients` | Consulta e gerenciamento de clients, secrets e client roles. |
| `manage-realm` | Consulta e gerenciamento de realm roles. |

### Admin Master M2M

As permissões do master são delegadas por realm. A role `create-realm`
pertence ao próprio master; as demais roles pertencem ao client
administrativo `<realm>-realm` existente no master.

| Processo | Método do Keycloak | Origem | Role necessária |
| -------- | ------------------ | ------ | --------------- |
| Criação de realm | `create_realm` | Realm roles do `master` | `create-realm` |
| Listagem e consulta de realms | `get_realms`, `get_realm` | `<realm>-realm` | `view-realm` ou `manage-realm` |
| Atualização, ativação e desativação de realm | `update_realm` | `<realm>-realm` | `manage-realm` |
| Administração de recursos internos de outros realms | Métodos dos serviços correspondentes | `<realm>-realm` | Roles correspondentes às operações autorizadas, conforme a tabela anterior |

A consulta de realms retorna somente os realms acessíveis à Service
Account. A permissão `COTIC-realm/manage-realm`, por exemplo, não concede
acesso automático aos demais realms existentes. O `create-realm` permite
criar realms e o Keycloak atribui ao criador permissões sobre os realms
criados; a disponibilidade dessas roles no token depende também dos
escopos configurados.