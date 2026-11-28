import asyncio
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Path, status
from fastapi.concurrency import run_in_threadpool

from services.common.config import USER_SERVICE_URL, WALLET_SERVICE_URL
from services.common.http_client import call_service
from services.common.security import CurrentUser, get_current_user
from . import database as repo
from .model import Contact, ContactCreate, ContactUpdate

logger = logging.getLogger("contact-service")
router = APIRouter()


async def lookup_wallet(wallet_id: int) -> dict:
    status_code, data = await call_service("GET", f"{WALLET_SERVICE_URL}/api/wallets/{wallet_id}", internal=True)
    if status_code == 404:
        raise HTTPException(status_code=404, detail=f"Ví #{wallet_id} không tồn tại")
    if status_code != 200:
        raise HTTPException(status_code=503, detail="Wallet Service hiện không khả dụng")
    return data


async def attach_owner_names(contacts: List[dict]) -> List[dict]:
    if not contacts:
        return contacts
    wallets = await asyncio.gather(*(
        call_service("GET", f"{WALLET_SERVICE_URL}/api/wallets/{c['wallet_id']}", internal=True) for c in contacts
    ))
    user_ids = {c["id"]: w[1].get("user_id") for c, w in zip(contacts, wallets) if w[0] == 200}
    status_code, data = await call_service(
        "POST", f"{USER_SERVICE_URL}/api/internal/users/batch",
        json={"ids": sorted({u for u in user_ids.values() if u})}, internal=True,
    )
    names = {u["id"]: u["username"] for u in data.get("users", [])} if status_code == 200 else {}
    for contact in contacts:
        contact["wallet_owner"] = names.get(user_ids.get(contact["id"]))
    return contacts


@router.get("/health", tags=["Health"])
async def health():
    return {"service": "contact-service", "status": "ok"}


@router.get("/api/contacts", response_model=List[Contact], tags=["Danh bạ"])
async def list_contacts(user: CurrentUser = Depends(get_current_user)):
    return await attach_owner_names(await run_in_threadpool(repo.list_contacts, user.id))


@router.post("/api/contacts", response_model=Contact, status_code=status.HTTP_201_CREATED, tags=["Danh bạ"])
async def add_contact(payload: ContactCreate, user: CurrentUser = Depends(get_current_user)):
    wallet = await lookup_wallet(payload.wallet_id)
    if wallet["user_id"] == user.id:
        raise HTTPException(status_code=400, detail="Không thể thêm ví của chính mình vào danh bạ")
    contact = await run_in_threadpool(repo.insert_contact, user.id, payload.wallet_id, payload.nickname)
    logger.info("User #%s thêm ví #%s vào danh bạ", user.id, payload.wallet_id)
    (contact,) = await attach_owner_names([contact])
    return contact


@router.put("/api/contacts/{contact_id}", response_model=Contact, tags=["Danh bạ"])
def rename_contact(payload: ContactUpdate, contact_id: int = Path(..., gt=0), user: CurrentUser = Depends(get_current_user)):
    contact = repo.update_nickname(user.id, contact_id, payload.nickname)
    if not contact:
        raise HTTPException(status_code=404, detail="Không tìm thấy liên hệ")
    return contact


@router.delete("/api/contacts/{contact_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Danh bạ"])
def remove_contact(contact_id: int = Path(..., gt=0), user: CurrentUser = Depends(get_current_user)):
    if not repo.delete_contact(user.id, contact_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy liên hệ")
