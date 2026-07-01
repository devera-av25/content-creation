from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SHORTS_INSTRUCTION = ROOT / "docs" / "chatgpt_project_plan_generator_shorts_instruction.md"


def _instruction_text() -> str:
    return SHORTS_INSTRUCTION.read_text(encoding="utf-8")


class ShortsInstructionContractTest(unittest.TestCase):
    def test_shorts_instruction_is_strictly_shorts_only(self):
        text = _instruction_text()

        self.assertNotIn(
            "Do not generate long-form plans unless the user explicitly overrides the format.",
            text,
        )
        self.assertIn("This template is Shorts-only.", text)

    def test_shorts_instruction_uses_instructional_thumbnail_placeholder(self):
        text = _instruction_text()

        self.assertNotIn('"thumbnail_text": "STILL SCROLLING?"', text)
        self.assertIn('"thumbnail_text": "<topic-specific 1-to-4-word hook>"', text)
        self.assertIn(
            "Never output angle brackets, placeholder text, or the literal phrase",
            text,
        )

    def test_shorts_instruction_schema_documents_optional_beat_text_fields(self):
        text = _instruction_text()

        self.assertIn('"text_policy": "require"', text)
        self.assertIn('"text": "START"', text)
        self.assertIn("visual_beats[].text_policy", text)
        self.assertIn("visual_beats[].text", text)

    def test_shorts_instruction_treats_beat_text_as_broad_visual_value_tool(self):
        text = _instruction_text()

        self.assertIn("visual differentiation between similar scenes", text)
        self.assertIn("modest contextual value is enough", text)
        self.assertIn("not only phone beats", text)
        self.assertIn("signs", text)
        self.assertIn("cards", text)
        self.assertIn("whiteboards", text)
        self.assertIn("packaging", text)
        self.assertIn("doors", text)
        self.assertIn("Exact large readable hand-lettered text:", text)
        self.assertIn("No other text. No labels. No UI.", text)

    def test_shorts_instruction_requires_structured_fields_for_readable_beat_text(self):
        text = _instruction_text()

        self.assertIn(
            "If a beat prompt requests readable text, signs, words, labels, screen copy, clock numerals, card text, whiteboard text, document text, packaging text, or hand-lettered text",
            text,
        )
        self.assertIn('the beat must include `text_policy: "require"` and matching `text`', text)
        self.assertIn('If a beat has `text_policy: "require"`, its prompt must not contain `No text.`', text)
        self.assertIn("If a beat has no text policy, its prompt should not request readable text", text)
        self.assertIn("Intentional text must be short, exact, phone-readable, and contextually tied to the visual beat", text)

    def test_shorts_instruction_allows_medium_shot_cropping_without_full_body_contradiction(self):
        text = _instruction_text()

        self.assertNotIn("When a stick figure appears, show the full figure in frame", text)
        self.assertIn("Use full-body framing by default.", text)
        self.assertIn("A medium shot may intentionally crop below the waist", text)

    def test_shorts_instruction_aligns_final_beat_timing_with_runtime_cap(self):
        text = _instruction_text()

        self.assertNotIn("Never exceed `2` seconds per beat.", text)
        self.assertIn("target 1.5 to 2 seconds per beat", text)
        self.assertIn(
            "The local Storybeat resolver enforces a final maximum hold of 3 seconds per visual beat.",
            text,
        )


if __name__ == "__main__":
    unittest.main()
