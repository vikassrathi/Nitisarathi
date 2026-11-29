"""
Amazon S3 Client for scheme data and output storage
"""

import json
import logging
from typing import Optional

import boto3
from botocore.exceptions import ClientError

from config.settings import settings

logger = logging.getLogger(__name__)

# Initialize S3 client
s3_client = boto3.client("s3", region_name=settings.aws.region)

# Cache for scheme data


def upload_document(session_id: str, doc_type: str, file_content: bytes, filename: str) -> str:
    """
    Upload a user document to S3.

    Documents are stored in the output bucket under documents/{session_id}/{doc_type}/

    Args:
        session_id: Session identifier
        doc_type: Document type (e.g., "aadhaar", "ration_card")
        file_content: File content as bytes
        filename: Name of the file

    Returns:
        S3 key of uploaded file

    Raises:
        Exception: If upload fails
    """
    bucket = settings.aws.output_bucket
    key = f"documents/{session_id}/{doc_type}/{filename}"

    # Determine content type
    content_type = "application/octet-stream"
    lower_filename = filename.lower()
    if lower_filename.endswith(".pdf"):
        content_type = "application/pdf"
    elif lower_filename.endswith(".jpg") or lower_filename.endswith(".jpeg"):
        content_type = "image/jpeg"
    elif lower_filename.endswith(".png"):
        content_type = "image/png"

    try:
        s3_client.put_object(
            Bucket=bucket,
            Key=key,
            Body=file_content,
            ContentType=content_type
        )
        logger.info(f"Uploaded document: s3://{bucket}/{key}")
        return key

    except ClientError as e:
        error_message = e.response.get("Error", {}).get("Message", str(e))
        logger.error(f"Failed to upload document: {error_message}")
        raise Exception(f"Failed to upload document: {error_message}")


