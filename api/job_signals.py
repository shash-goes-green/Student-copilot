"""Extract limited, explainable clues from public job text. Never decide overall eligibility."""
import re

INTERNSHIP = re.compile(r"\b(?:interns?|internships?)\b", re.I)
ENTRY = re.compile(r"\b(?:freshers?|entry[- ]level|(?:new|recent|fresh) grad(?:uate)?s?|graduate trainee|campus hire)\b", re.I)
FRESHERS = re.compile(r"\b(?:freshers? (?:are )?(?:welcome|eligible|can apply)|open to (?:freshers|new graduates)"
                      r"|experience\s*:\s*freshers?)\b", re.I)
LEVEL_RANGE = re.compile(
    r"(?:\bexperience\s*:\s*(?:freshers?\s*\(?)?|^(?=0\s*(?:[-–—]|to)))"
    r"(?<![\d.])\d{1,2}\s*(?:years?|months?)?\s*(?:[-–—]|to)\s*\d{1,2}\s*(?:years?|yrs?|months?)\b", re.I)
EXPERIENCE = re.compile(
    r"\b(?:no (?:prior |previous )?(?:work )?experience (?:is )?(?:required|needed)|"
    r"(?:(?:at least|minimum(?: of)?) )?(?<![\d.])\d{1,2}(?:\.\d)?"
    r"(?:\s*(?:[-–—]|to)\s*\d{1,2})?\s*\+?\s*(?:years?|yrs?|months?)['’]?"
    r"(?: of)?(?: [\w/-]+){0,4} experience)\b", re.I)
YEAR = r"20[1-4]\d"
COHORT = rf"{YEAR}(?:\s*(?:[-–—,/&]|or|and|to)\s*{YEAR}){{0,5}}"
GRADUATION = re.compile(
    rf"\b(?:(?:class of|batch(?:es)?(?: of)?|graduation year|graduating (?:in|in the year)|"
    rf"graduat(?:ed|es?) in|year of graduation)\s*[:\-]?\s*({COHORT})|"
    rf"({COHORT})\s+(?:batch(?:es)?|graduates?|pass[- ]?outs?))\b", re.I)
MODE = re.compile(r"\b(?:remote|hybrid|on[- ]?site|work from (?:home|office)|in[- ]office)\b", re.I)
MODE_CONTEXT = re.compile(
    r"\b(?:(?:work (?:mode|model|arrangement)|workplace type|location)\s*[:\-]\s*"
    r"(?:remote|hybrid|on[- ]?site)|(?:fully |100% )?remote (?:role|position|job|internship)|"
    r"(?:hybrid|on[- ]?site) (?:role|position|job|work model|internship)|"
    r"work (?:on[- ]?site|remotely|from (?:home|office)))\b", re.I)
PAYMENT = re.compile(
    r"\b(?:pay(?:ment of)? (?:a |an |the )?(?:registration|application|training|processing|interview|joining) fees?"
    r"|(?:application fee|registration fee|refundable deposit|security deposit) (?:is )?required"
    r"|pay (?:us )?(?:to apply|for (?:an )?interview))\b", re.I)
SECRET = re.compile(
    r"\b(?:share|send|provide|submit|disclose)\s+(?:(?:your|the|a|an|us|with|bank|banking|account|login|email) ){0,4}"
    r"(?:otp|one[- ]time (?:password|code)|password|bank pin|upi pin|cvv)\b", re.I)


def workplace(text):
    found = set()
    for match in MODE.finditer(text.lower().replace("work remotely", "remote")):
        word = match.group()
        found.add("remote" if word in ("remote", "work from home") else
                  "hybrid" if word == "hybrid" else "onsite")
    return found


def extract(posting):
    title = posting.title + " " + (posting.employment_type or "")
    stage = "internship" if INTERNSHIP.search(title) else "entry" if ENTRY.search(title) else None
    stage_text = title.strip() if stage else None
    labels = title + " " + (posting.location or "")
    modes = workplace(labels)
    warnings, years, evidence, experience = {}, set(), [], []
    lines = [posting.title, posting.experience or "", *re.split(r"\n|(?<=[.!?])\s+", posting.description)]
    for line in lines:
        line = " ".join(line.split())
        if not line:
            continue
        fresher = FRESHERS.search(line)
        if not stage and fresher and not re.search(r"\b(?:not|no)\b", line[:fresher.start()], re.I):
            stage, stage_text = "entry", fresher.group()
        level_range = LEVEL_RANGE.search(line.lstrip("•*- "))
        if level_range and not EXPERIENCE.search(line):
            phrase = level_range.group().strip()
            if len(experience) < 3 and phrase not in experience:
                experience.append(phrase)
        for match in EXPERIENCE.finditer(line):
            phrase = match.group()
            tail = re.match(r" (?:is )?(?:preferred|a plus|desirable|optional|not required)\b", line[match.end():], re.I)
            phrase += tail.group() if tail else ""
            if len(experience) < 3 and phrase not in experience:
                experience.append(phrase)
        for match in GRADUATION.finditer(line):
            if re.search(r"\b(?:before|after|onwards|not|excluding|or (?:later|earlier|above|below))\b", line, re.I):
                continue
            cohort = match[1] or match[2]
            values = [int(y) for y in re.findall(YEAR, cohort)]
            if len(values) == 2 and re.search(r"[-–—]|\bto\b", cohort, re.I):
                if not 0 <= values[1] - values[0] <= 10:
                    continue
                values = range(values[0], values[1]+1)
            years.update(values)
            if len(evidence) < 3 and match.group() not in evidence:
                evidence.append(match.group())
        for match in MODE_CONTEXT.finditer(line):
            if not re.search(r"\b(?:no|not|isn't|cannot)\b", line[max(0, match.start()-25):match.start()], re.I):
                modes.update(workplace(match.group()))
        for kind, pattern in (("payment", PAYMENT), ("credentials", SECRET)):
            for match in pattern.finditer(line):
                prefix = re.split(r"[.!?;]", line[:match.start()])[-1]
                if re.search(r"\b(?:never|not|no|don't|won't|doesn't|cannot|avoid|beware)\b", prefix, re.I):
                    continue
                warnings.setdefault(kind, match.group())
    if not stage and not re.search(r"\b(?:senior|lead|principal|staff|director)\b", posting.title, re.I):
        for phrase in experience:
            if re.match(r"^(?:no |(?:experience\s*:\s*)?0\s*(?:[-–—]|to))", phrase, re.I):
                stage, stage_text = "entry", phrase
                break
    structured = posting.workplace_type
    mode = structured if structured in ("remote", "hybrid", "onsite") else (
        next(iter(modes)) if len(modes) == 1 else None)
    return dict(stage=stage, stage_text=stage_text, workplace=mode, experience=experience, years=sorted(years),
                graduation_text=evidence, warnings=warnings)


def for_student(signals, year):
    data = signals or dict(stage=None, workplace=None, experience=[], years=[], graduation_text=[], warnings={})
    check = "unknown"
    if year and data["years"]:
        check = "listed" if year in data["years"] else "not_listed"
    return dict(data, year_check=check)
