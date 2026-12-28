# Saúde dos hosts Linux

Autor: [@alexeiev](https://github.com/alexeiev)

Requisitos: uptime no PATH do usuário SSH em cada host Linux.

Executa `uptime` uma vez por host e retorna o tempo de atividade e a carga média de 1, 5 e 15 minutos. O utilitário precisa estar disponível no `PATH` do usuário SSH. Basta permissão para executar a consulta. O comando de coleta apenas lê dados do sistema.

## Vínculo local

Exemplo para `mcp_roles/linux-fleet.yaml` no perfil escolhido. A seleção inclui os hosts cadastrados com **ambas** as tags.

```yaml
access: read_only
tags: [linux, lab]
```

## Histórico

### 1.0.0

- Primeira publicação. Consulta tempo de atividade e carga média em hosts Linux com `uptime`.
- Inclui uma role de leitura com seleção por tags e uma amostra de saída para validação offline.

## Amostra

```text
 14:02:11 up 63 days,  4:27,  0 users,  load average: 0.12, 0.09, 0.08
```
