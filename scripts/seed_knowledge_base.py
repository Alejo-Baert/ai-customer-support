from pathlib import Path

from app import db

KNOWLEDGE_BASE_DIR = Path(__file__).resolve().parent.parent / "knowledge_base"


def parse(path: Path) -> list[tuple[str, str, str]]:
    """Split a Markdown file into (section, title, content), one per '## ' heading."""
    entries = []
    title, lines = None, []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            if title:
                entries.append((path.stem, title, "\n".join(lines).strip()))
            title, lines = line[3:].strip(), []
        elif title:
            lines.append(line)
    if title:
        entries.append((path.stem, title, "\n".join(lines).strip()))
    return entries


for path in sorted(KNOWLEDGE_BASE_DIR.glob("*.md")):
    # Skip headings whose content has not been pasted in yet.
    entries = [e for e in parse(path) if e[2] and not e[2].startswith("<!--")]
    with db.connect() as conn:
        for section, title, content in entries:
            conn.execute(
                """
                insert into knowledge_base (section, title, content)
                values (%s, %s, %s)
                on conflict (section, title) do update
                  set content = excluded.content, updated_at = now()
                """,
                (section, title, content),
            )
    print(f"{path.stem}: {len(entries)} entries")
