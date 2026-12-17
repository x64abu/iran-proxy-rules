import ast
import os
import re
from pathlib import Path
from urllib.request import urlopen


UPSTREAM_URL = (
    "https://raw.githubusercontent.com/bootmortis/iran-hosted-domains/"
    "main/src/data/custom_domains.py"
)
LOCAL_PATH = Path("src/data/custom_domains.py")
DOMAIN_KEYS = ("direct", "proxy", "remove")
DOMAIN_PATTERN = re.compile(
    r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)"
    r"(?:\.(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?))*\Z",
    re.IGNORECASE,
)


def parse_domain_lists(source):
    module = ast.parse(source)
    assignment = next(
        (
            node
            for node in module.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "custom_domains"
                for target in node.targets
            )
        ),
        None,
    )
    if assignment is None or not isinstance(assignment.value, ast.Dict):
        raise ValueError("Could not find the custom_domains dictionary")

    domain_lists = {}
    for key, value in zip(assignment.value.keys, assignment.value.values):
        if not isinstance(key, ast.Constant) or key.value not in DOMAIN_KEYS:
            continue
        if not isinstance(value, ast.List):
            raise ValueError(f"custom_domains[{key.value!r}] must be a list")
        domains = []
        for item in value.elts:
            if not isinstance(item, ast.Constant) or not isinstance(item.value, str):
                raise ValueError(f"Invalid entry in custom_domains[{key.value!r}]")
            domain = item.value.lower()
            if not DOMAIN_PATTERN.fullmatch(domain):
                raise ValueError(f"Invalid domain in custom_domains[{key.value!r}]")
            domains.append(domain)
        domain_lists[key.value] = domains

    if "direct" not in domain_lists:
        raise ValueError("custom_domains['direct'] was not found")
    return domain_lists


def add_missing_domains(source, upstream_domains):
    domain_lists = parse_domain_lists(source)
    existing_domains = {
        domain
        for domains in domain_lists.values()
        for domain in domains
    }
    missing = sorted(set(upstream_domains) - existing_domains)
    if not missing:
        return source, []

    module = ast.parse(source)
    assignment = next(
        node
        for node in module.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "custom_domains"
            for target in node.targets
        )
    )
    direct_node = next(
        value
        for key, value in zip(assignment.value.keys, assignment.value.values)
        if isinstance(key, ast.Constant) and key.value == "direct"
    )
    if not isinstance(direct_node, ast.List) or not direct_node.elts:
        raise ValueError("custom_domains['direct'] must be a non-empty list")

    lines = source.splitlines(keepends=True)
    first_item_line = lines[direct_node.elts[0].lineno - 1]
    indentation = re.match(r"\s*", first_item_line).group()
    insertion_index = direct_node.end_lineno - 1
    additions = [f'{indentation}"{domain}",\n' for domain in missing]
    lines[insertion_index:insertion_index] = additions
    return "".join(lines), missing


def main():
    with urlopen(UPSTREAM_URL, timeout=30) as response:
        upstream_source = response.read().decode("utf-8")

    upstream_domains = parse_domain_lists(upstream_source)["direct"]
    source = LOCAL_PATH.read_text(encoding="utf-8")
    updated_source, added_domains = add_missing_domains(source, upstream_domains)

    if added_domains:
        LOCAL_PATH.write_text(updated_source, encoding="utf-8")
        print(f"Added {len(added_domains)} upstream domain(s): {', '.join(added_domains)}")
    else:
        print("No new upstream domains found.")

    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(f"changed={'true' if added_domains else 'false'}\n")


if __name__ == "__main__":
    main()
