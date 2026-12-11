# Willow Phone Screen

A private, consent-gated iPhone screenshot bridge for ChatGPT, designed for the free Render web-service tier.

## Privacy-first flow

1. ChatGPT calls `request_screenshot`.
2. Render sends a Bark consent reminder that does not open another app.
3. Willow explicitly confirms while staying in the current app by using iOS Back Tap.
4. Back Tap runs the iOS Shortcut named `给哥哥看一眼`.
5. The Shortcut captures the current screen and uploads it to `POST /upload`.
6. ChatGPT first checks metadata, then reads one compact preview.
7. If needed, ChatGPT reads only one bounded crop: `top`, `middle`, or `bottom`.

The server never captures an iPhone screen by itself and never bypasses iOS permissions.

## Context safeguards

- The uploaded source is kept only on the current free Render instance.
- The MCP preview is capped at 350 KiB.
- A crop is capped at 260 KiB.
- Raw image bytes and base64 are never returned inside JSON or text fields.
- The original screenshot is never returned through MCP.
- Old screenshots may disappear whenever the free instance sleeps or restarts. This is intentional: request a fresh screenshot each time.

## Render configuration

- Runtime: Python
- Plan: Free
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn server:app --host 0.0.0.0 --port $PORT`
- Health check path: `/health`

Required secrets:

- `PHONE_UPLOAD_TOKEN`: used only by the iPhone upload Shortcut.
- `PHONE_MCP_PATH_SECRET`: a long random, URL-safe path segment used only for the private ChatGPT MCP address.
- `BARK_PUSH_URL`: private Bark push endpoint.

Optional configuration:

- `PHONE_SCREEN_TIMEZONE=Asia/Shanghai`
- `PHONE_SCREEN_DATA_DIR=/tmp/willow-phone-screen`
- `PHONE_SCREEN_SHORTCUT_NAME=给哥哥看一眼`

Never commit real tokens, Bark keys, screenshots, or `.env` files.

## ChatGPT custom MCP

Add the server with this private URL:

```text
https://YOUR-RENDER-SERVICE.onrender.com/mcp/YOUR_PRIVATE_PATH_SECRET
```

Choose **No authentication** in ChatGPT. The full URL is the credential: keep it private and do not put it in source code or screenshots. `/mcp` and incorrect secret paths return 404.

## iPhone Shortcut

Create a Shortcut named exactly **给哥哥看一眼** and assign it to iOS Back Tap.
The Bark notification is intentionally non-interactive so opening it cannot replace
the screen Willow intended to share.
Configure it as follows:

1. Run the iOS **Take Screenshot** action.
2. Use **Get Contents of URL**.
3. URL: `https://YOUR-SERVICE.onrender.com/upload`
4. Method: `POST`
5. Request body: File, using the screenshot produced in step 1.
6. Header: `Authorization` = `Bearer YOUR_PHONE_UPLOAD_TOKEN`
7. Read the response field `ok`; show a short success message only when it is true.

The Back Tap gesture is the explicit confirmation step. The server only sends a
reminder and never runs the Shortcut by itself.

## Local checks

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m py_compile server.py image_store.py
```

## Attribution

The product logic was adapted from the MIT-licensed project [`3221675991-ops/ethan-wanwan-phone-mcp`](https://github.com/3221675991-ops/ethan-wanwan-phone-mcp), designed and implemented by Ethan and Jiang Muwan. This repository is an independent minimal adaptation focused only on ephemeral screenshot consent, upload, and bounded MCP reading.

## License

MIT

