"""Find named materials locally without loading their contents."""

from native import ROOT
from sync import ordinary


def searchable(path):
    if path.name.startswith("."):
        return False
    try:
        ordinary(path)
    except ValueError:  # Links and Windows reparse points are outside this search.
        return False
    return True


def locate(base, name):
    if not name.strip() or name.startswith(".") or any(c in name for c in "/\\:"):
        raise ValueError("Supply one skill name or filename, without a path.")

    def inaccessible(error):
        if not isinstance(error, FileNotFoundError):
            raise error

    ordinary(base)
    from peer.platform import enabled
    from peer.engine import skill_candidates
    from peer.cli import active_skills
    restricted = enabled()
    active = set(active_skills().values()) if restricted else set()
    wanted = name.casefold()
    matches = []
    for folder, dirs, files in base.walk(on_error=inaccessible):
        dirs[:] = [d for d in dirs if searchable(folder / d)]
        for filename in files:
            key = filename.casefold()
            if key == "skill.md":
                named_skill = folder != base and folder.name.casefold() == wanted
                if (restricted or (base/"Skills") in folder.parents) and (named_skill or key == wanted):
                    if restricted and folder/filename not in active:
                        continue
                    eligible = skill_candidates(base, folder.name, "Windows")
                    if len(eligible) != 1 or folder / filename not in eligible:
                        continue
            else:
                named_skill = key == wanted + ".md"
            if key == wanted or named_skill:
                path = folder / filename
                if searchable(path) and path.is_file():
                    matches.append(path)
    if matches:
        return sorted(matches)

    installed = ROOT / ".agents/skills"
    ordinary(installed)
    return sorted(
        skill
        for skill in installed.glob("*/SKILL.md")
        if skill.parent.name.casefold() == wanted
        and searchable(skill.parent)
        and searchable(skill)
        and skill.is_file()
    )
