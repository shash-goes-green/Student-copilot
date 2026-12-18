"""Frozen for migration 0011. Version changes with a new backfill."""
import re
from uuid import NAMESPACE_URL, uuid5

GROUPS = {
    "Programming": {
        "python": ("Python", "Python3"), "java": ("Java",),
        "javascript": ("JavaScript", "JS"), "typescript": ("TypeScript", "TS"),
        "c": ("C",), "cpp": ("C++", "CPP"),
    },
    "Frontend": {
        "react": ("React", "ReactJS", "React.js"), "nextjs": ("Next.js", "NextJS"),
        "html": ("HTML", "HTML5"), "css": ("CSS", "CSS3"),
        "tailwind": ("Tailwind", "Tailwind CSS", "TailwindCSS"),
    },
    "Backend": {
        "fastapi": ("FastAPI",), "flask": ("Flask",), "django": ("Django",),
        "spring-boot": ("Spring Boot", "SpringBoot"), "express": ("Express", "Express.js", "ExpressJS"),
    },
    "Databases": {
        "postgresql": ("PostgreSQL", "Postgres"), "mongodb": ("MongoDB", "Mongo"),
        "mysql": ("MySQL",), "redis": ("Redis",), "sql": ("SQL",),
    },
    "DevOps": {
        "docker": ("Docker",), "kubernetes": ("Kubernetes", "K8s"), "jenkins": ("Jenkins",),
        "github-actions": ("GitHub Actions",), "git": ("Git",),
    },
    "AI/ML": {
        "nlp": ("NLP", "Natural Language Processing"), "pytorch": ("PyTorch",),
        "scikit-learn": ("scikit-learn", "sklearn", "scikit learn"), "tensorflow": ("TensorFlow",),
    },
}
CATALOG = {
    slug: dict(id=uuid5(NAMESPACE_URL, "urn:skill:" + slug), slug=slug, category=category,
               name=name, aliases=aliases)
    for category, skills in GROUPS.items() for slug, (name, *aliases) in skills.items()
}
LOOKUP = {word.lower(): slug for slug, row in CATALOG.items()
          for word in [row["name"], *row["aliases"]]}
TOKEN = re.compile(r"(?<![\w.])(?:" + "|".join(map(re.escape, sorted(LOOKUP, key=len, reverse=True)))
                   + r")(?![\w+#])", re.I)
REQUIRED = re.compile(r"\b(required|must(?:[- ]have)?|mandatory|essential|minimum qualifications)\b", re.I)
PREFERRED = re.compile(r"\b(preferred|optional|bonus|(?:nice|good)[- ]to[- ]have|a plus|desirable)\b", re.I)
UNCLEAR = re.compile(r"\b(not|no|without|or|either|one of|any of)\b", re.I)
RANK = {"mentioned": 0, "preferred": 1, "required": 2}


def priority(text, fallback):
    if UNCLEAR.search(text):
        return "mentioned"
    if PREFERRED.search(text):
        return "preferred"
    if REQUIRED.search(text):
        return "required"
    return fallback


def terms(text):
    for match in TOKEN.finditer(text):
        word = match.group()
        tail = text[match.end():]
        if word.lower() == "c" and (word != "C" or tail.startswith("-")):
            continue
        if word.lower() in ("react", "express") and re.match(
                r"\s+(to|interest|your|themselves|yourself|ideas|clearly)\b", tail, re.I):
            continue
        yield LOOKUP[word.lower()]


def extract(title, description):
    """Keep one exact source line per skill, preferring the strongest explicit cue."""
    found = {}
    for source, body in (("title", title), ("description", description)):
        section = "mentioned"
        for number, original in enumerate(body.splitlines(), 1):
            line = original.strip(" #*\t•-")
            if not line:
                continue
            heading, separator, rest = line.partition(":")
            context = section
            if len(heading) <= 75 and not TOKEN.search(heading):
                label = priority(heading, "mentioned")
                if separator or label != "mentioned" or heading.lower() in (
                        "requirements", "qualifications", "responsibilities", "benefits",
                        "about us", "what we offer", "our stack", "skills", "what you'll do"):
                    if heading.lower() in ("requirements", "qualifications", "skills & requirements"):
                        label = "required"
                    if not rest.strip():
                        section = label
                        continue
                    context = label
            for clause in re.split(r";|[()]|(?<=[.!?])\s+", line):
                if not TOKEN.search(clause):
                    continue
                default = priority(clause, context)
                # Separate mixed lists such as "Python required, React preferred".
                mixed = REQUIRED.search(clause) and PREFERRED.search(clause)
                for part in re.split(r",|\bbut\b", clause) if mixed else [clause]:
                    level = priority(part, context) if mixed else default
                    for slug in terms(part):
                        if slug not in found or RANK[level] > RANK[found[slug]["priority"]]:
                            found[slug] = dict(priority=level, original_text=original,
                                               source=source, line=number)
    return found
