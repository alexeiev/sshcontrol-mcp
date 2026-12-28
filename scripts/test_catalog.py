import os
from pathlib import Path
import subprocess
import tempfile
import unittest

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
