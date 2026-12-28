#!/usr/bin/env python3
"""Gera os arquivos de lançamento e prepara os dados do teste de amostras."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


CATALOG = Path(__file__).resolve().parents[1] / "catalog"
ID = re.compile(r"[a-z][a-z0-9_]{0,31}\.[a-z][a-z0-9_]{0,31}")
VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")
SHA = re.compile(r"[0-9a-f]{40}")
TAG = re.compile(r"catalog-[0-9a-f]{40}")
CHANGE_HEADING = re.compile(r"^##[ \t]+(.+)$")
MAX_RELEASE_FILE_BYTES = 1 << 20
MAX_VERSION_LENGTH = 170
MAX_CHANGELOG_BYTES = 32 << 10
META_FIELDS = {"version", "description", "effect", "requirements", "author"}


def regular(path, limit=None):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{path}: esperado um arquivo regular")
    with path.open("rb") as source:
        data = source.read() if limit is None else source.read(limit + 1)
    if limit is not None and len(data) > limit:
        label = "1 MiB" if limit == MAX_RELEASE_FILE_BYTES else "32 KiB"
        raise ValueError(f"{path}: excede o limite de {label}")
    return data


def changelog(path, version):
    data = regular(path, MAX_CHANGELOG_BYTES)
    try:
        lines = data.decode("utf-8").splitlines()
    except UnicodeDecodeError as error:
        raise ValueError(f"{path}: esperado texto UTF-8") from error
    headings = [(i, match[1]) for i, line in enumerate(lines) if (match := CHANGE_HEADING.match(line))]
    if not headings or headings[0][1].strip() != version:
        raise ValueError(f"{path}: o primeiro título de versão deve ser ## {version}")
    start = headings[0][0] + 1
    end = headings[1][0] if len(headings) > 1 else len(lines)
    if not any(line.strip() for line in lines[start:end]):
        raise ValueError(f"{path}: a versão {version} precisa de uma descrição")
    return data


def entries():
    directories = sorted(CATALOG.iterdir())
    if not directories:
        raise ValueError("catálogo vazio")
    for path in directories:
        if path.is_symlink() or not path.is_dir() or not ID.fullmatch(path.name):
            raise ValueError(f"{path}: esperado um diretório com ID namespace.nome")
        metadata = json.loads(regular(path / "metadata.json"))
        if not isinstance(metadata, dict) or set(metadata) != META_FIELDS:
            raise ValueError(f"{path}: campos inesperados em metadata.json")
        if any(not isinstance(value, str) or not value.strip() for value in metadata.values()):
            raise ValueError(f"{path}: todos os metadados devem ser textos não vazios")
        version_tuple(metadata["version"])
        if metadata["effect"] not in {"read", "write"}:
            raise ValueError(f"{path}: versão ou efeito inválido")
        action = regular(path / "action.yaml", MAX_RELEASE_FILE_BYTES)
        role = regular(path / "role.yaml", MAX_RELEASE_FILE_BYTES)
        header = [
            "schema_version: 1",
            f"id: {path.name}",
            f"effect: {metadata['effect']}",
            "description: " + json.dumps(metadata["description"], ensure_ascii=False),
        ]
        if not action.startswith(("\n".join(header) + "\n").encode()):
            raise ValueError(f"{path}: cabeçalho da action diverge dos metadados")
        notes = changelog(path / "CHANGELOG.md", metadata["version"])
        yield path, metadata, action, role, notes


def build(tag, directory):
    if not TAG.fullmatch(tag):
        raise ValueError("a tag deve ser catalog- seguida do SHA Git completo em minúsculas")
    if directory.exists() and any(directory.iterdir()):
        raise ValueError(f"{directory}: use um diretório de saída vazio")
    checked = list(entries())
    index = {"schema_version": 1, "release": tag, "actions": []}
    for path, metadata, action, role, _ in checked:
        index["actions"].append({
            "id": path.name,
            **metadata,
            "action_sha256": hashlib.sha256(action).hexdigest(),
            "role_sha256": hashlib.sha256(role).hexdigest(),
        })
    encoded = (json.dumps(index, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(encoded) > MAX_RELEASE_FILE_BYTES:
        raise ValueError("index.json: excede o limite de 1 MiB")
    directory.mkdir(parents=True, exist_ok=True)
    for path, _, action, role, notes in checked:
        (directory / f"{path.name}.yaml").write_bytes(action)
        (directory / f"{path.name}.role.yaml").write_bytes(role)
        (directory / f"{path.name}.changes.txt").write_bytes(notes)
    (directory / "index.json").write_bytes(encoded)


def git(*args):
    return subprocess.check_output(["git", "-C", CATALOG.parent, *args])


def version_tuple(version):
    if not isinstance(version, str) or len(version) > MAX_VERSION_LENGTH or not VERSION.fullmatch(version):
        raise ValueError(f"versão semântica inválida: {version!r}")
    return tuple(map(int, version.split(".")))


def check_versions(base):
    if not SHA.fullmatch(base):
        raise ValueError("informe o SHA Git completo da revisão base")
    checked = list(entries())
    if base == "0" * 40:
        return
    git("rev-parse", "--verify", f"{base}^{{commit}}")
    if not git("ls-tree", "--name-only", base, "--", "catalog"):
        return
    previous_ids = set(git("ls-tree", "--name-only", "-z", f"{base}:catalog").split(b"\0"))
    for path, metadata, action, role, _ in checked:
        if path.name.encode() not in previous_ids:
            continue
        base_path = f"{base}:catalog/{path.name}"
        previous = json.loads(git("show", f"{base_path}/metadata.json"))
        current_version = version_tuple(metadata["version"])
        previous_version = version_tuple(previous["version"])
        if current_version < previous_version:
            raise ValueError(f"{path.name}: versão {metadata['version']} precede {previous['version']}")
        changed = (
            action != git("show", f"{base_path}/action.yaml")
            or role != git("show", f"{base_path}/role.yaml")
            or any(metadata[field] != previous[field] for field in ("description", "effect", "requirements"))
        )
        if changed and current_version == previous_version:
            raise ValueError(f"{path.name}: conteúdo distribuído mudou. Aumente a versão {metadata['version']}.")


def prepare_fixtures(directory):
    if directory.exists() and any(directory.iterdir()):
        raise ValueError(f"{directory}: use um diretório de saída vazio")
    for path, metadata, action, _, _ in entries():
        source_fixture = path / "fixtures"
        if source_fixture.is_symlink() or not source_fixture.is_dir():
            raise ValueError(f"{source_fixture}: esperado um diretório regular")
        target = directory / path.name
        fixture = target / "fixtures"
        fixture.mkdir(parents=True)
        # O validador fixado antecede effect. O builder valida esse campo
        # antes de removê-lo exclusivamente da cópia de teste.
        effect_line = f"effect: {metadata['effect']}\n".encode()
        if action.count(effect_line) != 1:
            raise ValueError(f"{path}: linha effect incompatível com a cópia de teste")
        (target / "action.yaml").write_bytes(action.replace(effect_line, b"", 1))
        (target / "README.md").write_bytes(regular(path / "README.md"))
        for filename in ("stdout.txt", "expected.json", "parameters.json"):
            source = source_fixture / filename
            if filename == "parameters.json" and not source.exists() and not source.is_symlink():
                continue
            (fixture / filename).write_bytes(regular(source))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    release = commands.add_parser("build", help="gera index.json e os assets da release")
    release.add_argument("tag")
    release.add_argument("directory", type=Path)
    fixtures = commands.add_parser("prepare-fixtures", help="copia os dados para o teste Go fixado")
    fixtures.add_argument("directory", type=Path)
    versions = commands.add_parser("check-versions", help="confere versões em relação à revisão base")
    versions.add_argument("base")
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args.tag, args.directory)
        elif args.command == "prepare-fixtures":
            prepare_fixtures(args.directory)
        else:
            check_versions(args.base)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
