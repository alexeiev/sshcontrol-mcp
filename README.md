# Catálogo público de actions do sshControl

<!-- catalog-table:start -->

| Action | Autor | Permissão | Descrição |
| --- | --- | --- | --- |
| [`linux.connected_users`](catalog/linux.connected_users/README.md) | [@alexeiev](https://github.com/alexeiev) | Leitura | Conta nomes distintos de usuários com sessões registradas por who em cada host Linux. |
| [`linux.health`](catalog/linux.health/README.md) | [@alexeiev](https://github.com/alexeiev) | Leitura | Mostra há quanto tempo os hosts Linux estão ativos e a carga média. |
| [`openshift.node_usage`](catalog/openshift.node_usage/README.md) | [@alexeiev](https://github.com/alexeiev) | Leitura | Mostra o uso de CPU dos nós do OpenShift e destaca os que ultrapassam o limite. |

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

| Lugar | Foto | Nome | GitHub | Actions publicadas |
| :---: | :---: | --- | --- | ---: |
| 🥇 1º | <a href="https://github.com/alexeiev"><img src="https://github.com/alexeiev.png?size=48" width="24" height="24" alt="Foto de @alexeiev"></a> | Alexeiev Farias de Araújo | [@alexeiev](https://github.com/alexeiev) | 3 |

<!-- contributors-table:end -->

🥇 Ouro · 🥈 Prata · 🥉 Bronze

[Licença GPLv3](LICENSE)
