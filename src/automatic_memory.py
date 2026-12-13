"""Model-driven extraction and updating of personal memories."""

import json


def automatic_memory(
    user_input,
    *,
    memories_with_importance,
    ollama_chat,
    model,
    importance_levels,
    remember,
    update_memory,
    is_supported_automatic_add,
    normalize_memory_content,
    is_safe_automatic_update,
    is_plausible_conflict,
    set_pending_memory_update
):
    """Extract explicit facts and decide whether to add or update memories."""

    existing_memories = memories_with_importance()

    memory_list = [
        {
            "id": item[0],
            "category": item[1],
            "content": item[2],
            "importance": item[3]
        }
        for item in existing_memories
    ]

    prompt = f"""
You are a careful long-term memory manager.

Analyze ONLY the user's latest message.

EXISTING MEMORIES:
{json.dumps(memory_list, ensure_ascii=False, indent=2)}

Extract useful facts explicitly stated by the user.

Return a JSON object with this format:

{{
    "actions": [
        {{
            "action": "add",
            "existing_id": null,
            "category": "vehicles",
            "content": "User owns a BMW 530e G31",
            "importance": "high"
        }}
    ]
}}

IMPORTANCE LEVELS:

- critical:
  Facts the user explicitly says must never be forgotten,
  or explicitly identifies as critical.

- high:
  Important long-term facts, current vehicles,
  ongoing projects, skills and lasting preferences.

- normal:
  Useful general facts that may help future conversations.

- low:
  Useful but low-priority facts that are unlikely
  to matter often.

RULES:

1. Never invent or guess facts.
2. Never turn questions into facts.
3. Only extract facts explicitly stated about the user.
4. Ignore temporary information.
5. Never save passwords, secrets or credentials.
6. Preserve exact names, models and numbers.
7. Use "add" for a genuinely new fact.
8. Use "update" only when the user explicitly corrects,
   replaces or changes an existing fact.
9. For an update, existing_id MUST be the ID of the
   memory being replaced.
10. Never update a memory just because a new fact is
    related to it.
11. If the user says they sold or replaced something,
    update the corresponding existing memory when clear.
12. If you are uncertain whether a fact replaces an old
    one, do not update it.
13. Do not update memories based on questions or guesses.
14. Do not return an action for an unchanged fact.
15. Every new memory must have one valid importance level.
16. Do not assign critical unless the user explicitly
    identifies the information as critical or says it
    must never be forgotten.
17. Never change the importance of an existing memory
    through an automatic update. Existing importance
    will be preserved by the program.
18. Do not create duplicate memories.
19. Historical interests and activities are separate facts.
    Statements containing "used to" or "previously" do not
    automatically mean an existing fact should be updated.
20. Only update an existing memory when the user explicitly
    corrects or replaces that same fact.
21. Keep extracted facts close to the user's original wording.
    Preserve technical terms, machine names, brands, numbers
    and industry terms exactly.
22. Do not replace the user's technical terminology with
    unrelated synonyms or infer qualifications, job titles,
    materials or project details.
23. When the user describes their profession, skills,
    machinery, work or education, extract useful lasting facts.
24. Combine closely related details from one statement into
    one coherent memory. Do not create a separate memory
    for every noun, machine, industry or technical term.
25. Every extracted fact must be a complete, meaningful
    statement describing the user's relationship to the
    information. Never save isolated words or fragments.
26. Choose categories based on the complete fact:
    - Work and profession
    - Skills and qualifications
    - Vehicles
    - Projects
    - Preferences
    - Hobbies and interests
27. Do not classify a work or profession fact as a
    programming skill simply because it mentions technology.
28. Prefer one comprehensive memory over several fragmented
    memories when the information describes the same subject.

IMPORTANT FACT-EXTRACTION RULE:

Always recognize explicit statements about the user's
personal preferences and lasting personal facts.

Examples include:
- Favorite colors
- Favorite foods
- Favorite numbers
- Preferred programming languages
- Software and technology preferences
- Hobbies and interests

Do not ignore a fact simply because the statement is short.

If the user explicitly states a preference that is not
already saved, create an "add" action with importance
"normal" and an appropriate category.

Example:

User: My favorite color is purple.

Output:
{{
    "actions": [
        {{
            "action": "add",
            "existing_id": null,
            "category": "preferences",
            "content": "User's favorite color is purple",
            "importance": "normal"
        }}
    ]
}}

EXAMPLES:

User: I operate Haas VMCs and make parts for customers
mostly related to medicine, lasers and photonics.

Output:
{{
    "actions": [
        {{
            "action": "add",
            "existing_id": null,
            "category": "work and profession",
            "content": "User operates Haas VMCs and makes parts related to medicine, lasers, and photonics.",
            "importance": "high"
        }}
    ]
}}

User: What car do I own?
Output: {{"actions": []}}

User: I own a BMW 530d E61.
Output:
{{
    "actions": [
        {{
            "action": "add",
            "existing_id": null,
            "category": "vehicles",
            "content": "User owns a BMW 530d E61",
            "importance": "high"
        }}
    ]
}}

User: I sold my BMW 530d and bought a BMW 530e G30.

If memory ID 3 contains "BMW 530d E61", output:
{{
    "actions": [
        {{
            "action": "update",
            "existing_id": 3,
            "category": "vehicles",
            "content": "User owns a BMW 530e G30"
        }}
    ]
}}

Return ONLY valid JSON.

If there are no actions, return:
{{"actions": []}}

USER MESSAGE:
{user_input}
"""

    try:
        response = ollama_chat(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            format="json",
            options={"temperature": 0}
        )

        result = json.loads(
            response["message"]["content"]
        )

        saved = 0
        updated = 0

        # Build a lookup of IDs that currently exist.
        existing_by_id = {
            item[0]: item
            for item in existing_memories
        }

        for item in result.get("actions", []):

            if not isinstance(item, dict):
                continue

            action = item.get("action")
            content = item.get("content")
            category = item.get("category", "general")

            if not isinstance(content, str):
                continue

            content = content.strip()

            if not content:
                continue

            if not isinstance(category, str):
                continue

            category = category.strip().lower()

            if not category:
                category = "general"

            if action == "add":

                if not is_supported_automatic_add(user_input, content):
                    print(
                        "[Memory add skipped] Extracted fact contains "
                        "details not supported by your message.\n"
                    )
                    continue

                importance = item.get(
                    "importance",
                    "normal"
                )

                if not isinstance(importance, str):
                    importance = "normal"

                importance = importance.strip().lower()

                if importance not in importance_levels:
                    importance = "normal"

                if remember(
                    content,
                    category,
                    importance
                ):
                    print(
                        f"[Memory saved] "
                        f"[{importance}] {content}"
                    )
                    saved += 1

            elif action == "update":

                memory_id = item.get("existing_id")

                # Only allow updates to an existing memory.
                if not isinstance(memory_id, int):
                    continue

                old_memory = existing_by_id.get(memory_id)

                if old_memory is None:
                    continue

                old_category = old_memory[1].strip().lower()

                # Do not allow updates across unrelated categories.
                if category != old_category:
                    continue


                # Skip confirmation if the fact is already saved.
                if (
                    normalize_memory_content(old_memory[2])
                    == normalize_memory_content(content)
                ):
                    print(
                        f"[Memory] This fact is already saved: "
                        f"{old_memory[2]}\n"
                    )
                    continue


                # A model-generated update must be confirmed by
                # deterministic checks against the user's actual message.

                if not is_safe_automatic_update(
                    user_input,
                    old_memory[2],
                    content
                ):
                    # Check whether this could be a conflicting value
                    # for the same existing fact.
                    if is_plausible_conflict(
                        user_input,
                        old_memory[2],
                        content
                    ):
                        set_pending_memory_update({
                            "id": memory_id,
                            "category": category,
                            "old_content": old_memory[2],
                            "new_content": content
                        })

                        print(
                            "\nAI: I already have this saved:\n"
                            f"    {old_memory[2]}\n\n"
                            "Your new statement suggests:\n"
                            f"    {content}\n\n"
                            "Should I replace the existing memory? "
                            "Please answer yes or no.\n"
                        )

                        return

                    print(
                        "[Memory update skipped] The message did not "
                        "clearly confirm a correction or replacement. "
                        "The existing memory was preserved.\n"
                    )
                    continue


                # Do not change importance automatically.
                if update_memory(
                    memory_id,
                    content,
                    category
                ):
                    print(
                        f"[Memory updated] "
                        f"{old_memory[2]} -> {content}"
                    )
                    updated += 1

        if saved or updated:
            print(
                f"[Automatic memory] "
                f"Added: {saved}, Updated: {updated}\n"
            )

    except Exception as e:
        print(f"[Memory extraction error] {e}\n")