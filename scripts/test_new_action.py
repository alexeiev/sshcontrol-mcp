import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("new-action.py")
ACTION_ID = "openshift.metricas"

ACTION = """schema_version: 1
id: openshift.metricas
effect: read
description: "Mostra métricas de teste."
target: grupo-openshift
command:
  - oc
  - {binding: "contexto", flag: "--context"}
  - adm
  - "literal com binding: inexistente"
  - binding: namespace
    flag: "--namespace"
"""


class NewActionTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.repo = self.root / "fork"
        self.catalog = self.repo / "catalog"
        self.catalog.mkdir(parents=True)
        self.script = self.repo / "scripts" / SCRIPT.name
        self.script.parent.mkdir()
        shutil.copyfile(SCRIPT, self.script)
        self.profile = self.root / "perfil com espaços"
        self.mcp = self.profile / "mcp"
        self.mcp.mkdir(parents=True)
        self.roles = self.profile / "mcp_roles"
        self.roles.mkdir()
        self.env = dict(os.environ, HOME=str(self.root), SCCONFIG=str(self.profile))
        self.destination = self.catalog / ACTION_ID

    def invoke(self, *args):
        return subprocess.run(
            [sys.executable, str(self.script), *args],
            cwd=self.root, env=self.env, capture_output=True, text=True,
            timeout=10,
        )

    def assert_prepared(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            {path.name for path in self.destination.iterdir()},
            {"action.yaml", "role.yaml", "README.md"},
        )

    def test_copia_action_e_prepara_role_ficticia(self):
        original = self.mcp / "outra-denominacao.yml"
        original.write_text(ACTION, encoding="utf-8")
        role_source = self.roles / "grupo-openshift.yaml"
        private = """access: read_only
hosts: [host-particular, maquina-pessoal]
jump_host: ingresso-privado
values: {contexto: segredo-contexto, namespace: projeto-pessoal}
"""
        role_source.write_text(private, encoding="utf-8")

        self.assert_prepared(self.invoke(ACTION_ID, "--author", "ana-dev"))

        self.assertEqual((self.destination / "action.yaml").read_bytes(), original.read_bytes())
        role = (self.destination / "role.yaml").read_text(encoding="utf-8")
        self.assertIn('access: read_only', role)
        self.assertIn('hosts: ["servidor-exemplo"]', role)
        self.assertIn('jump_host: "bastion-exemplo"', role)
        self.assertIn('contexto: "valor-exemplo"', role)
        self.assertIn('namespace: "valor-exemplo"', role)
        for value in ("host-particular", "maquina-pessoal", "ingresso-privado", "segredo-contexto", "projeto-pessoal", "inexistente"):
            self.assertNotIn(value, role)
        self.assertEqual(role_source.read_text(encoding="utf-8"), private)
        readme = (self.destination / "README.md").read_text(encoding="utf-8")
        self.assertIn("Autor: [@ana-dev](https://github.com/ana-dev)", readme)
        self.assertIn("Requisitos: PREENCHER", readme)
        self.assertIn("## Histórico\n\n### 0.1.0", readme)
        self.assertIn("`## Amostra`", readme)
        self.assertIn("`## Parâmetros da amostra`", readme)

    def test_usa_perfil_padrao_e_referencia_autor_do_fork(self):
        self.env.pop("SCCONFIG")
        default = self.root / ".sshControl" / "mcp"
        default.mkdir(parents=True)
        source = ACTION.replace("effect: read", "effect: write")
        (default / f"{ACTION_ID}.yaml").write_text(source, encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        subprocess.run(
            ["git", "-C", str(self.repo), "remote", "add", "origin",
             "git@github.com:autor-exemplo/sshcontrol-mcp.git"],
            check=True,
        )

        self.assert_prepared(self.invoke(ACTION_ID))
        role = (self.destination / "role.yaml").read_text(encoding="utf-8")
        self.assertIn("access: read_write", role)
        self.assertIn('host: "servidor-exemplo"', role)
        self.assertIn(
            "Autor: [@autor-exemplo](https://github.com/autor-exemplo)",
            (self.destination / "README.md").read_text(encoding="utf-8"),
        )

    def test_usa_marcador_de_autor_quando_origin_e_o_projeto_oficial(self):
        (self.mcp / f"{ACTION_ID}.yaml").write_text(ACTION, encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        subprocess.run(
            ["git", "-C", str(self.repo), "remote", "add", "origin",
             "https://github.com/alexeiev/sshcontrol-mcp.git"],
            check=True,
        )
        self.assert_prepared(self.invoke(ACTION_ID))
        readme = (self.destination / "README.md").read_text(encoding="utf-8")
        self.assertIn("Autor: [@seu-usuario](https://github.com/seu-usuario)", readme)

    def test_recusa_sobrescrita_e_id_invalido(self):
        (self.mcp / f"{ACTION_ID}.yaml").write_text(ACTION, encoding="utf-8")
        self.destination.mkdir()
        keep = self.destination / "README.md"
        keep.write_text("conteúdo anterior", encoding="utf-8")
        result = self.invoke(ACTION_ID)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("já existe", result.stderr)
        self.assertEqual(keep.read_text(encoding="utf-8"), "conteúdo anterior")
        self.assertEqual(list(self.destination.iterdir()), [keep])

        result = self.invoke("../privado")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("namespace.action", result.stderr)
        self.assertFalse((self.root / "privado").exists())

    def test_falha_sem_copiar_se_action_nao_existe_ou_e_ambigua(self):
        result = self.invoke(ACTION_ID)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("não encontrada", result.stderr)
        self.assertFalse(self.destination.exists())

        for name in ("primeira.yaml", "segunda.yml"):
            (self.mcp / name).write_text(ACTION, encoding="utf-8")
        result = self.invoke(ACTION_ID)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("mais de um", result.stderr)
        self.assertFalse(self.destination.exists())


if __name__ == "__main__":
    unittest.main()
