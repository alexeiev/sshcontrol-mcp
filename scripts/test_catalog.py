from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import catalog


README = """# Consulta de exemplo

Autor: [@exemplo](https://github.com/exemplo)
Requisitos: Ferramenta fictícia.

## Histórico

### 0.1.1

- Ajusta o exemplo.

### 0.1.0

- Primeira publicação.

## Amostra

```text
## Texto que faz parte da saída
linhas fictícias
```

## Parâmetros da amostra

```json
{"limite": 80}
```
"""


class ReadmeTests(unittest.TestCase):
    def test_deriva_metadados_e_amostra(self):
        version, author, requirements, notes, sample, parameters = catalog.readme_data(
            README.encode(), "linux.exemplo",
        )
        self.assertEqual((version, author, requirements), ("0.1.1", "exemplo", "Ferramenta fictícia."))
        self.assertIn(b"## 0.1.1\n", notes)
        self.assertEqual(sample, "## Texto que faz parte da saída\nlinhas fictícias\n".encode())
        self.assertEqual(parameters, b'{"limite": 80}\n')

    def test_recusa_link_placeholders_ou_historico_invalido(self):
        for invalid in (
            README.replace("https://github.com/exemplo", "https://github.com/outro"),
            README.replace("Ferramenta fictícia.", "PREENCHER"),
            README.replace("### 0.1.1", "### 0.0.1"),
            README.replace("- Ajusta o exemplo.", ""),
            README.replace("linhas fictícias", "linhas fictícias\n```\n\n```text\noutra saída"),
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    catalog.readme_data(invalid.encode(), "linux.exemplo")

    def test_ignora_instrucoes_ocultas(self):
        readme = README.split("## Amostra", 1)[0] + "<!--\n## Amostra\n-->\n"
        self.assertEqual(catalog.readme_data(readme.encode(), "linux.exemplo")[-2:], (None, None))


class CatalogTableTests(unittest.TestCase):
    def test_ordena_links_e_escapa_descricao(self):
        table = catalog.catalog_table({"schema_version": 1, "actions": [
            {"id": "linux.write", "author": "equipe-exemplo", "effect": "write", "description": "Ajusta valores."},
            {"id": "linux.read", "author": "exemplo", "effect": "read", "description": "Lê A | B\ne <C>."},
        ]})
        lines = table.splitlines()
        self.assertEqual(lines[0], "| Action | Autor | Permissão | Descrição |")
        self.assertEqual(lines[2], "| [`linux.read`](catalog/linux.read/README.md) | [@exemplo](https://github.com/exemplo) | Leitura | Lê A \\| B e &lt;C&gt;. |")
        self.assertIn("| Escrita | Ajusta valores. |", lines[3])

    def test_conferencia_mostra_diff_e_sincronizacao_preserva_o_restante(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            readme = root / "README.md"
            index = root / "index.json"
            prefix = "# Catálogo\n\n" + catalog.CATALOG_START + "\n"
            middle = catalog.CATALOG_END + "\n\n## Contribuir\nTexto manual.\n\n## Contribuidores\n\n"
            middle += catalog.CONTRIBUTORS_START + "\n"
            suffix = catalog.CONTRIBUTORS_END + "\n\nRodapé.\n"
            original = prefix + "\n| linha antiga |\n\n" + middle + "\n| ranking antigo |\n\n" + suffix
            readme.write_text(original, encoding="utf-8")
            index.write_bytes(catalog.json_bytes({"schema_version": 1, "actions": [
                {"id": "linux.new", "author": "exemplo", "effect": "read", "description": "Consulta nova."},
            ]}))
            difference = StringIO()
            with redirect_stderr(difference), self.assertRaisesRegex(ValueError, "fora de sincronia"):
                catalog.sync_readme(root, index, check=True)
            self.assertIn("-| linha antiga |", difference.getvalue())
            self.assertIn("+| [`linux.new`]", difference.getvalue())
            self.assertIn("-| ranking antigo |", difference.getvalue())
            self.assertEqual(readme.read_text(encoding="utf-8"), original)

            with redirect_stdout(StringIO()), patch.object(catalog, "github_display_name", return_value="Pessoa | <Exemplo>") as fetch:
                catalog.sync_readme(root, index, check=False, fetch_names=True)
                fetch.assert_called_once_with("exemplo")
                fetch.reset_mock()
                catalog.sync_readme(root, index, check=True)
                catalog.sync_readme(root, index, check=False, fetch_names=True)
                fetch.assert_not_called()
            updated = readme.read_text(encoding="utf-8")
            self.assertTrue(updated.startswith(prefix) and updated.endswith(suffix))
            self.assertIn(middle, updated)
            self.assertIn(r"| Pessoa \| &lt;Exemplo&gt; |", updated)
            self.assertEqual(json.loads((root / "contributors.json").read_bytes()), {"exemplo": "Pessoa | <Exemplo>"})
            readme.write_text(updated.replace("🥇 1º", "🥈 2º"), encoding="utf-8")
            with redirect_stderr(StringIO()), self.assertRaisesRegex(ValueError, "fora de sincronia"):
                catalog.sync_readme(root, index, check=True)

    def test_ranking_conta_actions_por_login_e_compartilha_lugares_em_empate(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            readme = root / "README.md"
            index = root / "index.json"
            readme.write_text("\n".join((
                catalog.CATALOG_START, catalog.CATALOG_END,
                catalog.CONTRIBUTORS_START, catalog.CONTRIBUTORS_END, "",
            )), encoding="utf-8")
            authors = ["Eva", "eva", "eva", "ana", "ana", "bia", "bia", "caio", "caio", "caio", "caio",
                       "davi", "davi", "davi", "davi", "davi", "maria"]
            index.write_bytes(catalog.json_bytes({"schema_version": 1, "actions": [
                {"id": f"linux.consulta_{i}", "author": login, "effect": "read", "description": "Consulta."}
                for i, login in enumerate(authors)
            ]}))
            with redirect_stdout(StringIO()):
                catalog.sync_readme(root, index, check=False)
            ranking = readme.read_text(encoding="utf-8").split(catalog.CONTRIBUTORS_START)[1]
            rows = [line for line in ranking.splitlines() if "<img " in line]
            for row, (position, login, count) in zip(rows, (
                ("🥇 1º", "davi", 5), ("🥈 2º", "caio", 4), ("🥉 3º", "eva", 3),
                ("4º", "ana", 2), ("4º", "bia", 2), ("5º", "maria", 1),
            ), strict=True):
                self.assertTrue(row.startswith(f"| {position} |"))
                self.assertIn(f'<img src="https://github.com/{login}.png?size=48" width="24" height="24"', row)
                self.assertTrue(row.endswith(f"| {login} | [@{login}](https://github.com/{login}) | {count} |"))


class ReviewTests(unittest.TestCase):
    def test_pr_aceita_uma_action_e_recusa_alteracao_de_scripts(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            self.git(root, "init", "-q")
            self.git(root, "commit", "-q", "--allow-empty", "-m", "Base")
            base = self.git(root, "rev-parse", "HEAD").strip()
            entry = root / "catalog/linux.exemplo"
            entry.mkdir(parents=True)
            for name in catalog.SOURCE_FILES:
                (entry / name).write_text("exemplo")
            self.git(root, "add", "catalog")
            self.git(root, "commit", "-qm", "Adiciona action")
            catalog.check_pr(root, base)
            (root / "outro.py").write_text("# fora do escopo de uma action\n")
            self.git(root, "add", "outro.py")
            self.git(root, "commit", "-qm", "Altera script")
            with self.assertRaisesRegex(ValueError, "somente os três arquivos"):
                catalog.check_pr(root, base)

    def test_atualizacao_preserva_versoes_anteriores(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            action_id = "linux.exemplo"
            entry = root / "catalog" / action_id
            entry.mkdir(parents=True)
            (entry / "README.md").write_text(README)
            (entry / "action.yaml").write_bytes(b"action original")
            (entry / "role.yaml").write_bytes(b"role original")
            self.git(root, "init", "-q")
            self.git(root, "add", "catalog")
            self.git(root, "commit", "-qm", "Base")
            base = self.git(root, "rev-parse", "HEAD").strip()
            metadata = {"version": "0.1.2", "requirements": "Ferramenta fictícia."}
            lost = catalog.readme_data(README.replace("### 0.1.1", "### 0.1.2").encode(), action_id)[3]
            with self.assertRaisesRegex(ValueError, "preserve as versões anteriores.*0.1.1"):
                catalog.check_versions(root, base, [(action_id, metadata, b"action nova", b"role original", lost)])
            added = README.replace("### 0.1.1", "### 0.1.2\n\n- Atualiza a action.\n\n### 0.1.1")
            notes = catalog.readme_data(added.encode(), action_id)[3]
            catalog.check_versions(root, base, [(action_id, metadata, b"action nova", b"role original", notes)])

    def git(self, root, *args):
        env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        return subprocess.check_output(
            ["git", "-c", "user.name=Exemplo", "-c", "user.email=teste@example.invalid", "-C", str(root), *args],
            env=env, text=True,
        )


if __name__ == "__main__":
    unittest.main()
