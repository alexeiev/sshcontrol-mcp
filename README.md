# Catálogo público de actions do sshControl

| Action | Autor | Efeito | O que coleta |
| --- | --- | --- | --- |
| [`linux.health`](catalog/linux.health/README.md) | @alexeiev | Leitura | Tempo de atividade e carga média em hosts Linux. |
| [`openshift.node_usage`](catalog/openshift.node_usage/README.md) | @alexeiev | Leitura | CPU dos nós do OpenShift, com destaque acima de um limite ajustável. |

## Consultar e instalar

Use um [sshControl](https://github.com/alexeiev/sshControl) com suporte ao catálogo.

```bash
sc ai catalog list
sc ai catalog show linux.health
sc ai catalog install linux.health
```

`SCCONFIG` seleciona o diretório do perfil. O padrão é `~/.sshControl/`. A instalação grava a definição em `mcp/<id>.yaml` quando o ID está livre. Adapte a role fictícia mostrada por `show` e salve-a como `mcp_roles/<target>.yaml` no perfil. O arquivo `action.yaml` informa o `target`. Confira a prévia com `sc ai action run <id> --dry-run --json` e revise a aprovação interativa antes de executar a action.

## Contribuir

Inclua em `catalog/<id>/` a definição `action.yaml`, o exemplo fictício `role.yaml`, os metadados em `metadata.json`, um README, `CHANGELOG.md` e as amostras `fixtures/stdout.txt` e `fixtures/expected.json`. Use `fixtures/parameters.json` quando a amostra precisar de parâmetros explícitos. Declare a versão da entrada, o efeito, os requisitos e o autor nos metadados. Em `metadata.json`, use o login do GitHub sem `@`. No README da action, indique `Autor: @seu-usuario`. Use o cabeçalho dos exemplos para manter o índice e o YAML em sincronia. A definição começa com `schema_version`, `id`, `effect` e `description`, nessa ordem. A descrição usa aspas duplas e coincide com os metadados. A role exige `access` e exatamente um seletor entre `host`, `hosts` e `tags`.

Registre o histórico em `CHANGELOG.md` como texto UTF-8 de até 32 KiB. Comece as entradas pelo título `## X.Y.Z` da versão dos metadados e descreva o que mudou antes de listar versões anteriores. Aumente a versão quando mudar `action.yaml`, `role.yaml`, a descrição, o efeito ou os requisitos. Ajustes no histórico ou no README podem manter a versão. A CI compara com a base do PR ou com o commit anterior ao push.

Use nomes fictícios de hosts e contextos nos exemplos e dados sintéticos nas amostras. Descreva o comando, os efeitos e as permissões no README da entrada. Antes do PR, gere os arquivos em um diretório vazio.

```bash
python3 scripts/catalog.py check-versions "$(git merge-base HEAD origin/main)"
python3 scripts/catalog.py build "catalog-$(git rev-parse HEAD)" ./dist
```

O gerador limita o índice e cada asset a 1 MiB. A CI verifica a estrutura YAML das roles e entrega as amostras a um checkout separado do sshControl, fixado em `bb6364da6cb610f3ba0009527088efd11f11e3dc`. A verificação usa o interpretador Go sem executar os comandos das actions. Essa revisão antecede o campo `effect`. O gerador confere o campo e o remove apenas da cópia provisória da action usada nesse teste.

O workflow publica a ponta de `main` com a tag `catalog-<SHA>` e reutiliza a release existente numa reexecução. O [índice público](https://github.com/alexeiev/sshcontrol-mcp/releases/latest/download/index.json) lista os metadados e os checksums SHA-256 das definições e roles. A release distribui os dois YAMLs de cada entrada e seu histórico em `<id>.changes.txt`.

[Licença GPLv3](LICENSE)
