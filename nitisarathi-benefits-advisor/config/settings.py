"""
NitiSarathi Configuration Settings
"""
import os
from typing import Optional
from pydantic import BaseModel


class AWSSettings(BaseModel):
    """AWS Service Configuration"""
    region: str = "us-east-1"

    # S3
    data_bucket: str = "nitisarathi-data"
    output_bucket: str = "nitisarathi-outputs"

    # DynamoDB
    sessions_table: str = "nitisarathi-sessions"
    schemes_table: str = "nitisarathi-schemes"
    users_table: str = "nitisarathi-users"

    # Bedrock
    fast_model_id: str = ""
    main_model_id: str = ""
    embedding_model_id: str = ""
    knowledge_base_id: Optional[str] = None

    # Lambda function names
    intake_function: str = "nitisarathi-intake-agent"
    logic_function: str = "nitisarathi-logic-agent"
    strategist_function: str = "nitisarathi-strategist-agent"
    doc_optimizer_function: str = "nitisarathi-doc-optimizer-agent"
    output_function: str = "nitisarathi-output-agent"
    supervisor_function: str = "nitisarathi-supervisor-agent"


class BhashiniSettings(BaseModel):
    """Bhashini API Configuration"""
    api_url: str = "https://meity-auth.ulcacontrib.org"
    inference_url: str = "https://dhruva-api.bhashini.gov.in"
    user_id: Optional[str] = None
    api_key: Optional[str] = None

    # Pipeline IDs for Hindi ASR
    asr_service_id: str = "ai4bharat/conformer-hi-gpu--t4"
    tts_service_id: str = "ai4bharat/indic-tts-coqui-indo_aryan-gpu--t4"


class AppSettings(BaseModel):
    """Application Settings"""
    debug: bool = False
    log_level: str = "INFO"
    session_ttl_hours: int = 24
    max_retries: int = 3
    retry_delay_seconds: int = 1

    # Supported languages
    supported_languages: list = ["hi", "mr", "en"]
    default_language: str = "hi"


class Settings(BaseModel):
    """Combined Settings"""
    aws: AWSSettings = AWSSettings()
    bhashini: BhashiniSettings = BhashiniSettings()
    app: AppSettings = AppSettings()

    @classmethod
    def from_env(cls) -> "Settings":
        """Load settings from environment variables"""
        return cls(
            aws=AWSSettings(
                region=os.getenv("AWS_REGION", "us-east-1"),
                data_bucket=os.getenv("S3_DATA_BUCKET", "nitisarathi-data"),
                output_bucket=os.getenv("S3_OUTPUT_BUCKET", "nitisarathi-outputs"),
                sessions_table=os.getenv("DYNAMODB_SESSIONS_TABLE", "nitisarathi-sessions"),
                schemes_table=os.getenv("DYNAMODB_SCHEMES_TABLE", "nitisarathi-schemes"),
                users_table=os.getenv("DYNAMODB_USERS_TABLE", "nitisarathi-users"),
                knowledge_base_id=os.getenv("BEDROCK_KB_ID"),
            ),
            bhashini=BhashiniSettings(
                user_id=os.getenv("BHASHINI_USER_ID"),
                api_key=os.getenv("BHASHINI_API_KEY"),
            ),
            app=AppSettings(
                debug=os.getenv("DEBUG", "false").lower() == "true",
                log_level=os.getenv("LOG_LEVEL", "INFO"),
            ),
        )


# Global settings instance
settings = Settings.from_env()
