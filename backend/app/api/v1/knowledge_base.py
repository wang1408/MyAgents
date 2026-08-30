from typing import Annotated

from fastapi import APIRouter, File, Form, Request, UploadFile, status

from app.api.dependencies import DbSession, KnowledgeAdmin
from app.business.schemas.knowledge import KnowledgeDocumentView
from app.business.services.knowledge_base_service import KnowledgeBaseService

router = APIRouter()

def _hospital_scope(user, hospital_id: int | None) -> int:
    if hospital_id is None:
        if user.hospital_id is None:
            from app.core.errors import api_error
            raise api_error(422, "HOSPITAL_ID_REQUIRED", "请指定医院")
        return user.hospital_id
    return hospital_id


@router.get("/documents", response_model=list[KnowledgeDocumentView])
def list_documents(user: KnowledgeAdmin, db: DbSession, hospital_id: int | None = None):
    hospital_id = _hospital_scope(user, hospital_id)
    service = KnowledgeBaseService(db); service.assert_access(user, hospital_id)
    return service.list_documents(hospital_id)

@router.post("/documents/upload", response_model=list[KnowledgeDocumentView], status_code=status.HTTP_201_CREATED)
async def upload_documents(user: KnowledgeAdmin, db: DbSession, files: Annotated[list[UploadFile], File(...)], hospital_id: Annotated[int | None, Form()] = None, department_id: Annotated[int | None, Form()] = None, document_type: Annotated[str, Form()] = "hospital_policy", version: Annotated[str | None, Form()] = None):
    hospital_id = _hospital_scope(user, hospital_id)
    service = KnowledgeBaseService(db); service.assert_access(user, hospital_id)
    payload = [(item.filename or "document", await item.read()) for item in files]
    return service.upload(hospital_id=hospital_id, user=user, files=payload, department_id=department_id, document_type=document_type, version=version)

@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: int, user: KnowledgeAdmin, db: DbSession, hospital_id: int | None = None):
    hospital_id = _hospital_scope(user, hospital_id)
    service = KnowledgeBaseService(db); service.assert_access(user, hospital_id); service.delete(hospital_id, document_id)
