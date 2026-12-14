"""Dedicated private S3 origin and HTTPS read-only distribution. No DNS or IAM edits."""

import json
import secrets
import sys
from pathlib import Path

import boto3

STATE = Path.home() / ".local/state/factory-showcase"
CONFIG = STATE / "origin.json"


def clients():
    return (
        boto3.client("s3", region_name="us-east-1"),
        boto3.client("cloudfront", region_name="us-east-1"),
    )


def store(config):
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(config, indent=2))
    tmp.chmod(0o600)
    tmp.replace(CONFIG)


def setup():
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    s3, cf = clients()
    if not CONFIG.exists():
        bucket = "factory-dispatch-" + secrets.token_hex(8)
        s3.create_bucket(Bucket=bucket, ObjectOwnership="BucketOwnerEnforced")
        store({"bucket": bucket})
    c = json.loads(CONFIG.read_text())
    bucket = c["bucket"]
    s3.put_public_access_block(
        Bucket=bucket,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        },
    )
    if "access" not in c:
        c["access"] = cf.create_origin_access_control(
            OriginAccessControlConfig={
                "Name": bucket,
                "SigningProtocol": "sigv4",
                "SigningBehavior": "always",
                "OriginAccessControlOriginType": "s3",
            }
        )["OriginAccessControl"]["Id"]
        store(c)
    if "distribution" not in c:
        origin = {
            "Id": "site",
            "DomainName": bucket + ".s3.us-east-1.amazonaws.com",
            "OriginAccessControlId": c["access"],
            "S3OriginConfig": {"OriginAccessIdentity": ""},
        }
        cache = {
            "TargetOriginId": "site",
            "ViewerProtocolPolicy": "redirect-to-https",
            "AllowedMethods": {"Quantity": 2, "Items": ["GET", "HEAD"]},
            "ForwardedValues": {"QueryString": False, "Cookies": {"Forward": "none"}},
            "Compress": True,
            "MinTTL": 0,
            "DefaultTTL": 60,
            "MaxTTL": 86400,
            "ResponseHeadersPolicyId": "67f7725c-6f97-4210-82d7-5512b31e9d03",
        }
        dist = cf.create_distribution(
            DistributionConfig={
                "CallerReference": bucket,
                "Origins": {"Quantity": 1, "Items": [origin]},
                "DefaultCacheBehavior": cache,
                "DefaultRootObject": "index.html",
                "Comment": "Factory Dispatch | hourly public snapshots",
                "PriceClass": "PriceClass_100",
                "Enabled": True,
                "IsIPV6Enabled": True,
                "ViewerCertificate": {"CloudFrontDefaultCertificate": True},
            }
        )["Distribution"]
        c.update(distribution=dist["Id"], domain=dist["DomainName"], arn=dist["ARN"])
        store(c)
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "cloudfront.amazonaws.com"},
                "Action": "s3:GetObject",
                "Resource": f"arn:aws:s3:::{bucket}/*",
                "Condition": {"StringEquals": {"AWS:SourceArn": c["arn"]}},
            }
        ],
    }
    s3.put_bucket_policy(Bucket=bucket, Policy=json.dumps(policy))
    print("https://" + c["domain"] + "/")


if __name__ == "__main__" and sys.argv[1:] == ["setup"]:
    setup()
