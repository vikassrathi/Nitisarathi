"""
Local (keyless) mode

Lets the app start and run end-to-end without any AWS account or API keys:
- DynamoDB and S3 are served in-memory by moto, seeded with data/schemes/*.json
- LLM calls fail fast, so every agent uses its deterministic/templated fallback
- Server-side voice (Transcribe/Polly) is disabled; the frontend uses the
  browser's Web Speech API instead

Controlled by NITISARATHI_LOCAL_MODE = auto (default) | true | false.
"auto" turns local mode on when no AWS credentials are configured.
"""
import glob
import json
import logging
import os
from decimal import Decimal

logger = logging.getLogger(__name__)

_ACTIVE_FLAG = "NITISARATHI_LOCAL_MODE_ACTIVE"
_mock = None


def aws_credentials_configured() -> bool:
    """Cheap credential check that never calls the EC2 metadata service."""
    env_keys = (
        "AWS_ACCESS_KEY_ID",
        "AWS_PROFILE",
        "AWS_BEARER_TOKEN_BEDROCK",
        "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI",
        "AWS_CONTAINER_CREDENTIALS_FULL_URI",
        "AWS_WEB_IDENTITY_TOKEN_FILE",
        "AWS_LAMBDA_FUNCTION_NAME",
    )
    if any(os.getenv(k) for k in env_keys):
        return True
    home = os.path.expanduser("~/.aws")
    return os.path.exists(os.path.join(home, "credentials")) or os.path.exists(os.path.join(home, "config"))


def should_use_local_mode() -> bool:
    setting = os.getenv("NITISARATHI_LOCAL_MODE", "auto").strip().lower()
    if setting in ("1", "true", "yes", "on"):
        return True
    if setting in ("0", "false", "no", "off"):
        return False
    return not aws_credentials_configured()


def is_local_mode() -> bool:
    return os.getenv(_ACTIVE_FLAG) == "1"


def start_local_aws() -> None:
    """Start in-memory AWS (moto) and create/seed the resources the app expects."""
    global _mock
    if _mock is not None:
        return

    # Fake credentials so boto3 never looks for real ones
    os.environ["AWS_ACCESS_KEY_ID"] = "local"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "local"
    os.environ["AWS_SESSION_TOKEN"] = "local"
    os.environ.setdefault("AWS_REGION", "us-east-1")
    os.environ.setdefault("AWS_DEFAULT_REGION", os.environ["AWS_REGION"])
    os.environ["AWS_EC2_METADATA_DISABLED"] = "true"
    os.environ.pop("AWS_BEARER_TOKEN_BEDROCK", None)

    from moto import mock_aws
    import boto3

    _mock = mock_aws()
    _mock.start()
    os.environ[_ACTIVE_FLAG] = "1"

    region = os.environ["AWS_REGION"]
    dynamodb = boto3.resource("dynamodb", region_name=region)
    s3 = boto3.client("s3", region_name=region)

    from config.settings import settings

    sessions_table = os.getenv("DYNAMODB_SESSIONS_TABLE", settings.aws.sessions_table)
    users_table = os.getenv("DYNAMODB_USERS_TABLE", settings.aws.users_table)
    schemes_table = os.getenv("DYNAMODB_SCHEMES_TABLE", settings.aws.schemes_table)

    dynamodb.create_table(
        TableName=sessions_table,
        KeySchema=[{"AttributeName": "session_id", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "session_id", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    dynamodb.create_table(
        TableName=users_table,
        KeySchema=[{"AttributeName": "user_id", "KeyType": "HASH"}],
        AttributeDefinitions=[
            {"AttributeName": "user_id", "AttributeType": "S"},
            {"AttributeName": "email", "AttributeType": "S"},
        ],
        GlobalSecondaryIndexes=[{
            "IndexName": "email-index",
            "KeySchema": [{"AttributeName": "email", "KeyType": "HASH"}],
            "Projection": {"ProjectionType": "ALL"},
        }],
        BillingMode="PAY_PER_REQUEST",
    )
    schemes = dynamodb.create_table(
        TableName=schemes_table,
        KeySchema=[{"AttributeName": "scheme_id", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "scheme_id", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )

    for bucket in {settings.aws.data_bucket, settings.aws.output_bucket,
                   os.getenv("S3_DATA_BUCKET", settings.aws.data_bucket),
                   os.getenv("S3_OUTPUT_BUCKET", settings.aws.output_bucket)}:
        s3.create_bucket(Bucket=bucket)

    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    count = 0
    with schemes.batch_writer() as batch:
        for path in sorted(glob.glob(os.path.join(base, "data", "schemes", "*.json"))):
            with open(path, "r", encoding="utf-8") as f:
                batch.put_item(Item=json.load(f, parse_float=Decimal))
                count += 1

    logger.warning(
        "LOCAL MODE: no AWS credentials found. Using in-memory DynamoDB/S3 with %d schemes; "
        "LLM and server-side voice are disabled (browser voice is used instead).", count
    )
