#!/usr/bin/env python3
"""Prepara os arquivos de uma contribuição a partir de uma action local."""

import argparse
from contextlib import suppress
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit


REPO = Path(__file__).resolve().parents[1]
ACTION_ID = re.compile(r"[a-z][a-z0-9_]{0,31}\.[a-z][a-z0-9_]{0,31}")
TARGET = re.compile(r"[a-z][a-z0-9_-]{0,63}")
LOGIN = re.compile(r"(?!.*--)[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?")
TOP_LEVEL_KEY = re.compile(r"^([a-z_][a-z0-9_]*):(?=[ \t]|$)[ \t]*(.*)$", re.MULTILINE)
SIMPLE_SCALAR = re.compile(r"""(?:"([a-z0-9_.-]+)"|'([a-z0-9_.-]+)'|([a-z0-9_.-]+))[ \t]*(?:#.*)?""")
COMMAND_TOKENS = re.compile(
    r"""(?:^[ \t]*(?:-[ \t]*)?|[{},][ \t]*)binding:[ \t]*"""
    r"""(?:"([a-z][a-z0-9_]{0,31})"|'([a-z][a-z0-9_]{0,31})'|([a-z][a-z0-9_]{0,31}))(?![\w-])"""
    r"""|"(?:(?:\\.)|[^"\\])*"|'(?:''|[^'])*'|#[^\n]*""",
    re.MULTILINE,
)
MAX_YAML_BYTES = 1 << 20


def profile_directory():
    configured = os.environ.get("SCCONFIG")
    if configured:
        profile = Path(configured)
        if configured == "~" or configured.startswith("~/"):
            profile = profile.expanduser()
    else:
        profile = Path.home() / ".sshControl"
    if not profile.is_dir():
        raise ValueError(f"{profile}: SCCONFIG deve apontar para um diretório de perfil existente")
    return profile


def read_yaml(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{path}: esperado um arquivo YAML regular")
    with path.open("rb") as source:
        data = source.read(MAX_YAML_BYTES + 1)
    if len(data) > MAX_YAML_BYTES:
        raise ValueError(f"{path}: excede o limite de 1 MiB")
    try:
        return data, data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"{path}: esperado YAML em UTF-8") from error


def field(text, name):
    """Lê escalares simples do cabeçalho, sem interpretar o YAML copiado."""
    for match in TOP_LEVEL_KEY.finditer(text):
        if match[1] == name:
            scalar = SIMPLE_SCALAR.fullmatch(match[2].strip())
            if scalar:
                return next(value for value in scalar.groups() if value is not None)
    return ""


def action_source(directory, action_id):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError(f"{directory}: esperado um diretório regular de actions")

    matches = []
    named = []
    for path in sorted(directory.iterdir()):
        if path.suffix not in {".yaml", ".yml"} or path.is_symlink() or not path.is_file():
            continue
        try:
            data, text = read_yaml(path)
        except (OSError, ValueError):
            if path.stem == action_id:
                raise
            continue
        declared = field(text, "id")
        if declared == action_id:
            matches.append((data, text))
        elif not declared and path.stem == action_id:
            # O validador real da CI lê formas YAML além dos escalares simples.
            named.append((data, text))
    candidates = matches or named
    if len(candidates) != 1:
        if candidates:
            raise ValueError(f"{action_id}: mais de um YAML local corresponde à action")
        raise ValueError(f"{action_id}: action não encontrada em {directory}")
    return candidates[0]


def command_bindings(text):
    """Sugere chaves de values nos formatos usuais de listas YAML."""
    fields = list(TOP_LEVEL_KEY.finditer(text))
    for index, header in enumerate(fields):
        if header[1] != "command":
            continue
        end = fields[index + 1].start() if index + 1 < len(fields) else len(text)
        block = text[header.start(2):end]
        return sorted({
            value for token in COMMAND_TOKENS.finditer(block)
            for value in token.groups() if value is not None
        })
    return []


def local_role_keys(profile, action):
    target = field(action, "target")
    directory = profile / "mcp_roles"
    if not TARGET.fullmatch(target) or directory.is_symlink():
        return set()
    try:
        _, role = read_yaml(directory / f"{target}.yaml")
    except (OSError, ValueError):
        return set()
    return {match[1] for match in TOP_LEVEL_KEY.finditer(role)}


def example_role(action, role_keys):
    access = "read_write" if field(action, "effect") == "write" else "read_only"
    lines = ["# Vínculo fictício. Ajuste somente com dados de exemplo.", f"access: {access}"]
    if "tags" in role_keys:
        lines.append('tags: ["lab"]')
    elif "hosts" in role_keys:
        lines.append('hosts: ["servidor-exemplo"]')
    else:
        lines.append('host: "servidor-exemplo"')
    if "jump_host" in role_keys:
        lines.append('jump_host: "bastion-exemplo"')
    bindings = command_bindings(action)
    if bindings:
        lines.append("values:")
        lines.extend(f'  {name}: "valor-exemplo"' for name in bindings)
    return "\n".join(lines) + "\n"


def fork_owner():
    try:
        command = subprocess.run(
            ["git", "-C", str(REPO), "remote", "get-url", "origin"],
            check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True,
        )
        remote = command.stdout.strip()
        if remote.startswith("git@github.com:"):
            repository = remote.removeprefix("git@github.com:")
        else:
            url = urlsplit(remote)
            if url.scheme not in {"https", "ssh"} or url.hostname != "github.com":
                return ""
            repository = url.path.strip("/")
        owner, project = repository.split("/")
    except (OSError, ValueError, subprocess.CalledProcessError):
        return ""
    if not project or owner.lower() == "alexeiev" or not LOGIN.fullmatch(owner):
        return ""
    return owner


def readme(action_id, author):
    return f"""# {action_id}

Autor: [@{author}](https://github.com/{author})
Requisitos: PREENCHER

<!-- Informe os comandos e as permissões necessários no campo Requisitos. -->

Explique o que a action faz e como adaptar a role de exemplo.

## Histórico

### 0.1.0

- Primeira publicação.

<!--
Para saída em tabela, adicione uma seção `## Amostra` com um bloco `text`.
Inclua o cabeçalho e algumas linhas fictícias. Para saída de texto, é opcional.
Se houver parâmetros explícitos, adicione `## Parâmetros da amostra` com um bloco `json`.
-->
"""


def prepare(action_id, author):
    if not ACTION_ID.fullmatch(action_id):
        raise ValueError("use um ID no formato namespace.action, com letras minúsculas, dígitos e _")
    if author is not None and not LOGIN.fullmatch(author):
        raise ValueError("--author deve ser um login do GitHub")
    catalog = REPO / "catalog"
    if catalog.is_symlink() or not catalog.is_dir():
        raise ValueError(f"{catalog}: esperado um diretório regular")
    destination = catalog / action_id
    if destination.exists() or destination.is_symlink():
        raise ValueError(f"catalog/{action_id}/ já existe. Edite a contribuição existente")

    profile = profile_directory()
    source, action = action_source(profile / "mcp", action_id)
    role = example_role(action, local_role_keys(profile, action))
    login = author or fork_owner() or "seu-usuario"

    files = {
        "action.yaml": source,
        "role.yaml": role.encode("utf-8"),
        "README.md": readme(action_id, login).encode("utf-8"),
    }
    destination.mkdir()
    created = []
    try:
        for name, contents in files.items():
            path = destination / name
            with path.open("xb") as file:
                created.append(path)
                file.write(contents)
    except OSError:
        for path in created:
            with suppress(OSError):
                path.unlink()
        with suppress(OSError):
            destination.rmdir()
        raise

    print(f"Entrada preparada em catalog/{action_id}/.")
    if not field(action, "effect"):
        print("Confira effect em action.yaml e access em role.yaml antes de enviar.")
    print("Revise os YAMLs, preencha o README e abra o PR para a branch review.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", metavar="ID", help="identificador local da action")
    parser.add_argument("--author", metavar="LOGIN", help="login do autor no GitHub")
    args = parser.parse_args()
    try:
        prepare(args.id, args.author)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
