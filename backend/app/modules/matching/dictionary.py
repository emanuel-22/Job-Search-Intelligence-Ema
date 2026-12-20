"""Skill and role lookup on folded text (lowercase, no accents).

All aliases are compiled into one alternation regex, so scanning a long posting is a single
pass. Word boundaries accept symbols that belong to names ("c#", "c++", "node.js", ".net").
"""

import re
from dataclasses import dataclass
from functools import cached_property

from app.modules.discovery.normalize import fold
from app.modules.matching.config import SkillsConfig

# A name starts/ends where no letter, digit or name symbol touches it.
_LEFT = r"(?<![\w+#.])"
_RIGHT = r"(?![\w+#])"


_AWAY_FROM = re.compile(r"\b(?:mas que|en lugar de|antes que|rather than|instead of)\b")


@dataclass(frozen=True)
class SkillHit:
    skill: str  # canonical name
    matched: str  # the folded text that matched


class Dictionary:
    def __init__(self, config: SkillsConfig) -> None:
        self.config = config
        self.family_of = {name: entry.family for name, entry in config.skills.items()}
        self._alias_owner: dict[str, str] = {}
        for name, entry in config.skills.items():
            for alias in entry.aliases:
                self._alias_owner.setdefault(fold(alias), name)
        self._role_patterns = {
            family: [re.compile(p) for p in role.title_patterns]
            for family, role in config.roles.items()
        }

    @cached_property
    def _skill_regex(self) -> re.Pattern[str]:
        # Longest aliases first so "ruby on rails" wins over "ruby".
        aliases = sorted(self._alias_owner, key=len, reverse=True)
        body = "|".join(re.escape(a) for a in aliases)
        return re.compile(f"{_LEFT}(?:{body}){_RIGHT}")

    def find_skills(self, text: str) -> list[SkillHit]:
        """Canonical skills mentioned in `text`, in order of first appearance, without repeats."""
        hits: list[SkillHit] = []
        seen: set[str] = set()
        for match in self._skill_regex.finditer(fold(text)):
            name = self._alias_owner[match.group(0)]
            if name not in seen:
                seen.add(name)
                hits.append(SkillHit(name, match.group(0)))
        return hits

    def role_families(self, text: str) -> list[str]:
        """Role families whose title patterns appear in `text`, most specific first.

        Families are checked in the configured order, so "QA Engineer" is `qa` before the
        generic `software_engineering`.
        """
        folded = fold(text)
        return [
            f
            for f, patterns in self._role_patterns.items()
            if any(p.search(folded) for p in patterns)
        ]

    def primary_role(self, title: str) -> str | None:
        families = self.role_families(title)
        return families[0] if families else None

    def goal_avoided_families(self, goal: str | None) -> set[str]:
        """Role families the goal moves away from (named after "más que" / "rather than")."""
        if not goal:
            return set()
        parts = _AWAY_FROM.split(fold(goal), maxsplit=1)
        if len(parts) < 2:
            return set()
        return self._families_in(parts[1]) - self.goal_families(goal)

    def goal_families(self, goal: str | None) -> set[str]:
        """Role families named in a free-text professional goal.

        Text after "más que" / "rather than" / "instead of" is what the person moves away
        from, so it never counts as alignment.
        """
        if not goal:
            return set()
        return self._families_in(_AWAY_FROM.split(fold(goal), maxsplit=1)[0])

    def _families_in(self, folded: str) -> set[str]:
        found = {
            family
            for family, role in self.config.roles.items()
            if any(fold(k) in folded for k in role.goal_keywords)
        }
        return found | set(self.role_families(folded))

    def label(self, family: str) -> str:
        role = self.config.roles.get(family)
        return role.label if role else family
