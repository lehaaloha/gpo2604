class ResumeSectionizer:
    SECTION_HEADERS = {
        "experiences": ["опыт работы", "опыт"],
        "skills": ["навыки", "ключевые навыки"],
        "education": ["образование"],
        "about": ["обо мне", "о себе"],
        "projects": ["проекты", "pet-проекты"],
        "languages": ["языки"],
        "additional": ["дополнительно"],
        "hobbies": ["хобби"],
    }

    def _normalize(self, line: str) -> str:
        return line.strip().lower().rstrip(":").strip()

    def _find_header(self, line: str):
        normalized = self._normalize(line)

        for section, variants in self.SECTION_HEADERS.items():
            for variant in variants:
                if normalized == variant:
                    return section, ""

                if normalized.startswith(variant + ":"):
                    rest = line.split(":", 1)[1].strip()
                    return section, rest

        return None, None

    def split(self, text: str) -> dict[str, str]:
        sections = {}
        current = "header"

        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue

            section, rest = self._find_header(line)

            if section is not None:
                current = section
                sections.setdefault(current, [])
                if rest:
                    sections[current].append(rest)
            else:
                sections.setdefault(current, []).append(line)

        return {
            name: "\n".join(lines)
            for name, lines in sections.items()
        }

if __name__ == "__main__":
    from pathlib import Path

    text = Path("data/resumes/test_021.txt").read_text(encoding="utf-8")

    for name, content in ResumeSectionizer().split(text).items():
        print(f"[{name}]\n{content}\n")