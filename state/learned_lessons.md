# Learned lessons (written by the system, D-89)

Rules the system wrote itself from its fixing agent's repeated fixes (src/learning.py). The writers, the
editor, the fixer and the agent read them with rules/editor_lessons.md. Claude reports new ones at every
"yükle"; a wrong one is marked withdrawn there with the reason, never silently deleted.

## 2026-12-20 - Check made illustrations for real logos before choosing them (learned by the system)
- **What happened:** The fixing agent swapped illustration candidates that carried a real company logo (an Apple mark on a laptop or phone, a play button) or a currency symbol in toat, aucert, voyager, klex-bots, chatgpt-help and openai. (seen in: 2026-12-06_toat, 2026-12-14_aucert, 2026-12-15_voyager, 2026-12-16_klex-bots, 2026-12-18_chatgpt-help, 2026-12-19_openai)
- **Rule:** Before an illustration becomes proof or a shot, zoom in on every device, badge and icon for real brand logos, play buttons, currency symbols and invented text. Pick the candidate without them. If every candidate has one, drop the topic. Do not name specific apps in text unless a picture shows them.

## 2026-12-25 - One picture: set plan proof and shots to 0, never -1 (learned by the system)
- **What happened:** In google (12-01), google-gemini (12-01) and suno (12-24), the topic had only one candidate picture, and plan.json gave proof/shots -1, so the render fell over on a missing pics/shot1.png until the agent set them to 0. (seen in: 2026-12-01_google, 2026-12-01_google-gemini, 2026-12-24_suno)
- **Rule:** When a topic has a single candidate picture, the plan must say proof 0 and shots 0 explicitly, with that one picture as the proof and the same picture reused for the shots. Never leave -1 for a picture that does not exist.
