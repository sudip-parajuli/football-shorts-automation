"""Grounded graphic briefs built from the words being narrated."""
import re


def scoreline(text):
    """Extract one explicit winner / opponent / score from spoken facts.

    Do not invent or reorder teams on a guessed result. Match a conservative
    grammar and only render values present verbatim in the sentence.
    """
    m=re.search(r"^([A-Z][\w.'’ -]{1,35}?) (?:beat|defeated) ([A-Z][\w.'’ -]{1,35}?) (\d{1,2})[-–](\d{1,2})(?:\s|[.!?,]|$)",str(text).strip())
    if not m or int(m[3])<=int(m[4]): return None
    return [m[1],m[2]],f"{m[3]}-{m[4]}"

def graphic_brief(text):
    text = re.sub(r"[*_`]", "", str(text)).strip()
    words = text.split()
    if not words:
        raise ValueError("An editorial graphic requires narration")
    lower = text.lower()
    label = "THE STORY"
    if re.search(r"\b(board|manager|coach|vote|summit|sack|decision)\b", lower):
        label = "THE DECISION"
    elif re.search(r"\b(squad|selection|call.up|selected|injury|injured)\b", lower):
        label = "SQUAD WATCH"
    elif re.search(r"\b(transfer|contract|signing|agent|deal)\b", lower):
        label = "THE DEAL"
    elif re.search(r"\b(goal|goals|score|scored|match|won|win)\b", lower):
        label = "MATCHROOM"
    number = re.search(r"(?<!\w)(?:[£€$])?\d+(?:[.,:]\d+)*(?:%|m|bn)?(?!\w)", text)
    layout = "number" if number else "statement"
    if re.search(r"\b(if|whether|decide|decision|vote)\b", lower):
        layout = "decision"
    # All displayed factual text is a contiguous excerpt from this narration.
    detail = text
    actors = []
    for match in re.finditer(r"\b(board|manager|coach|club|fans|player|squad)\b", text, re.I):
        actor = match.group()
        identity = lambda value: 'coach' if value.casefold() in ('coach','manager') else value.casefold()
        if identity(actor) not in {identity(value) for value in actors}:
            actors.append(actor)
    status = re.search(r"\b(not announced|not confirmed|pending|discussion|discussing|vote|reported)\b", text, re.I)
    motif = ''
    for name, pattern in (
        ('contract', r'\b(contract|contracts|agreement|signing)\b'),
        ('trophy', r'\b(trophy|trophies|silverware|champion|champions|prize)\b'),
        ('calendar', r'\b(annually|annual|biennial|every two years|every year|schedule|deadline|calendar|season|retirement|retirements|farewell)\b'),
        ('host', r'\b(host|hosts|hosting|hosted|host cities|host nations|capital)\b'),
        ('tournament', r'\b(tournament|tournaments|world cup|championship|championships|competition|competitions)\b'),
        ('stadium', r'\b(stadium|stadiums|stands|crowd|fans|supporters)\b'),
        ('tactics', r'\b(formation|formations|pressing|offside trap|tactical|tactics)\b'),
        ('recovery', r'\b(injury|injured|recovery|rehabilitation)\b'),
        ('passing', r'\b(pass|passes|passing|backpass|backpasses)\b'),
    ):
        if re.search(pattern, lower):
            motif = name
            break
    return {
        "motif": motif,
        "layout": layout,
        "label": label,
        "headline": " ".join(words[:7]),
        "detail": detail,
        "focus": number.group() if number else "",
        "actors": actors[:2],
        "status": status.group() if status else "",
    }


# Curated explanatory compositions, not arbitrary generic icons. The content
# predicates require the underlying concepts in the actual story, not just a
# coincidentally similar keyword or visual prompt.
SUBSTANTIVE_MOTIFS = {'playoff-path', 'playoff-seeded', 'playoff-selection', 'playoff-final', 'academy-path', 'academy-staff', 'academy-value', 'eligibility-two-paths',
                       }
STORY_MOTIFS = {'playoff-path', 'playoff-seeded', 'playoff-selection', 'playoff-final', 'academy-path', 'academy-staff', 'academy-value', 'eligibility-two-paths'}

def topic_text(value):
    return re.sub(r'[^a-z0-9]+', ' ', str(value).lower()).strip()

def concept_motif(text, story_context=''):
    local, story = topic_text(text), topic_text(story_context or text)
    # Require both factual branches in the same narrated clause, not simply the club name.
    if ('athletic' in story and 'basque' in story and 'birth' in local and 'territor' in local and 'or training' in local and 'academy' in local):
        return 'eligibility-two-paths'
    if re.search(r'\bplay offs?\b|\bplayoffs?\b', story) and 'semi final' in story and 'final' in story and any(term in story for term in ('qualif', 'berth')):
        if 'twelve teams' in local and 'nations league' in local:
            return 'playoff-selection'
        if 'winners' in local and 'final' in local and ('berth' in local or 'qualif' in local):
            return 'playoff-final'
        if all(term in story for term in ('top ranked', 'fourth ranked', 'second', 'third', 'single leg')):
            return 'playoff-seeded'
        return 'playoff-path'
    if re.search(r'\byouth academ(?:y|ies)\b', story) and 'first team' in story:
        if all(term in local for term in ('coach', 'scout', 'analyst')):
            return 'academy-staff'
        if 'transfer cost' in local and 'competitiveness' in local:
            return 'academy-value'
        return 'academy-path'
    return ''

CONCEPT_HEADLINES = {
    'playoff-path':'The route to qualification', 'playoff-selection':'Who earns a play-off place?', 'playoff-final':'Win the final, qualify', 'playoff-seeded':'How a play-off path works',
    'academy-path':'From academy to first team', 'academy-staff':'The development team',
    'academy-value':'Why clubs invest in academies',
    'eligibility-two-paths':'Two routes to eligibility',
}
