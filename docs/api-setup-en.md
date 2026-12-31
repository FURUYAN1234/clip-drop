# CLIP Drop v1.0.0 — OpenAI setup

Connect OpenAI before converting. The API key window opens at each launch, and conversion stays unavailable until the required models are listed. TIFF-only export and existing .clip conversion do not send artwork. They still require the connection.

1. Check permission to upload the artwork. Select the correct OpenAI project and check [API billing](https://platform.openai.com/settings/organization/billing/overview) and [limits](https://platform.openai.com/settings/organization/limits). ChatGPT subscriptions are separate. Budget alerts do not guarantee a hard spending limit.
2. Create a dedicated secret at [API Keys](https://platform.openai.com/api-keys). Allow model listing, Responses and image edits. Store the secret in a password manager. Do not paste a key belonging to a different vendor with the same prefix.
3. Paste the key in the window that opens each time you start the app. To replace the key later, open APIキー再設定…. The window closes after the required models appear in the list. Drop a single test page, then examine the files and [usage](https://platform.openai.com/usage). The key is held in memory. Disconnecting or changing the connection stops subsequent requests. In-flight requests cannot be recalled.

![Empty API dialog](../assets/api.png)

Up to 12 numbered crops per request go to gpt-6-luna through POST /v1/responses. If dialogue is found, a resized page and mask go to gpt-image-2.6-sunburst through POST /v1/images/edits. Generated pixels are used only inside the mask. The art behind a balloon is an estimate. An authorization check through GET /v1/models does not confirm permission to generate. MCP never receives the key.

Check [OpenAI rates](https://developers.openai.com/api/docs/pricing) and the [dated example](api-setup-ja.md). Each layered page may incur separate charges. Check credentials for 401, permissions for 403, quota and rate limits for 429. Failed calls are not retried automatically. Already completed pages are retained. A recovery folder can contain dialogue-recovery.json and a requested TIFF after a later failure.
