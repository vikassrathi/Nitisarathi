"""
SchemeStore - DynamoDB-backed scheme storage with caching.

Provides access to government schemes stored in DynamoDB.
Includes in-memory caching with TTL for Lambda efficiency.
"""

import logging
import time
from decimal import Decimal
from typing import Any, Dict, List, Optional

import boto3
from botocore.exceptions import ClientError

from config.settings import settings

logger = logging.getLogger(__name__)


def _convert_decimal_to_float(obj: Any) -> Any:
    """Convert Decimal back to float when reading from DynamoDB."""
    if isinstance(obj, Decimal):
        return float(obj)
    elif isinstance(obj, dict):
        return {k: _convert_decimal_to_float(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_convert_decimal_to_float(item) for item in obj]
    return obj


class SchemeStore:
    """
    DynamoDB-backed scheme storage with in-memory caching.

    The cache improves Lambda performance by avoiding repeated DynamoDB scans
    within the same Lambda invocation or warm container.
    """

    CACHE_TTL_SECONDS = 300  # 5 minutes

    def __init__(self, table_name: str = None):
        """
        Initialize SchemeStore.

        Args:
            table_name: Optional table name override. Defaults to settings.
        """
        self.table_name = table_name or settings.aws.schemes_table
        self._table = None
        self._cache: List[Dict] = []
        self._cache_timestamp: float = 0

    @property
    def table(self):
        """Lazy initialization of DynamoDB table resource."""
        if self._table is None:
            dynamodb = boto3.resource("dynamodb", region_name=settings.aws.region)
            self._table = dynamodb.Table(self.table_name)
        return self._table

    def get_all_schemes(self) -> List[Dict[str, Any]]:
        """
        Return all schemes from DynamoDB.

        Uses in-memory cache with TTL to reduce DynamoDB reads.

        Returns:
            List of scheme dictionaries
        """
        if self._is_cache_valid():
            logger.debug(f"Returning {len(self._cache)} schemes from cache")
            return self._cache

        schemes = self._scan_all()
        self._cache = schemes
        self._cache_timestamp = time.time()
        logger.info(f"Loaded {len(schemes)} schemes from DynamoDB")
        return schemes

    def get_scheme_by_id(self, scheme_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a single scheme by its ID.

        Checks cache first, then falls back to DynamoDB.

        Args:
            scheme_id: The scheme identifier

        Returns:
            Scheme dictionary or None if not found
        """
        # Check cache first
        if self._cache:
            for scheme in self._cache:
                if scheme.get("scheme_id") == scheme_id:
                    return scheme

        # Fetch from DynamoDB
        return self._get_item(scheme_id)

    def invalidate_cache(self) -> None:
        """Force cache invalidation."""
        self._cache = []
        self._cache_timestamp = 0
        logger.debug("Cache invalidated")

    def _is_cache_valid(self) -> bool:
        """Check if cache is still valid."""
        if not self._cache:
            return False
        elapsed = time.time() - self._cache_timestamp
        return elapsed < self.CACHE_TTL_SECONDS

    def _scan_all(self) -> List[Dict[str, Any]]:
        """
        Scan entire DynamoDB table.

        Handles pagination for tables with more than 1MB of data.

        Returns:
            List of all scheme dictionaries
        """
        try:
            items = []
            last_evaluated_key = None

            while True:
                scan_kwargs = {}
                if last_evaluated_key:
                    scan_kwargs["ExclusiveStartKey"] = last_evaluated_key

                response = self.table.scan(**scan_kwargs)
                items.extend(response.get("Items", []))

                last_evaluated_key = response.get("LastEvaluatedKey")
                if not last_evaluated_key:
                    break

            # Convert Decimal to float
            return [_convert_decimal_to_float(item) for item in items]

        except ClientError as e:
            error_message = e.response.get("Error", {}).get("Message", str(e))
            logger.error(f"Failed to scan schemes table: {error_message}")
            return []

    def _get_item(self, scheme_id: str) -> Optional[Dict[str, Any]]:
        """
        Get single item from DynamoDB.

        Args:
            scheme_id: The scheme identifier

        Returns:
            Scheme dictionary or None if not found
        """
        try:
            response = self.table.get_item(Key={"scheme_id": scheme_id})

            if "Item" not in response:
                return None

            return _convert_decimal_to_float(response["Item"])

        except ClientError as e:
            error_message = e.response.get("Error", {}).get("Message", str(e))
            logger.error(f"Failed to get scheme {scheme_id}: {error_message}")
            return None


_shared_store: Optional[SchemeStore] = None


def get_scheme_store() -> SchemeStore:
    """Process-wide SchemeStore, so its cache survives across requests."""
    global _shared_store
    if _shared_store is None:
        _shared_store = SchemeStore()
    return _shared_store

