"""
Documents API endpoints
Handles document upload and storage for benefits applications
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel

from backend.dependencies import get_dynamodb, SESSIONS_TABLE

logger = logging.getLogger(__name__)

router = APIRouter()

# Allowed file types and max size
ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB


class DocumentUploadResponse(BaseModel):
    """Response for document upload"""
    success: bool
    message: str
    document_type: str
    files: List[dict]
    session_id: str


class DocumentStatusResponse(BaseModel):
    """Response for document status check"""
    session_id: str
    documents: List[dict]


def validate_file(file: UploadFile) -> tuple[bool, str]:
    """Validate file type and size"""
    # Check extension
    filename = file.filename or ""
    ext = "." + filename.lower().split(".")[-1] if "." in filename else ""

    if ext not in ALLOWED_EXTENSIONS:
        return False, f"Invalid file type. Allowed: PDF, JPG, JPEG, PNG"

    return True, ""


@router.post("/upload", response_model=DocumentUploadResponse)
async def upload_documents(
    session_id: str = Form(...),
    document_type: str = Form(...),
    files: List[UploadFile] = File(...)
):
    """
    Upload documents to S3 and store metadata.

    Args:
        session_id: Session identifier
        document_type: Type of document (e.g., "aadhaar", "ration_card")
        files: List of files to upload

    Returns:
        Upload status with file details
    """
    try:
        # Import S3 and DynamoDB utilities
        from utils.s3_client import upload_document
        from utils.dynamodb_client import save_document_upload

        uploaded_files = []
        s3_keys = []

        for file in files:
            # Validate file
            is_valid, error_msg = validate_file(file)
            if not is_valid:
                raise HTTPException(status_code=400, detail=error_msg)

            # Read file content
            content = await file.read()

            # Check file size
            if len(content) > MAX_FILE_SIZE:
                raise HTTPException(
                    status_code=400,
                    detail=f"File {file.filename} exceeds maximum size of 5MB"
                )

            # Generate unique filename
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            file_ext = "." + file.filename.lower().split(".")[-1] if "." in file.filename else ""
            unique_filename = f"{timestamp}_{uuid.uuid4().hex[:8]}{file_ext}"

            # Upload to S3
            s3_key = upload_document(
                session_id=session_id,
                doc_type=document_type,
                file_content=content,
                filename=unique_filename
            )

            s3_keys.append(s3_key)
            uploaded_files.append({
                "original_name": file.filename,
                "stored_name": unique_filename,
                "s3_key": s3_key,
                "size_bytes": len(content),
                "content_type": file.content_type
            })

            logger.info(f"Uploaded document: {file.filename} -> {s3_key}")

        # Store upload metadata in DynamoDB
        save_document_upload(
            session_id=session_id,
            doc_type=document_type,
            s3_keys=s3_keys,
            file_details=uploaded_files
        )

        return DocumentUploadResponse(
            success=True,
            message=f"Successfully uploaded {len(uploaded_files)} file(s)",
            document_type=document_type,
            files=uploaded_files,
            session_id=session_id
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to upload documents: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to upload documents: {str(e)}")


@router.get("/status/{session_id}", response_model=DocumentStatusResponse)
async def get_document_status(session_id: str):
    """
    Get upload status for all documents in a session.

    Args:
        session_id: Session identifier

    Returns:
        List of documents with their upload status
    """
    try:
        dynamodb = get_dynamodb()
        table = dynamodb.Table(SESSIONS_TABLE)

        response = table.get_item(Key={"session_id": session_id})

        if "Item" not in response:
            raise HTTPException(status_code=404, detail="Session not found")

        item = response["Item"]

        # Get uploaded documents from session
        uploaded_docs = item.get("uploaded_documents", {})
        documents_required = item.get("documents_required", [])

        # Build document status list
        documents = []
        for doc in documents_required:
            doc_type = doc.get("doc_type") or doc.get("name", "").lower().replace(" ", "_")
            doc_uploads = uploaded_docs.get(doc_type, {})

            documents.append({
                "doc_type": doc_type,
                "display_name": doc.get("display_name") or doc.get("name", doc_type),
                "status": "uploaded" if doc_uploads.get("files") else "pending",
                "upload_count": len(doc_uploads.get("files", [])),
                "uploaded_at": doc_uploads.get("uploaded_at"),
                "files": doc_uploads.get("files", [])
            })

        return DocumentStatusResponse(
            session_id=session_id,
            documents=documents
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to get document status: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get document status: {str(e)}")


@router.delete("/{session_id}/{document_type}")
async def delete_document(session_id: str, document_type: str):
    """
    Delete uploaded documents for a specific document type.

    Args:
        session_id: Session identifier
        document_type: Type of document to delete

    Returns:
        Success message
    """
    try:
        dynamodb = get_dynamodb()
        table = dynamodb.Table(SESSIONS_TABLE)

        # Get current session
        response = table.get_item(Key={"session_id": session_id})

        if "Item" not in response:
            raise HTTPException(status_code=404, detail="Session not found")

        item = response["Item"]
        uploaded_docs = item.get("uploaded_documents", {})

        if document_type not in uploaded_docs:
            raise HTTPException(status_code=404, detail="Document not found")

        # Remove the document type from uploaded_documents
        del uploaded_docs[document_type]

        # Update session
        table.update_item(
            Key={"session_id": session_id},
            UpdateExpression="SET uploaded_documents = :docs, updated_at = :updated",
            ExpressionAttributeValues={
                ":docs": uploaded_docs,
                ":updated": datetime.now(timezone.utc).isoformat()
            }
        )

        logger.info(f"Deleted documents for {document_type} in session {session_id}")

        return {
            "success": True,
            "message": f"Deleted {document_type} documents",
            "session_id": session_id
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to delete document: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete document: {str(e)}")
