# Contribuir com uma action

Você precisa de um fork do [sshcontrol-mcp](https://github.com/alexeiev/sshcontrol-mcp), Python 3 e uma action cadastrada no seu perfil do SC.

## 1. Prepare os arquivos

Clone seu fork e execute na raiz da cópia local. Troque `linux.disk_usage` pelo ID da sua action.

```bash
git remote add upstream https://github.com/alexeiev/sshcontrol-mcp.git
git fetch upstream
git switch -c action/linux.disk_usage upstream/review
python3 scripts/new-action.py linux.disk_usage
```

O script usa `SCCONFIG` ou o perfil padrão `~/.sshControl/`. Ele usa o dono do fork como autor quando consegue identificá-lo. Você também pode indicar o login com `--author seu-login`. A entrada contém três arquivos:

```text
catalog/linux.disk_usage/
├── action.yaml
├── role.yaml
└── README.md
```

- **`action.yaml`** contém a definição copiada do perfil. Confira se o ID coincide com a pasta e declare `effect: read` para consultas ou `effect: write` para operações que alteram o ambiente.
- **`role.yaml`** contém um vínculo fictício. Revise os campos necessários, inclusive `values` para os argumentos com `binding`. Use um seletor entre `host`, `hosts` e `tags`. Para `effect: write`, use `access: read_write`.
- **`README.md`** contém seu perfil do GitHub, os requisitos e o histórico. Preencha a linha `Autor: [@seu-login](https://github.com/seu-login)` com o seu login. Na linha `Requisitos:`, informe as ferramentas e permissões necessárias. Na seção `## Histórico`, use `### 0.1.0` para a versão inicial e descreva o que a action faz.

Revise os três arquivos antes do envio. Use exemplos fictícios sempre que mencionar usuários, hosts, tags, contextos ou outros valores do seu ambiente. Mantenha credenciais e dados de produção no seu perfil local.

## 2. Inclua uma amostra se a action interpreta uma tabela

Na seção `## Amostra` do README, coloque a saída fictícia em um bloco `text`, com o cabeçalho e algumas linhas. Para usar valores diferentes dos padrões, inclua um objeto JSON de parâmetros em um bloco `json` na seção `## Parâmetros da amostra`. Para actions de texto, a CI usa uma amostra sintética padrão quando a seção está vazia. [Exemplo Linux](catalog/linux.health/README.md) · [Exemplo OpenShift](catalog/openshift.node_usage/README.md)

Você pode conferir a definição offline com o SC antes de enviar:

```bash
sc ai action validate catalog/linux.disk_usage/action.yaml
```

## 3. Abra o PR

```bash
git add catalog/linux.disk_usage/
git commit -m "Adiciona action linux.disk_usage"
git push -u origin action/linux.disk_usage
```

No GitHub, abra o PR de `action/linux.disk_usage` do seu fork para **`alexeiev/sshcontrol-mcp:review`**. Envie uma action por PR.

A CI verifica os três arquivos e disponibiliza o artefato **previa-do-catalogo** na execução do PR. A prévia inclui os metadados, o histórico, a amostra, o resultado JSON do interpretador e os arquivos que poderão compor a release. A validação interpreta a amostra offline. Um mantenedor revisa o comando, a role e o resultado gerado.

## Atualizar uma action existente

Crie a branch a partir de `upstream/review` e edite a pasta que já existe. Quando mudar a definição, o vínculo ou os requisitos, acrescente no topo do histórico uma versão maior e uma descrição das mudanças. Preserve as versões anteriores. Correções de documentação ou da amostra podem manter a versão.

Se a CI falhar, confira a mensagem do job **Validar catálogo e amostras**. Os pontos mais comuns são ID diferente do nome da pasta, campos da role, requisitos pendentes no README e amostras tabulares com cabeçalho diferente do esperado pela action.

## Publicação pelos mantenedores

Depois de integrar uma contribuição em `review`, aguarde o job **Sincronizar README em review**. Ele atualiza a tabela de actions e o ranking de contribuidores com os metadados validados. A CI consulta o nome público de novos autores no GitHub e registra o resultado em `contributors.json`. Quando o nome estiver indisponível, o ranking exibe o login. O restante do README pode ser editado normalmente.

Abra o PR de `review` para `main` depois da sincronização. A CI reconstrói as duas tabelas a partir do índice gerado e dos nomes registrados, e mostra as diferenças se alguma estiver desatualizada. A mesma verificação roda em `main` antes de publicar a release consumida por `sc ai catalog`.
