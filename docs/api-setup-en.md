# CLIP Drop v0.1.3 — Optional OpenAI setup

Local mode is the default. It separates detected balloons, keeps the original lettering visible and adds hidden editable type with the placeholder 要確認. TIFF-only export and existing .clip conversion do not send artwork.

1. Check permission to upload the artwork. Select the correct OpenAI project and check [API billing](https://platform.openai.com/settings/organization/billing/overview) and [limits](https://platform.openai.com/settings/organization/limits). ChatGPT subscriptions are separate. Budget alerts do not guarantee a hard spending limit.
2. Create a dedicated secret at [API Keys](https://platform.openai.com/api-keys). Allow model listing, Responses and image edits. Store the secret in a password manager. Do not paste a key belonging to a different vendor with the same prefix.
3. Open APIキー設定… and paste the key. The shared field infers the provider and closes after the required models appear in the provider's list. Enable AI解析を使う, then drop a single test page. Examine the files and [usage](https://platform.openai.com/usage). The key is held in memory. Disconnecting, changing the connection or disabling AI stops subsequent requests. In-flight requests cannot be recalled.

![Empty API dialog](../assets/api.png)

Up to 12 numbered crops per request go to gpt-6-luna through POST /v1/responses. If dialogue is found, a resized page and mask go to gpt-image-2.6-sunburst through POST /v1/images/edits. Generated pixels are used only inside the mask. The art behind a balloon is an estimate. An authorization check through GET /v1/models does not confirm permission to generate.

Gemini is experimental. Obtain its key from [Google AI Studio](https://aistudio.google.com/apikey). The adapter checks GET /v1beta/models and uses generateContent with gemini-4-hydrogen and gemini-nano-banana-3. The validation relay allowed listing but blocked generation. No quality comparison was made.

Check [OpenAI rates](https://developers.openai.com/api/docs/pricing), [Google rates](https://ai.google.dev/gemini-api/docs/pricing) and the [dated example](api-setup-ja.md). Each TIFF page may incur separate charges. Check credentials for 401, permissions for 403, quota and rate limits for 429. Failed calls are not retried automatically. Already completed pages are retained. A recovery folder can contain dialogue-recovery.json and a requested TIFF after a later failure.
