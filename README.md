# Catálogo público de actions do sshControl

<!-- catalog-table:start -->

| Action | Autor | Efeito | O que coleta |
| --- | --- | --- | --- |
| [`linux.health`](catalog/linux.health/README.md) | [@alexeiev](https://github.com/alexeiev) | Leitura | Tempo de atividade e carga média em hosts Linux. |
| [`openshift.node_usage`](catalog/openshift.node_usage/README.md) | [@alexeiev](https://github.com/alexeiev) | Leitura | CPU dos nós do OpenShift, com destaque acima de um limite ajustável. |

<!-- catalog-table:end -->

## Consultar e instalar

Use um [sshControl](https://github.com/alexeiev/sshControl) com suporte ao catálogo.

```bash
sc ai catalog list
sc ai catalog show linux.health
sc ai catalog install linux.health
```

`SCCONFIG` seleciona o diretório do perfil. O padrão é `~/.sshControl/`. A instalação grava a definição em `mcp/<id>.yaml` quando o ID está livre. Adapte a role fictícia mostrada por `show` e salve-a como `mcp_roles/<target>.yaml` no perfil. O arquivo `action.yaml` informa o `target`. Confira a prévia com `sc ai action run <id> --dry-run --json` e revise a aprovação interativa antes de executar a action.

## Contribuir

Para preparar uma pasta com a sua action, um vínculo fictício e o README, execute no seu fork:

```bash
python3 scripts/new-action.py linux.disk_usage
```

Abra o PR para `review`. A CI gera a prévia dos artefatos, e a publicação acontece em `main`. [Guia de contribuição](CONTRIBUTING.md)

## Contribuidores

Ranking por número de actions publicadas no catálogo. Cada colaborador aparece uma vez.

<!-- contributors-table:start -->

<!-- contributors-table:end -->

🥇 Ouro · 🥈 Prata · 🥉 Bronze

[Licença GPLv3](LICENSE)
