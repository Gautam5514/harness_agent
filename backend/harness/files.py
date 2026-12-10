"""Neon Object Storage (S3-compatible) for report files and uploads.

Credentials, endpoint and region come from the standard AWS_* env vars that
`neon deploy` / `neon checkout` pull. Neon needs path-style addressing.
Every object key starts with coaches/<coach_id>/ so one coach's files never mix
with another's.
"""

import os
import re

import boto3
from botocore.config import Config

BUCKET = os.environ.get("HARNESS_BUCKET", "assets")
_SAFE = re.compile(r"[^A-Za-z0-9._-]")


class Files:
    def __init__(self, bucket=BUCKET, client=None):
        self.bucket = bucket
        self.s3 = client or boto3.client(
            "s3", endpoint_url=os.environ.get("AWS_ENDPOINT_URL_S3"),
            config=Config(s3={"addressing_style": "path"}, signature_version="s3v4",
                          retries={"max_attempts": 3, "mode": "standard"}))

    @staticmethod
    def key(coach_id, *parts):
        clean = [_SAFE.sub("_", str(p))[:120] for p in parts]
        if not clean or any(p in ("", ".", "..") for p in clean):
            raise ValueError("Bad file path.")
        return "/".join(["coaches", _SAFE.sub("_", str(coach_id)), *clean])

    def put_text(self, key, text, content_type="text/markdown; charset=utf-8"):
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=text.encode(),
                           ContentType=content_type)
        return key

    def get_text(self, key):
        return self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read().decode()

    def url(self, key, expires=3600):
        """Presigned GET link; the bucket stays private."""
        return self.s3.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=expires)

    def delete_prefix(self, prefix):
        """Delete every object under a prefix (used when a coach deletes their account)."""
        count = 0
        for page in self.s3.get_paginator("list_objects_v2").paginate(
                Bucket=self.bucket, Prefix=prefix):
            objects = [{"Key": o["Key"]} for o in page.get("Contents", [])]
            if objects:
                self.s3.delete_objects(Bucket=self.bucket, Delete={"Objects": objects})
                count += len(objects)
        return count
