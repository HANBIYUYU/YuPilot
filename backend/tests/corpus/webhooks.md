# Webhooks

## Events

YuPilot sends three events: `answer.completed`, `answer.escalated` and `index.rebuilt`.
Each delivery is a POST with a JSON body containing `event`, `delivery_id` and `payload`.

## Delivery and retries

A delivery is considered successful when the endpoint answers with any 2xx status
within 10 seconds. Otherwise it is retried five times with exponential backoff:

| Attempt | Delay before attempt |
|---|---|
| 1 | immediate |
| 2 | 30 seconds |
| 3 | 2 minutes |
| 4 | 10 minutes |
| 5 | 1 hour |

After the fifth attempt the delivery is marked `failed` and no further retries happen.

## Timeouts

Handlers must return within 10 seconds. Work that takes longer must be acknowledged
immediately and processed asynchronously, otherwise the delivery is retried and the
work runs several times.

The timeout is a hard limit: the connection is closed after 10 seconds even if the
handler is still writing a response.

## Verifying signatures

Every request carries `X-YuPilot-Signature`, an HMAC-SHA256 of the raw body using the
project webhook secret. Compare it in constant time and reject mismatches with 400; a
retry will follow for any non-2xx answer.

## Testing locally

```
yupilot webhook listen --port 9000
```

The command prints the deliveries it receives and replays them to a target URL with
`--replay <delivery_id>`. Replays are marked with `replay: true` in the body so that
handlers can skip side effects.
