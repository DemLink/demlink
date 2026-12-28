# Runbook: connect a bot to AWS

A bot delivers updates either to a webhook (AWS) or to polling (your laptop), never to both. Use one bot per stage.

## Turn the webhook on

Run this in bash or Git Bash. `WEBHOOK_URL` is the stack output `WebhookUrl`.

```bash
read -rs TOKEN; read -rs SECRET     # the values stored in SSM
curl -s "https://api.telegram.org/bot$TOKEN/setWebhook" \
  --data-urlencode "url=$WEBHOOK_URL" \
  --data-urlencode "secret_token=$SECRET" \
  --data-urlencode 'allowed_updates=["message","callback_query"]'
```

## Check it

```bash
curl -s "https://api.telegram.org/bot$TOKEN/getWebhookInfo"
```

`url` is your address, `pending_update_count` goes to 0, and `last_error_message` is missing. Then send `/start` from a phone and finish the registration. The donor appears in the table `demlink-dev-donors`.

| Problem | Reason |
| --- | --- |
| `last_error_message` says 403 | The secret in SSM differs from the one in `setWebhook` |
| Nothing arrives, no log entry | Wrong URL. It must be the bot's address, not the API's |
| Works, but answers twice | A laptop is still polling with the same bot |

## Go back to polling

```bash
curl -s "https://api.telegram.org/bot$TOKEN/deleteWebhook"
unset TOKEN SECRET
```

If a token was ever shown to someone, create a new one with BotFather (`/revoke`) and store it in SSM again.
