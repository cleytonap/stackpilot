"""API endpoints for managing API credentials"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from app.core.deps import get_db, get_current_active_user
from app.core.encryption import encryption_service
from app.models.user import User
from app.models.api_credential import APICredential
from app.schemas.credential import (
    CredentialCreate,
    CredentialUpdate,
    CredentialResponse,
    CredentialWithToken
)

router = APIRouter()


@router.post("/", response_model=CredentialResponse, status_code=status.HTTP_201_CREATED)
def create_credential(
    credential_data: CredentialCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Create a new API credential
    
    The API token will be encrypted before storage.
    """
    # Encrypt the API token
    encrypted_token = encryption_service.encrypt(credential_data.api_token)
    
    # Create credential in database
    # Use .value to get lowercase string from enum (e.g., "asaas_sandbox" not "ASAAS_SANDBOX")
    credential = APICredential(
        user_id=current_user.id,
        provider=credential_data.provider.value,
        nickname=credential_data.nickname,
        encrypted_token=encrypted_token,
        is_active=True
    )
    
    db.add(credential)
    db.commit()
    db.refresh(credential)
    
    # Return response with masked token
    return CredentialResponse.from_credential(credential, credential_data.api_token)


@router.get("/", response_model=List[CredentialResponse])
def list_credentials(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    List all API credentials for the current user
    
    Returns credentials with masked token previews.
    """
    credentials = db.query(APICredential).filter(
        APICredential.user_id == current_user.id
    ).all()
    
    result = []
    for cred in credentials:
        try:
            decrypted = encryption_service.decrypt(cred.encrypted_token)
            result.append(CredentialResponse.from_credential(cred, decrypted))
        except Exception:
            # If decryption fails, return without preview
            result.append(CredentialResponse.from_credential(cred, None))
    
    return result


@router.get("/{credential_id}", response_model=CredentialResponse)
def get_credential(
    credential_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get a specific API credential by ID
    
    Returns credential with masked token preview.
    """
    credential = db.query(APICredential).filter(
        APICredential.id == credential_id,
        APICredential.user_id == current_user.id
    ).first()
    
    if not credential:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Credential not found"
        )
    
    try:
        decrypted = encryption_service.decrypt(credential.encrypted_token)
        return CredentialResponse.from_credential(credential, decrypted)
    except Exception:
        return CredentialResponse.from_credential(credential, None)


@router.get("/{credential_id}/token", response_model=CredentialWithToken)
def get_credential_with_token(
    credential_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Get a specific credential with full decrypted token
    
    ⚠️ Use this endpoint sparingly and only when the full token is needed.
    """
    credential = db.query(APICredential).filter(
        APICredential.id == credential_id,
        APICredential.user_id == current_user.id
    ).first()
    
    if not credential:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Credential not found"
        )
    
    try:
        decrypted = encryption_service.decrypt(credential.encrypted_token)
        return CredentialWithToken.from_credential(credential, decrypted)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to decrypt token: {str(e)}"
        )


@router.put("/{credential_id}", response_model=CredentialResponse)
def update_credential(
    credential_id: int,
    credential_data: CredentialUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Update an existing API credential
    
    Can update: api_token, nickname, is_active
    """
    credential = db.query(APICredential).filter(
        APICredential.id == credential_id,
        APICredential.user_id == current_user.id
    ).first()
    
    if not credential:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Credential not found"
        )
    
    # Update fields
    if credential_data.api_token is not None:
        credential.encrypted_token = encryption_service.encrypt(credential_data.api_token)
    
    if credential_data.nickname is not None:
        credential.nickname = credential_data.nickname
    
    if credential_data.is_active is not None:
        credential.is_active = credential_data.is_active
    
    db.commit()
    db.refresh(credential)
    
    # Return with preview
    try:
        decrypted = encryption_service.decrypt(credential.encrypted_token)
        return CredentialResponse.from_credential(credential, decrypted)
    except Exception:
        return CredentialResponse.from_credential(credential, None)


@router.delete("/{credential_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_credential(
    credential_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Delete an API credential
    """
    credential = db.query(APICredential).filter(
        APICredential.id == credential_id,
        APICredential.user_id == current_user.id
    ).first()
    
    if not credential:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Credential not found"
        )
    
    db.delete(credential)
    db.commit()
    
    return None
