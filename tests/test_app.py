import json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import app


class FakeTable:
    def __init__(self):
        self.items = {}

    def put_item(self, Item):
        self.items[Item["feedbackId"]] = Item

    def scan(self, Limit):
        return {"Items": list(self.items.values())[:Limit]}

    def get_item(self, Key):
        item = self.items.get(Key["feedbackId"])
        return {"Item": item} if item else {}


def event(method, route, body=None, item_id=None):
    return {"httpMethod": method, "resource": route, "body": json.dumps(body),
            "pathParameters": {"id": item_id} if item_id else None}


def test_create_and_read():
    app._table = FakeTable()
    res = app.handler(event("POST", "/feedback", {"courseId": "CS101", "rating": 4}), None)
    assert res["statusCode"] == 201
    item_id = json.loads(res["body"])["item"]["feedbackId"]
    res = app.handler(event("GET", "/feedback/{id}", item_id=item_id), None)
    assert res["statusCode"] == 200


def test_bad_rating_rejected():
    res = app.handler(event("POST", "/feedback", {"courseId": "CS101", "rating": 9}), None)
    assert res["statusCode"] == 400


def test_health_check():
    app._table = FakeTable()
    assert app.handler({"source": "health-check"}, None)["status"] == "ok"