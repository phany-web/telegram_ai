"""Fine-tuning dataset builder & exporter (OpenAI & Gemini JSONL) for Academic English."""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Conversation, Message
from app.models.enums import MessageRole, ResponseStyle
from app.services.academic.prompts import build_academic_chat_prompt


class DatasetFormat(StrEnum):
    OPENAI = "openai"
    GEMINI = "gemini"


@dataclass(frozen=True, slots=True)
class TrainingExample:
    user: str
    assistant: str
    system: str | None = None


CURATED_ACADEMIC_EXAMPLES: list[TrainingExample] = [
    TrainingExample(
        user=(
            "Paraphrase this into academic English: A lot of students nowadays use AI "
            "to do their homework really fast, which is kind of bad for learning."
        ),
        assistant=(
            "**1. Standard Academic**\n"
            "An increasing number of students currently rely on artificial intelligence to "
            "complete assignments rapidly, which may have an adverse effect on their "
            "learning outcomes.\n\n"
            "**2. High-Level Academic**\n"
            "The widespread adoption of artificial intelligence tools to expedite academic "
            "coursework may potentially undermine students' deep cognitive engagement and "
            "long-term skill acquisition.\n\n"
            "**3. Key Upgrades**\n"
            "- `a lot of` → `an increasing number of` / `widespread`\n"
            "- `nowadays` → `currently`\n"
            "- `do their homework really fast` → `complete assignments rapidly` / "
            "`expedite academic coursework`\n"
            "- `kind of bad` → `may have an adverse effect on` / "
            "`may potentially undermine` (hedging)"
        ),
    ),
    TrainingExample(
        user=(
            "Check my grammar: The government should invests more money in public "
            "education because it help reduce poverty in long term."
        ),
        assistant=(
            "**Corrected Version**\n"
            "The government should invest more funding in public education because it "
            "helps reduce poverty in the long term.\n\n"
            "**Key Corrections**\n"
            "1. `should invests` → `should invest` — Modal verbs (`should`, `must`, "
            "`can`) are always followed by the base verb.\n"
            "2. `more money` → `more funding` — More formal academic register.\n"
            "3. `it help` → `it helps` — Third-person singular subject (`it`) requires "
            "`-s` in the present simple.\n"
            "4. `in long term` → `in the long term` — Fixed academic prepositional "
            "phrase requires the definite article `the`.\n\n"
            "**Quick Tip**\n"
            "Double-check verb forms immediately after modal verbs and singular "
            "third-person subjects."
        ),
    ),
    TrainingExample(
        user="Explain the difference between 'affect' and 'effect' in Khmer with academic English examples.",
        assistant=(
            "នៅក្នុងភាសាអង់គ្លេសសិក្សា (Academic English) ពាក្យ **affect** និង **effect** "
            "មានតួនាទីខុសគ្នាដូចខាងក្រោម៖\n\n"
            "1. **Affect** (កិរិយាស័ព្ទ / Verb) = ប៉ះពាល់ដល់ / ធ្វើឱ្យផ្លាស់ប្តូរ\n"
            "- *Example*: Climate change significantly **affects** agricultural "
            "productivity in Southeast Asia.\n\n"
            "2. **Effect** (នាម / Noun) = ផលប៉ះពាល់ / លទ្ធផល\n"
            "- *Example*: Climate change exerts a detrimental **effect** on agricultural "
            "productivity.\n\n"
            "**គន្លឹះចងចាំ (Memory Tip)**: **A**ffect = **A**ction (Verb), "
            "**E**ffect = **E**nd result (Noun)។"
        ),
    ),
    TrainingExample(
        user=(
            "Give me an IELTS Academic Task 2 thesis statement for: Some people think "
            "university education should be free for everyone. To what extent do you "
            "agree or disagree?"
        ),
        assistant=(
            "**Strong Band 8+ Thesis Statements**\n\n"
            "1. **Balanced / Partial Agreement**\n"
            "*While making higher education universally free could promote social "
            "mobility, I contend that a targeted scholarship model is more sustainable "
            "because it supports disadvantaged students without overburdening public "
            "finances.*\n\n"
            "2. **Strong Agreement**\n"
            "*I strongly agree that university tuition should be abolished, as equitable "
            "access to higher education not only narrows socioeconomic disparities but "
            "also fosters a more innovative and skilled workforce.*\n\n"
            "**Why these score Band 8+**: Both directly answer *to what extent*, avoid "
            "memorized clichés (like *this essay will discuss*), and clearly preview the "
            "essay's two body-paragraph arguments."
        ),
    ),
    TrainingExample(
        user=(
            "How do I cite a journal article in APA 7th edition? Authors: Sophea Chan "
            "and David Kim, 2024, title: Digital Literacy in Cambodian Higher Education, "
            "journal: Asia-Pacific Education Review, vol 25, issue 2, pages 110-125."
        ),
        assistant=(
            "**In-Text Citations (APA 7th)**\n"
            "- Parenthetical: `(Chan & Kim, 2024)`\n"
            "- Narrative: `Chan and Kim (2024) argue that...`\n\n"
            "**Reference List Entry**\n"
            "Chan, S., & Kim, D. (2024). Digital literacy in Cambodian higher education. "
            "*Asia-Pacific Education Review*, *25*(2), 110–125. "
            "`[Add https://doi.org/... if available]`\n\n"
            "**APA 7th Reminders**: Use sentence case for the article title (capitalize "
            "only the first word, proper nouns like *Cambodian*, and words after a "
            "colon), and italicize the journal title and volume number."
        ),
    ),
    TrainingExample(
        user="What are better academic collocations for 'big problem' and 'do research'?",
        assistant=(
            "**1. Alternatives to `big problem`**\n"
            "- `a pressing issue` — *Rapid urbanization poses a pressing issue for "
            "municipal planners.*\n"
            "- `a formidable challenge` — *Securing clean water remains a formidable "
            "challenge in rural regions.*\n"
            "- `a critical impediment` — *Limited funding represents a critical "
            "impediment to scientific progress.*\n\n"
            "**2. Alternatives to `do research`**\n"
            "- `conduct research` — *The team conducted longitudinal research over five "
            "years.*\n"
            "- `carry out an investigation` — *Scholars carried out an empirical "
            "investigation into sleep deprivation.*\n"
            "- `undertake a study` — *Further studies should be undertaken to validate "
            "these preliminary findings.*"
        ),
    ),
    TrainingExample(
        user=(
            "Evaluate this IELTS Task 1 overview: The graph shows the percentage of "
            "people using internet in three countries from 2000 to 2020. Overall, "
            "internet users increased in all countries and Country A was the highest."
        ),
        assistant=(
            "**Feedback on Your Task 1 Overview (Estimated Band 6.5 → Target Band 8.0)**\n\n"
            "- **Strengths**: You clearly identified the upward trend across all three "
            "countries and highlighted the leader (Country A) without cluttering the "
            "overview with figures.\n"
            "- **Areas to Improve**: Avoid repeating the prompt's phrasing (`the "
            "percentage of people using internet`). Add a bit more precision about the "
            "*rate* of growth or whether the gap narrowed/widened.\n\n"
            "**Band 8+ Upgrade**\n"
            "*Overall, internet penetration experienced a marked upward trajectory across "
            "all three nations over the two-decade period, with Country A consistently "
            "recording the highest proportion of users throughout.*"
        ),
    ),
    TrainingExample(
        user=(
            "How can I make this sentence more hedged and objective? 'Social media "
            "definitely destroys teenagers' mental health.'"
        ),
        assistant=(
            "**Original**: *Social media definitely destroys teenagers' mental health.* "
            "(Too absolute and informal)\n\n"
            "**Hedged Academic Revisions**\n"
            "1. *Excessive social media use **may** exert an adverse impact on "
            "adolescents' mental well-being.*\n"
            "2. *Empirical studies **suggest** a correlation between prolonged social "
            "media exposure and increased anxiety among adolescents.*\n\n"
            "**Why this works**: Replacing `definitely destroys` with tentative verbs "
            "(`may exert`, `suggest`) and replacing `teenagers` with `adolescents` "
            "creates an objective, defensible academic claim."
        ),
    ),
]


def format_example(example: TrainingExample, fmt: DatasetFormat, *, default_system: str) -> dict[str, object]:
    system_text = example.system or default_system
    if fmt == DatasetFormat.OPENAI:
        return {
            "messages": [
                {"role": "system", "content": system_text},
                {"role": "user", "content": example.user},
                {"role": "assistant", "content": example.assistant},
            ]
        }
    return {
        "systemInstruction": {"role": "system", "parts": [{"text": system_text}]},
        "contents": [
            {"role": "user", "parts": [{"text": example.user}]},
            {"role": "model", "parts": [{"text": example.assistant}]},
        ],
    }


async def load_db_examples(db: AsyncSession, *, limit: int = 500) -> list[TrainingExample]:
    """Extract anonymized user/assistant turn pairs from saved conversations."""
    conv_ids = (await db.scalars(select(Conversation.id).order_by(Conversation.id.desc()).limit(limit))).all()
    examples: list[TrainingExample] = []
    for conv_id in conv_ids:
        msgs = (
            await db.scalars(
                select(Message)
                .where(Message.conversation_id == conv_id)
                .order_by(Message.created_at.asc(), Message.id.asc())
            )
        ).all()
        pending_user: str | None = None
        for msg in msgs:
            if msg.role == MessageRole.USER:
                pending_user = msg.content.strip()
            elif msg.role == MessageRole.ASSISTANT and pending_user:
                assistant_text = msg.content.strip()
                if assistant_text:
                    examples.append(TrainingExample(user=pending_user, assistant=assistant_text))
                pending_user = None
    return examples


def export_jsonl(
    examples: list[TrainingExample],
    output_path: Path,
    *,
    fmt: DatasetFormat = DatasetFormat.OPENAI,
    default_system: str | None = None,
) -> int:
    """Write training examples as JSONL ready for OpenAI or Gemini fine-tuning."""
    system_prompt = default_system or build_academic_chat_prompt(ResponseStyle.BALANCED)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        for ex in examples:
            record = format_example(ex, fmt, default_system=system_prompt)
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return len(examples)
