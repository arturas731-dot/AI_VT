
"""Validation helpers for automatic personal-memory extraction and updates."""

import re


# Automatic updates require an explicit signal from the user's message.
UPDATE_SIGNAL_PATTERNS = [
    r"\bactually\b",
    r"\bcorrection\b",
    r"\bi was wrong\b",
    r"\bthat was wrong\b",
    r"\bno longer\b",
    r"\bnot anymore\b",
    r"\bsold\b",
    r"\breplaced?\b",
    r"\bswitched?\b",
    r"\bchanged?\b",
    r"\binstead\b",
    r"\bnow\s+(?:own|drive|have)\b",
]


UPDATE_STOP_WORDS = {
    "user", "owns", "own", "building", "build", "local", "assistant",
    "using", "use", "uses", "project", "the", "and", "is", "are",
    "was", "were", "has", "have", "had", "with", "for", "from",
    "that", "this", "into", "now", "not", "no", "longer", "actually",
    "instead", "sold", "bought", "changed", "change", "replaced",
    "replace", "switched", "switch", "previous", "correct",
    "correction", "wrong", "used", "to", "a", "an", "i", "it",
    "its", "of", "on", "in", "at", "by", "my", "me",
}


MEMORY_TEMPLATE_WORDS = {
    "favorite", "favourite", "color", "colour", "number",
    "prefer", "prefers", "preferred",
    "like", "likes", "love", "loves",
    "own", "owns", "owned",
    "user"
}


def normalize_memory_content(text):
    """Normalize text to compare memory facts consistently."""

    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)

    return " ".join(text.split())


def _meaningful_tokens(text):
    """Return distinctive tokens, excluding common sentence words."""

    tokens = set(re.findall(r"[a-z0-9]+", text.lower()))

    return {
        token for token in tokens
        if len(token) >= 3 and token not in UPDATE_STOP_WORDS
    }


def _automatic_fact_tokens(text):
    """Normalize simple plural and verb-form variations for fact validation."""

    tokens = _meaningful_tokens(text)
    normalized = set(tokens)

    for token in tokens:
        if (
            len(token) > 3
            and token.endswith("s")
            and not token.endswith("ss")
        ):
            normalized.add(token[:-1])

    return normalized


def is_supported_automatic_add(user_input, new_content):
    """
    Reject unsupported facts and isolated fragments.

    Allow simple plural and third-person singular variations.
    """

    source_tokens = _meaningful_tokens(user_input)
    fact_tokens = _meaningful_tokens(new_content)

    detail_tokens = fact_tokens - MEMORY_TEMPLATE_WORDS

    if not detail_tokens:
        return False

    # Require a meaningful relationship or action.
    relationship_pattern = (
        r"\b(?:is|are|was|were|has|have|owns?|owned|"
        r"operates?|uses?|works?|worked|builds?|develops?|"
        r"creates?|prefers?|likes?|liked|loves?|enjoys?|"
        r"enjoyed|studies?|speaks?|knows?|drives?|makes?|"
        r"manufactures?|learned|previously|used)\b"
    )

    if not re.search(
        relationship_pattern,
        new_content,
        flags=re.IGNORECASE
    ):
        return False

    def token_is_supported(token):
        if token in source_tokens:
            return True

        # Allow third-person singular and plural variations.
        if len(token) > 3 and token.endswith("s"):
            if token[:-1] in source_tokens:
                return True

        # Allow singular forms when the source uses a plural.
        return any(
            len(source_token) > 3
            and source_token.endswith("s")
            and source_token[:-1] == token
            for source_token in source_tokens
        )

    return all(
        token_is_supported(token)
        for token in detail_tokens
    )


def is_safe_automatic_update(user_input, old_content, new_content):
    """
    Allow an automatic update only when the user's message:
    1. contains an explicit correction/replacement signal;
    2. refers to at least two distinctive parts of the old fact;
    3. explicitly supports at least two distinctive parts of the new fact.

    If any check fails, preserve the old memory.
    """

    has_update_signal = any(
        re.search(pattern, user_input, flags=re.IGNORECASE)
        for pattern in UPDATE_SIGNAL_PATTERNS
    )

    if not has_update_signal:
        return False

    user_tokens = _meaningful_tokens(user_input)
    old_tokens = _meaningful_tokens(old_content)
    new_tokens = _meaningful_tokens(new_content)

    old_fact_matches = len(user_tokens & old_tokens)
    new_fact_matches = len(user_tokens & new_tokens)

    return old_fact_matches >= 2 and new_fact_matches >= 2


def is_plausible_conflict(user_input, old_content, new_content):
    """
    Detect a possible change to an existing fact without
    assuming that the user intended to replace it.
    """

    user_tokens = _meaningful_tokens(user_input)
    old_tokens = _meaningful_tokens(old_content)
    new_tokens = _meaningful_tokens(new_content)

    shared_tokens = old_tokens & new_tokens
    new_fact_matches = user_tokens & new_tokens

    # The old and new facts must describe the same subject,
    # and the user's message must support the proposed new fact.
    return (
        len(shared_tokens) >= 2
        and len(new_fact_matches) >= 2
    )


def should_extract_memory(user_input):
    """Determine whether a message may contain a lasting personal fact."""

    text = user_input.strip().lower()

    if not text:
        return False

    # Explicit memory requests should always be processed.
    if re.search(r"\bremember that\b", text):
        return True

    # Skip obvious questions.
    question_starts = (
        "what ", "what's ", "who ", "when ", "where ",
        "why ", "how ", "can you ", "could you ",
        "would you ", "do you ", "does ", "did you ",
        "is ", "are ", "tell me ", "show me "
    )

    if "?" in text or text.startswith(question_starts):
        return False

    # Look for statements that may describe lasting personal facts.
    memory_patterns = [
        r"\bmy\b",
        r"\bmine\b",
        r"\bi(?:'m| am| have|'ve| own| drive| operate| prefer| like| love| use| work| study| build| live| bought| sold| know| learned| speak| enjoy)\b",
        r"\bwe(?:'re| are| use| build| work)\b",
        r"\bour\b",
        r"\b(favorite|favourite|prefer|previously owned|currently own)\b",
        r"\b(working on|building|developing|creating)\b"
    ]

    if any(re.search(pattern, text) for pattern in memory_patterns):
        return True

    # Longer statements may contain useful facts without personal pronouns.
    return len(text.split()) >= 12
