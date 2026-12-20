"""Profile REST endpoints. Thin: validate input, delegate to the service."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.modules.profile.schemas import (
    CVDocumentOut,
    ProfileOut,
    ProfileUpdate,
    ProfileVersionOut,
    SourceIn,
    SourceOut,
)
from app.modules.profile.service import ProfileService

router = APIRouter(prefix="/api/v1/profile", tags=["profile"])


def get_service(session: Annotated[Session, Depends(get_session)]) -> ProfileService:
    return ProfileService(session)


Service = Annotated[ProfileService, Depends(get_service)]


@router.get("", response_model=ProfileOut)
def get_profile(service: Service) -> ProfileOut:
    return service.get()


@router.put("", response_model=ProfileOut)
def update_profile(body: ProfileUpdate, service: Service) -> ProfileOut:
    service.save_document(body.document, body.change_note)
    return service.get()


@router.get("/versions", response_model=list[ProfileVersionOut])
def list_versions(service: Service) -> list[ProfileVersionOut]:
    return service.list_versions()


@router.get("/sources", response_model=list[SourceOut])
def list_sources(service: Service) -> list[SourceOut]:
    return [SourceOut.model_validate(s) for s in service.repo.list_sources()]


@router.post("/sources", response_model=SourceOut, status_code=status.HTTP_201_CREATED)
def add_source(body: SourceIn, service: Service) -> SourceOut:
    return service.add_source(body)


@router.delete("/sources/{key}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(key: str, service: Service) -> Response:
    service.delete_source(key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/cv-documents", response_model=list[CVDocumentOut])
def list_cv_documents(service: Service) -> list[CVDocumentOut]:
    return [CVDocumentOut.model_validate(c) for c in service.repo.list_cv_documents()]
