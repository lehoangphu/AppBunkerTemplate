# Math Trainer rebuild specification

## Product and screen flow

Math Trainer turns a photographed elementary math exercise into a playful, named skill and five
new practice questions. The starter board is seeded from the seven supplied workbook photos:
rectangle area; order of operations; missing digits in addition/subtraction; smart multiplication and
division; simplifying expressions; a ticket-cost word problem; and reversing operations to find a
number. The original photo is not retained by the application.

The main screen is a searchable mission board with `All skills`, `Still learning` and `Mastered`
filters. Skills can be sorted by recent addition, name or practice count. A child opens a skill,
answers five questions with immediate grading and a concise explanation, then sees a score, stars
and encouragement. A perfect round marks the skill mastered. The fixed bottom bar
keeps Missions and Grown-ups available. Grown-ups can upload/take a photo for AI generation or add a
manually named skill. The dialogs close on backdrop or close button and use native dialog focus
management. The layout uses bounded list scrolling, safe-area padding and reduced-motion support.

## Files and architecture

- `__init__.py`: Flask blueprint, configuration and photo-to-skill generation endpoint.
- `templates/math_trainer/index.html`: app screen and dialogs, extending the common shell.
- `static/math_trainer.css`, `static/math_trainer.js`: responsive UI, search/filter/sort, local skill
  state and question generation/grading.
- `static/icons/icon.svg`: editable calculator-and-spark icon source.
- `static/icons/`: app-specific PNG/ICO browser, install and Apple icon variants.
- No app database tables. Browser `localStorage` key `math-trainer-skills-v1` stores seeded/custom
  skills, generated questions, attempt counts and mastery on that device/browser only.

## Routes

Blueprint prefix: `/math_trainer`.

| Method and path | Parameters | Responses |
|---|---|---|
| `GET /math_trainer` and `/math_trainer/` | None | `200` HTML. Both use `strict_slashes=False`. |
| `GET /math_trainer/config` | None | `200` JSON: `enabled`, `imageSkillGeneration`, `maxImageBytes`. |
| `POST /math_trainer/api/skills/generate` | `multipart/form-data`, field `image`; image MIME type and at most 8 MiB | `200` JSON `{name, concept, questions}` with exactly five `{prompt, answer, explanation}` entries; `400` missing photo; `413` too large; `415` non-image; `502` provider/response failure; `503` AI capability disabled. |
| `GET /math_trainer/manifest.webmanifest` | None | `200` manifest from shared PWA route; unknown slug is `404`. |
| `GET /math_trainer/static/icons/<asset>` | Asset path | Flask blueprint static response, including icon family. |

The photo endpoint reads Azure OpenAI Luna credentials on the server only and calls the configured
v1 Responses endpoint using `model` and `input` plus an inline image. The service output is parsed
and constrained to five questions. Provider errors and invalid output are logged server-side and
returned as a kid-safe retry message; credentials and provider response details are not returned.

## Configuration and degradation

- `AZURE_OPENAI_LUNA_ENDPOINT`, `AZURE_OPENAI_LUNA_KEY`, and
  `AZURE_OPENAI_LUNA_DEPLOYMENT` enable photo skill generation only when all are present. These
  variables are already documented in the root `.env.example` configuration index.
- `/config` remains successful without credentials and reports `imageSkillGeneration: false`.
- If AI is unavailable, seeded and manually named skills remain usable; photo generation returns
  `503` with a useful message. Provider/network/parse failures return `502` and leave the photo
  available for retry.
- The main Flask process can render without optional credentials. No database capability is used.

## Known gaps

- Skills and progress are local to one browser and are not synced across devices or parent/child
  accounts; clearing site storage removes them.
- A manually named skill gets five generated questions from the parent-selected practice style. The
  selected style may not match every detail in the parent-entered concept; use a photo for AI-created
  concept-specific questions.
- AI vision and question quality depend on the configured model/deployment; no OCR confidence review
  is exposed, so a parent should review the returned skill name/concept before relying on it.
- The browser does not preserve the source photo or send it anywhere except the configured AI
  endpoint during generation.
