import hashlib, hmac, json, os, uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3

VERSION = "v2"
_table = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return _table


def is_admin(token):
    digest = hashlib.sha256((token or "").encode()).hexdigest()
    return hmac.compare_digest(digest, os.environ["ADMIN_TOKEN_HASH"])


def reply(status, body):
    body = {"version": VERSION, **body}
    return {"statusCode": status,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(body, default=lambda v: int(v) if isinstance(v, Decimal) else str(v))}


def parse(event):
    try:
        data = json.loads(event.get("body") or "")
        course, rating = data["courseId"], data["rating"]
        comment = data.get("comment", "")
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    if not isinstance(course, str) or not 1 <= len(course) <= 20:
        return None
    if type(rating) is not int or not 1 <= rating <= 5:
        return None
    if not isinstance(comment, str) or len(comment) > 500:
        return None
    return {"courseId": course, "rating": rating, "comment": comment}


def handler(event, context):
    if event.get("source") == "health-check":
        table().scan(Limit=1)  # raises if DynamoDB is unreachable
        return {"status": "ok", "version": VERSION}

    method, route = event["httpMethod"], event["resource"]
    item_id = (event.get("pathParameters") or {}).get("id")
    print(json.dumps({"method": method, "route": route, "version": VERSION}))

    if route == "/health":
        return reply(200, {"status": "ok"})

    if route == "/feedback":
        if method == "GET":
            items = table().scan(Limit=50)["Items"]
            avg = sum(int(i["rating"]) for i in items) / len(items) if items else 0
            return reply(200, {"items": items, "averageRating": avg})
        if method == "POST":
            data = parse(event)
            if data is None:
                return reply(400, {"error": "need courseId and rating 1-5"})
            data["feedbackId"] = str(uuid.uuid4())
            data["createdAt"] = datetime.now(timezone.utc).isoformat()
            table().put_item(Item=data)
            return reply(201, {"item": data})

    if route == "/feedback/{id}":
        key = {"feedbackId": item_id}
        old = table().get_item(Key=key).get("Item")
        if old is None:
            return reply(404, {"error": "not found"})
        if method == "GET":
            return reply(200, {"item": old})
        headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
        if method in ("PUT", "DELETE") and not is_admin(headers.get("x-admin-token")):
            return reply(403, {"error": "forbidden"})
        if method == "PUT":
            data = parse(event)
            if data is None:
                return reply(400, {"error": "need courseId and rating 1-5"})
            item = {**old, **data}
            table().put_item(Item=item)
            return reply(200, {"item": item})
        if method == "DELETE":
            table().delete_item(Key=key)
            return reply(200, {"deleted": item_id})

    return reply(405, {"error": "method not allowed"})