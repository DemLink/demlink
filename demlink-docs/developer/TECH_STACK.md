# Tech stack

## What is used, and why

| Area | Tool | Why this one |
| --- | --- | --- |
| Language | Python 3.12 | One language for API, bot, agent and ML |
| Web | FastAPI | Checks input from type hints, writes its own API docs at `/docs` |
| Data models | Pydantic v2 | A wrong value is refused at the border, not three functions later |
| Lambda bridge | Mangum | Runs the same FastAPI app on AWS Lambda |
| Settings | PyYAML | Rules and weights in files that non-programmers can read |
| HTTP client | requests | Telegram API |
| Tokens | PyJWT | Checks Cognito sign-ins |
| AWS | boto3 | Used only in `app/adapters/aws/` |
| Local database | sqlite3 (part of Python) | Nothing to install |
| Tests | pytest, httpx, uvicorn | Development only |
| Training | pandas, scikit-learn, matplotlib | Only in `learning/requirements.txt` |
| Dashboard | React 18, Vite 8, react-router 7 | Standard, small build |
| Sign-in | aws-amplify, @aws-amplify/ui-react | Ready-made Cognito form |
| Delivery | AWS SAM, GitHub Actions | The whole infrastructure in one file |

React stays at 18, because the Amplify sign-in component does not accept React 19 yet.

## AWS services

| Service | Used for | Local stand-in |
| --- | --- | --- |
| Lambda + Function URLs | API, bot, agent, learning job | uvicorn, CLI |
| DynamoDB | 9 tables | SQLite file |
| EventBridge Scheduler | Wake-ups of the agent | Table with due jobs |
| Bedrock | Reading typed replies | Keyword rules |
| Cognito | Staff sign-in | Header `X-Dev-User` |
| S3 + CloudFront | Dashboard, model files | Vite, `var/models/` |
| SSM Parameter Store | Telegram secrets | `.env` |

## Three choices worth knowing

**No scikit-learn in the API.** A trained logistic regression is eight weights and a bias. Training writes them to a JSON file, and `ml/predict.py` does the arithmetic in plain Python. A test checks that both give the same scores. The Lambda package stays small.

**Function URLs instead of API Gateway.** Free and simple. In return the application checks tokens itself.

**No agent framework.** The agent is ordinary Python with fixed rules. It can be read, tested and explained.

The reasons behind all choices are in the [ADRs](../docs/adr/README.md).
