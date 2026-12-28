# Runbook: demo stage

The demo stage is a second, separate copy of the system with its own tables, users and bot.

1. Create a second bot with BotFather. Store its token and secret as in [aws-account-setup](aws-account-setup.md) section 2, under `/demlink/demo/...`.
2. Deploy:

   ```bash
   python scripts/package_lambda.py
   sam build
   sam deploy --config-env demo --parameter-overrides Stage=demo BedrockModelId=<model id>
   ```

3. Fill it: `STORE=dynamodb TABLE_PREFIX=demlink-demo- python -m app.cli seed --donors 200 --requests 50 --seed 42` (in `backend/`).
4. Train the first model. Use the stack output `LearningFunctionName`:

   ```bash
   aws lambda invoke --function-name demlink-demo-learning --invocation-type Event /dev/null
   ```

5. Create one user per staff group.
6. Build and publish the dashboard with the outputs of the demo stack:

   ```bash
   cd dashboard
   VITE_AUTH_MODE=cognito VITE_API_URL=<ApiUrl without the last slash> \
   VITE_USER_POOL_ID=<UserPoolId> VITE_USER_POOL_CLIENT_ID=<UserPoolClientId> npm run build
   aws s3 sync dist s3://<DashboardBucketName> --delete
   aws cloudfront create-invalidation --distribution-id <DashboardCdnId> --paths "/*"
   ```

7. Set the webhook of the demo bot: [telegram-webhook](telegram-webhook.md).
8. Go through the demo script in [12-roadmap](../12-roadmap.md) once, on the day before.

Simulated donors have no Telegram account. The bot cannot reach them, so their invitations count as failed. For the demo, register the phones of the team with the blood type of the request, and use only simulated personal data (ADR-013).
