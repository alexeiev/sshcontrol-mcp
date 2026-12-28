#!/usr/bin/env python3
"""Gera os arquivos de lançamento e prepara os dados do teste de amostras."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


CATALOG = Path(__file__).resolve().parents[1] / "catalog"
ID = re.compile(r"[a-z][a-z0-9_]{0,31}\.[a-z][a-z0-9_]{0,31}")
VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")
TAG = re.compile(r"catalog-[0-9a-f]{40}")
MAX_RELEASE_FILE_BYTES = 1 << 20
META_FIELDS = {"version", "description", "effect", "requirements", "author"}


def regular(path, limit=None):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{path}: esperado um arquivo regular")
    with path.open("rb") as source:
        data = source.read() if limit is None else source.read(limit + 1)
    if limit is not None and len(data) > limit:
        raise ValueError(f"{path}: excede o limite de 1 MiB")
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
        if not VERSION.fullmatch(metadata["version"]) or metadata["effect"] not in {"read", "write"}:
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
        yield path, metadata, action, role


def build(tag, directory):
    if not TAG.fullmatch(tag):
        raise ValueError("a tag deve ser catalog- seguida do SHA Git completo em minúsculas")
    if directory.exists() and any(directory.iterdir()):
        raise ValueError(f"{directory}: use um diretório de saída vazio")
    checked = list(entries())
    index = {"schema_version": 1, "release": tag, "actions": []}
    for path, metadata, action, role in checked:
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
    for path, _, action, role in checked:
        (directory / f"{path.name}.yaml").write_bytes(action)
        (directory / f"{path.name}.role.yaml").write_bytes(role)
    (directory / "index.json").write_bytes(encoded)


def prepare_fixtures(directory):
    if directory.exists() and any(directory.iterdir()):
        raise ValueError(f"{directory}: use um diretório de saída vazio")
    for path, metadata, action, _ in entries():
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
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args.tag, args.directory)
        else:
            prepare_fixtures(args.directory)
    except (OSError, ValueError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
