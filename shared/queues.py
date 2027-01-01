"""Sends and receives queue messages, on a laptop (ElasticMQ) or on AWS (SQS).

On AWS, set SQS_ENDPOINT to an empty value. The code then uses the real SQS
and the server's IAM role.
"""

import json
import os
from dataclasses import dataclass

import boto3
from botocore.config import Config

LOCAL_ENDPOINT = "http://127.0.0.1:9324"


@dataclass(frozen=True)
class Message:
    text: str
    receipt: str  # needed to delete the message

    def json(self):
        return json.loads(self.text)


def connect_sqs():
    endpoint = os.environ.get("SQS_ENDPOINT", LOCAL_ENDPOINT)
    settings = {}
    if endpoint:
        # The local server ignores these, but the library insists on having them.
        settings = {
            "endpoint_url": endpoint,
            "aws_access_key_id": "local",
            "aws_secret_access_key": "local",
        }
    return boto3.client(
        "sqs",
        region_name=os.environ.get("AWS_REGION", "eu-central-1"),
        config=Config(connect_timeout=3, retries={"total_max_attempts": 3}),
        **settings,
    )


class Queue:
    def __init__(self, sqs, name):
        self.sqs = sqs
        self.url = sqs.get_queue_url(QueueName=name)["QueueUrl"]

    def send(self, body):
        self.sqs.send_message(QueueUrl=self.url, MessageBody=json.dumps(body))

    def receive(self, most=10, wait=0):
        """Up to 10 messages. Waits up to `wait` seconds for the first one."""
        response = self.sqs.receive_message(
            QueueUrl=self.url, MaxNumberOfMessages=most, WaitTimeSeconds=wait
        )
        return [
            Message(message["Body"], message["ReceiptHandle"])
            for message in response.get("Messages", [])
        ]

    def delete(self, message):
        self.sqs.delete_message(QueueUrl=self.url, ReceiptHandle=message.receipt)
