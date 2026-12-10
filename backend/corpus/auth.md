# Authentication

## Tokens

Every request to the YuPilot API must carry a bearer token. Tokens are issued per
project and are valid for 24 hours.

```
Authorization: Bearer <token>
```

## The token_expired error

When a token is older than 24 hours the API answers with HTTP 401 and the error code
`token_expired`:

```
{"error": {"code": "token_expired", "message": "token lifetime exceeded"}}
```

This is not an authorization problem: the token was valid, it simply aged out.

## Refreshing a token

```
yupilot auth refresh
```

The command writes the new token to `~/.config/yupilot/credentials` and prints its
expiry time. A running process keeps the token it read at startup, so restart the
process after refreshing.

## Long lived tokens in CI

Set the environment variable `YUPILOT_TOKEN` instead of running `auth refresh`. The CLI
reads it before the credentials file and never writes to disk when it is set.

## Scopes

Tokens carry one of three scopes: `read`, `write` and `admin`. Ingesting documents
requires `write`; deleting a project requires `admin`. A missing scope returns HTTP 403
with the code `insufficient_scope`, which is a permanent failure and must not be
retried.

## Rotating a leaked token

```
yupilot auth rotate --project <id>
```

Rotation invalidates every token issued for that project immediately. Deployments that
use `YUPILOT_TOKEN` must be updated in the same window or they will start returning 401
`token_expired`.
