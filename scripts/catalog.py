#!/usr/bin/env python3
"""Valida as fontes das actions e gera os arquivos da publicação."""

import argparse
from collections import Counter
import difflib
import hashlib
import html
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile


ID = re.compile(r"[a-z][a-z0-9_]{0,31}\.[a-z][a-z0-9_]{0,31}")
VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")
SHA = re.compile(r"[0-9a-f]{40}")
TAG = re.compile(r"catalog-[0-9a-f]{40}")
LOGIN = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?"
AUTHOR = re.compile(rf"Autor: \[@({LOGIN})\]\(https://github\.com/\1\)")
SECTION = re.compile(r"^##[ \t]+(.+?)\s*$")
HISTORY_TITLE = re.compile(r"^###[ \t]+([^\s]+)[ \t]*$")
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")
SOURCE_FILES = {"action.yaml", "role.yaml", "README.md"}
REVIEW_SECTIONS = {"Histórico", "Amostra", "Parâmetros da amostra"}
MAX_FILE_BYTES = 1 << 20
MAX_CHANGELOG_BYTES = 32 << 10
MAX_VERSION_LENGTH = 170
CATALOG_START = "<!-- catalog-table:start -->"
CATALOG_END = "<!-- catalog-table:end -->"
CONTRIBUTORS_START = "<!-- contributors-table:start -->"
CONTRIBUTORS_END = "<!-- contributors-table:end -->"
PERMISSIONS = {"read": "Leitura", "write": "Escrita"}
MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}


def regular(path, limit=MAX_FILE_BYTES):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{path}: esperado um arquivo regular")
    with path.open("rb") as source:
        data = source.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{path}: excede o limite de {limit} bytes")
    return data


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def markdown_cell(text):
    text = html.escape(" ".join(text.split()), quote=False)
    return re.sub(r"([\\|`*_\[\]~])", r"\\\1", text)


def catalog_table(index):
    if not isinstance(index, dict) or index.get("schema_version") != 1 or not isinstance(index.get("actions"), list):
        raise ValueError("esperado um índice do catálogo com schema_version 1")
    rows = {}
    for action in index["actions"]:
        if not isinstance(action, dict):
            raise ValueError("entrada inválida no índice do catálogo")
        action_id, author, effect, description = (action.get(field) for field in ("id", "author", "effect", "description"))
        if (not all(isinstance(value, str) for value in (action_id, author, effect, description))
                or not ID.fullmatch(action_id) or not re.fullmatch(LOGIN, author)
                or effect not in PERMISSIONS or not description.strip()):
            raise ValueError("entrada com metadados inválidos no índice do catálogo")
        if action_id in rows:
            raise ValueError(f"ID repetido no índice: {action_id}")
        rows[action_id] = (
            f"| [`{action_id}`](catalog/{action_id}/README.md) | [@{author}](https://github.com/{author}) "
            f"| {PERMISSIONS[effect]} | {markdown_cell(description)} |\n"
        )
    header = "| Action | Autor | Permissão | Descrição |\n| --- | --- | --- | --- |\n"
    return header + "".join(rows[action_id] for action_id in sorted(rows))


def contributors_table(counts, names):
    rows = ["| Lugar | Foto | Nome | GitHub | Actions publicadas |\n", "| :---: | :---: | --- | --- | ---: |\n"]
    rank = 0
    previous_count = None
    for login, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        if count != previous_count:
            rank += 1
            previous_count = count
        medal = MEDALS.get(rank, "")
        place = f"{medal} {rank}º" if medal else f"{rank}º"
        profile = f"https://github.com/{login}"
        photo = (f'<a href="{profile}"><img src="{profile}.png?size=48" width="24" height="24" '
                 f'alt="Foto de @{login}"></a>')
        name = markdown_cell(names.get(login, login))
        rows.append(f"| {place} | {photo} | {name} | [@{login}]({profile}) | {count} |\n")
    return "".join(rows)


def read_contributor_names(path):
    if not path.exists() and not path.is_symlink():
        return None
    names = json.loads(regular(path))
    if not isinstance(names, dict) or any(
        not re.fullmatch(LOGIN, login) or login != login.lower()
        or not isinstance(name, str) or not name.strip()
        for login, name in names.items()
    ):
        raise ValueError("contributors.json deve mapear logins em minúsculas para nomes públicos")
    return names


def github_display_name(login):
    try:
        response = subprocess.run(
            ["gh", "api", f"users/{login}", "--jq", ".name // .login"],
            check=True, capture_output=True, text=True, timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        print(f"Aviso: nome público de @{login} indisponível. Usando o login nesta execução.", file=sys.stderr)
        return None
    return " ".join(response.stdout.split()) or login


def replace_readme_tables(original, tables):
    lines = original.splitlines(keepends=True)
    updated = []
    last_end = 0
    for opening, closing, table in tables:
        starts = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == opening]
        ends = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == closing]
        if len(starts) != 1 or len(ends) != 1 or not last_end <= starts[0] < ends[0]:
            raise ValueError("README.md deve conter os blocos catalog-table e contributors-table, nessa ordem")
        updated.extend(lines[last_end:starts[0] + 1])
        updated.extend(("\n", table, "\n"))
        last_end = ends[0]
    updated.extend(lines[last_end:])
    return "".join(updated)


def sync_readme(source, index_path, check, fetch_names=False):
    readme = source / "README.md"
    original = regular(readme).decode("utf-8")
    index = json.loads(regular(index_path))
    table = catalog_table(index)
    counts = Counter(action["author"].lower() for action in index["actions"])
    names_path = source / "contributors.json"
    saved_names = read_contributor_names(names_path)
    names = {login: name for login, name in (saved_names or {}).items() if login in counts}
    if fetch_names:
        for login in sorted(counts.keys() - names.keys()):
            name = github_display_name(login)
            if name is not None:
                names[login] = name
    updated = replace_readme_tables(original, (
        (CATALOG_START, CATALOG_END, table),
        (CONTRIBUTORS_START, CONTRIBUTORS_END, contributors_table(counts, names)),
    ))
    encoded = updated.encode("utf-8")
    if len(encoded) > MAX_FILE_BYTES:
        raise ValueError("README.md gerado excede o limite de 1 MiB")
    if updated == original and names == saved_names:
        print("Tabelas do README sincronizadas com o catálogo.")
        return
    if check:
        diff = difflib.unified_diff(
            original.splitlines(keepends=True), updated.splitlines(keepends=True),
            fromfile="README.md atual", tofile="README.md gerado",
        )
        sys.stderr.writelines(diff)
        if saved_names is None:
            print("Falta gerar contributors.json.", file=sys.stderr)
        elif names != saved_names:
            print("contributors.json contém autores que saíram do catálogo.", file=sys.stderr)
        raise ValueError("as tabelas do README estão fora de sincronia com o índice gerado")
    if names != saved_names:
        names_path.write_bytes(json_bytes(dict(sorted(names.items()))))
    if updated != original:
        readme.write_bytes(encoded)
    print("Tabelas do README atualizadas.")


def version_tuple(version):
    if not isinstance(version, str) or len(version) > MAX_VERSION_LENGTH or not VERSION.fullmatch(version):
        raise ValueError(f"versão semântica inválida: {version!r}")
    return tuple(map(int, version.split(".")))


def readme_sections(text):
    sections = {"": []}
    title = ""
    fence = None
    comment = False
    for line in text.splitlines(keepends=True):
        bare = line.rstrip("\r\n")
        if fence is None and (comment or bare.lstrip().startswith("<!--")):
            comment = "-->" not in bare
            continue
        marker = FENCE.fullmatch(bare)
        if marker:
            sign, tail = marker.groups()
            if fence is None:
                fence = sign
            elif sign[0] == fence[0] and len(sign) >= len(fence) and not tail.strip():
                fence = None
        elif fence is None and (heading := SECTION.fullmatch(bare)):
            title = heading[1]
            if title in REVIEW_SECTIONS and title in sections:
                raise ValueError(f"seção repetida: {title}")
            sections.setdefault(title, [])
            continue
        sections[title].append(line)
    if fence is not None:
        raise ValueError("bloco de código sem fechamento")
    return sections


def readme_field(prelude, field):
    values = [line.strip() for line in prelude if line.startswith(field + ":")]
    if len(values) != 1:
        raise ValueError(f"preencha uma única linha {field}: no README.md")
    return values[0]


def code_block(sections, name, accepted_languages):
    if name not in sections:
        return None
    lines = sections[name][:]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return None
    opening = FENCE.fullmatch(lines[0].rstrip("\r\n"))
    closing = FENCE.fullmatch(lines[-1].rstrip("\r\n"))
    if (len(lines) < 3 or not opening or not closing
            or opening[2].strip() not in accepted_languages
            or closing[2].strip() or closing[1][0] != opening[1][0]
            or len(closing[1]) < len(opening[1])):
        raise ValueError(f"## {name} deve conter um bloco de código no formato esperado")
    for line in lines[1:-1]:
        marker = FENCE.fullmatch(line.rstrip("\r\n"))
        if marker and marker[1][0] == opening[1][0] and len(marker[1]) >= len(opening[1]) and not marker[2].strip():
            raise ValueError(f"## {name} deve conter um único bloco de código")
    code = "".join(lines[1:-1])
    return code.encode() if code.strip() else None


def readme_data(source, action_id):
    sections = readme_sections(source.decode("utf-8"))
    prelude = sections[""]
    author = AUTHOR.fullmatch(readme_field(prelude, "Autor"))
    if not author or author[1].lower() == "seu-usuario":
        raise ValueError("use Autor: [@seu-login](https://github.com/seu-login) com seu login real")
    requirements = readme_field(prelude, "Requisitos").partition(":")[2].strip()
    if not requirements or requirements == "PREENCHER":
        raise ValueError("descreva os requisitos da action na linha Requisitos:")

    history = sections.get("Histórico", [])
    titles = [(i, heading[1]) for i, line in enumerate(history)
              if (heading := HISTORY_TITLE.fullmatch(line.rstrip("\r\n")))]
    if not titles or any(line.strip() for line in history[:titles[0][0]]):
        raise ValueError("inicie ## Histórico com ### X.Y.Z e descreva a versão")
    versions = [version_tuple(version) for _, version in titles]
    if any(current <= previous for current, previous in zip(versions, versions[1:])):
        raise ValueError("liste as versões do histórico da mais nova para a mais antiga")
    for (start, version), end in zip(titles, [i for i, _ in titles[1:]] + [len(history)]):
        if not any(line.strip() for line in history[start+1:end]):
            raise ValueError(f"descreva as mudanças da versão {version}")
        history[start] = f"## {version}\n"
    notes = (f"# Histórico de {action_id}\n\n" + "".join(history).strip() + "\n").encode()
    if len(notes) > MAX_CHANGELOG_BYTES:
        raise ValueError("o histórico excede 32 KiB")
    sample = code_block(sections, "Amostra", {"", "text", "txt"})
    parameters = code_block(sections, "Parâmetros da amostra", {"json"})
    return titles[0][1], author[1], requirements, notes, sample, parameters


def check_entries(source, validator):
    catalog = source / "catalog"
    if catalog.is_symlink() or not catalog.is_dir():
        raise ValueError(f"{catalog}: esperado um diretório regular")
    directories = sorted(catalog.iterdir())
    if not directories:
        raise ValueError("catálogo vazio")
    for entry in directories:
        if entry.is_symlink() or not entry.is_dir() or not ID.fullmatch(entry.name):
            raise ValueError(f"{entry}: esperado um diretório com ID namespace.nome")
        try:
            yield check_entry(entry, validator)
        except (OSError, ValueError) as error:
            raise ValueError(f"{entry.name}: {error}") from error


def check_entry(entry, validator):
    names = {path.name for path in entry.iterdir()}
    if names != SOURCE_FILES:
        raise ValueError("a entrada deve conter action.yaml, role.yaml e README.md")
    action_path = entry / "action.yaml"
    role_path = entry / "role.yaml"
    action, role = regular(action_path), regular(role_path)
    version, author, requirements, notes, sample, parameters = readme_data(
        regular(entry / "README.md"), entry.name,
    )
    with tempfile.TemporaryDirectory(prefix="sc-fixture-") as scratch:
        args = [str(validator), str(action_path), str(role_path)]
        if sample is None and parameters is not None:
            args.append("-")
        for name, data in (("stdout.txt", sample), ("parameters.json", parameters)):
            if data is not None:
                path = Path(scratch) / name
                path.write_bytes(data)
                args.append(str(path))
        validated = subprocess.run(args, capture_output=True, check=False, timeout=30)
        if validated.returncode:
            raise ValueError(validated.stderr.decode("utf-8", errors="replace").strip()
                             or "o validador Go recusou a entrada")
        check = json.loads(validated.stdout)

    if check["id"] != entry.name:
        raise ValueError("o ID em action.yaml deve coincidir com o diretório")
    metadata = {
        "version": version,
        "description": check["description"],
        "effect": check["effect"],
        "requirements": requirements,
        "author": author,
    }
    return entry.name, metadata, action, role, notes, check["sample"].encode(), check["result"], parameters


def git(source, *args):
    return subprocess.check_output(["git", "-C", str(source), *args])


def require_base(source, base):
    if not SHA.fullmatch(base):
        raise ValueError("informe o SHA Git completo da revisão base")
    if base != "0" * 40:
        git(source, "rev-parse", "--verify", f"{base}^{{commit}}")


def check_pr(source, base):
    require_base(source, base)
    if base == "0" * 40:
        raise ValueError("informe o commit base do PR")
    changes = git(source, "diff", "--name-status", "-z", "--no-renames", base, "HEAD")
    parts = changes.decode("utf-8").split("\0")[:-1]
    ids = set()
    for change, path in zip(parts[::2], parts[1::2]):
        segments = path.split("/")
        if (change not in {"A", "M"} or len(segments) != 3 or segments[0] != "catalog"
                or not ID.fullmatch(segments[1]) or segments[2] not in SOURCE_FILES):
            raise ValueError(f"o PR para review deve alterar somente os três arquivos de uma action: {path!r}")
        ids.add(segments[1])
    if len(ids) != 1:
        raise ValueError("envie uma action por PR para review")


def check_versions(source, base, entries):
    require_base(source, base)
    if base == "0" * 40 or not git(source, "ls-tree", "--name-only", base, "--", "catalog"):
        return
    previous_ids = set(git(source, "ls-tree", "--name-only", "-z", f"{base}:catalog").split(b"\0"))
    for action_id, metadata, action, role, notes, *_ in entries:
        if action_id.encode() not in previous_ids:
            continue
        old = f"{base}:catalog/{action_id}"
        previous_files = git(source, "ls-tree", "--name-only", "-z", old).split(b"\0")
        if b"metadata.json" in previous_files:
            previous = json.loads(git(source, "show", f"{old}/metadata.json"))
            old_version, old_requirements = previous["version"], previous["requirements"]
            old_notes = git(source, "show", f"{old}/CHANGELOG.md")
        else:
            old_version, _, old_requirements, old_notes, *_ = readme_data(
                git(source, "show", f"{old}/README.md"), action_id,
            )
        current, previous = version_tuple(metadata["version"]), version_tuple(old_version)
        if current < previous:
            raise ValueError(f"{action_id}: versão {metadata['version']} precede {old_version}")
        removed = history_versions(old_notes) - history_versions(notes)
        if removed:
            versions = ", ".join(sorted(removed, key=version_tuple))
            raise ValueError(f"{action_id}: preserve as versões anteriores no histórico: {versions}")
        changed = (action != git(source, "show", f"{old}/action.yaml")
                   or role != git(source, "show", f"{old}/role.yaml")
                   or metadata["requirements"] != old_requirements)
        if changed and current == previous:
            raise ValueError(f"{action_id}: conteúdo distribuído mudou. Aumente a versão {old_version} no README.")


def history_versions(notes):
    return {heading[1] for line in notes.decode("utf-8").splitlines()
            if (heading := SECTION.fullmatch(line)) and VERSION.fullmatch(heading[1])}


def prepare_directory(directory):
    if directory.exists() and any(directory.iterdir()):
        raise ValueError(f"{directory}: use um diretório de saída vazio")
    directory.mkdir(parents=True, exist_ok=True)


def build(source, tag, directory, validator, base, review_dir):
    if not TAG.fullmatch(tag):
        raise ValueError("a tag deve ser catalog- seguida do SHA Git completo em minúsculas")
    checked = list(check_entries(source, validator))
    if base:
        check_versions(source, base, checked)
    index = {"schema_version": 1, "release": tag, "actions": []}
    for action_id, metadata, action, role, *_ in checked:
        index["actions"].append({
            "id": action_id,
            **metadata,
            "action_sha256": hashlib.sha256(action).hexdigest(),
            "role_sha256": hashlib.sha256(role).hexdigest(),
        })
    encoded = json_bytes(index)
    if len(encoded) > MAX_FILE_BYTES:
        raise ValueError("index.json: excede o limite de 1 MiB")
    prepare_directory(directory)
    if review_dir:
        prepare_directory(review_dir)
    for action_id, metadata, action, role, notes, sample, result, parameters in checked:
        (directory / f"{action_id}.yaml").write_bytes(action)
        (directory / f"{action_id}.role.yaml").write_bytes(role)
        (directory / f"{action_id}.changes.txt").write_bytes(notes)
        if review_dir:
            entry = review_dir / action_id
            fixtures = entry / "fixtures"
            fixtures.mkdir(parents=True)
            (entry / "metadata.json").write_bytes(json_bytes(metadata))
            (entry / "CHANGELOG.md").write_bytes(notes)
            (fixtures / "stdout.txt").write_bytes(sample)
            (fixtures / "expected.json").write_bytes(json_bytes(result))
            if parameters:
                (fixtures / "parameters.json").write_bytes(parameters)
        print(f"{action_id} v{metadata['version']}: amostra {result['status']}")
    (directory / "index.json").write_bytes(encoded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    commands = parser.add_subparsers(dest="command", required=True)
    release = commands.add_parser("build", help="valida e gera os assets da release")
    release.add_argument("tag")
    release.add_argument("directory", type=Path)
    release.add_argument("--validator", type=Path, required=True)
    release.add_argument("--base")
    release.add_argument("--review-dir", type=Path)
    pr = commands.add_parser("check-pr", help="confere se o PR altera somente as fontes de uma action")
    pr.add_argument("base")
    readme = commands.add_parser("sync-readme", help="sincroniza as tabelas do README com o índice validado")
    readme.add_argument("index", type=Path)
    mode = readme.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="confere as tabelas sem gravar arquivos")
    mode.add_argument("--fetch-names", action="store_true", help="consulta nomes públicos ainda ausentes no GitHub")
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args.source.resolve(), args.tag, args.directory, args.validator.resolve(), args.base, args.review_dir)
        elif args.command == "check-pr":
            check_pr(args.source.resolve(), args.base)
        else:
            sync_readme(args.source.resolve(), args.index, args.check, fetch_names=args.fetch_names)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
