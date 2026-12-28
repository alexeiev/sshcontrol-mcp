# Usuários conectados em hosts Linux

Autor: [@alexeiev](https://github.com/alexeiev)
Requisitos: sh, who e awk disponíveis no PATH do usuário SSH.

Conta os nomes distintos retornados por `who` em cada host. Um usuário com várias sessões conta uma única vez. Para instalar, adapte o vínculo fictício e salve-o como `mcp_roles/linux-users.yaml` no perfil escolhido.

## Histórico

### 0.1.0

- Adiciona a contagem de usuários distintos com sessões registradas por `who`.

## Amostra

```text
2
```
