"""
Shared dependencies for FastAPI routes
AWS client initialization and common utilities
"""
import os
from typing import Optional
import boto3
from functools import lru_cache

# AWS Clients (initialized once)
_dynamodb_client = None
_s3_client = None
_bedrock_client = None

async def init_aws_clients():
    """Initialize AWS clients on startup"""
    global _dynamodb_client, _s3_client, _bedrock_client

    region = os.getenv("AWS_REGION", "us-east-1")

    _dynamodb_client = boto3.resource("dynamodb", region_name=region)
    _s3_client = boto3.client("s3", region_name=region)
    _bedrock_client = boto3.client("bedrock-runtime", region_name=region)

def get_dynamodb():
    """Get DynamoDB resource"""
    global _dynamodb_client
    if _dynamodb_client is None:
        region = os.getenv("AWS_REGION", "us-east-1")
        _dynamodb_client = boto3.resource("dynamodb", region_name=region)
    return _dynamodb_client

def get_s3():
    """Get S3 client"""
    global _s3_client
    if _s3_client is None:
        region = os.getenv("AWS_REGION", "us-east-1")
        _s3_client = boto3.client("s3", region_name=region)
    return _s3_client

def get_bedrock():
    """Get Bedrock Runtime client"""
    global _bedrock_client
    if _bedrock_client is None:
        region = os.getenv("AWS_REGION", "us-east-1")
        _bedrock_client = boto3.client("bedrock-runtime", region_name=region)
    return _bedrock_client

@lru_cache()
def get_settings():
    """Get application settings"""
    from config.settings import settings
    return settings

# Session management
SESSIONS_TABLE = os.getenv("DYNAMODB_SESSIONS_TABLE", "nitisarathi-sessions")
DATA_BUCKET = os.getenv("S3_DATA_BUCKET", "nitisarathi-data")
OUTPUT_BUCKET = os.getenv("S3_OUTPUT_BUCKET", "nitisarathi-outputs")
