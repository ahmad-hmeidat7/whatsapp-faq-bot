# Assignment 16: WhatsApp FAQ bot for a dental clinic.
# /whatsapp-webhook  -> Twilio sandbox (form fields in, TwiML out), as in the textbook.
# /meta-webhook      -> WhatsApp Cloud API from Meta (JSON in, JSON out), as in the course video.
import os
import re

import httpx
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import PlainTextResponse, Response
from twilio.twiml.messaging_response import MessagingResponse

from faq import build_faq_index, find_answer, get_faqs, init_faq_db, make_parser

WELCOME = "أهلًا بك في عيادة الابتسامة لطب الأسنان! اسألني عن الدوام، المواعيد، الأسعار، التأمين أو العنوان."
FALLBACK = "عذرًا، لم أجد إجابة لسؤالك. اسأل عن الدوام، المواعيد، الأسعار، التأمين أو العنوان."

# Needed only for the Meta route
VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "")
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID", "")

conn = init_faq_db(os.environ.get("DB_PATH", "faq.db"))
faq_index = build_faq_index(get_faqs(conn))
faq_parser = make_parser(faq_index)
app = FastAPI(title="WhatsApp FAQ bot")


def reply_to(message):
    if re.match(r"\s*(مرحبا|اهلا|أهلا|السلام|صباح|مساء|hi\b|hello\b)", message, re.I):
        return WELCOME
    return find_answer(message, faq_index, faq_parser) or FALLBACK


@app.post("/whatsapp-webhook")
def whatsapp_webhook(Body: str = Form(""), From: str = Form(...)):
    twiml = MessagingResponse()
    twiml.message(reply_to(Body))
    return Response(content=str(twiml), media_type="application/xml")


@app.get("/meta-webhook")
def verify_meta_webhook(request: Request):
    """Meta calls this once, when the webhook URL is saved in its dashboard."""
    q = request.query_params
    if VERIFY_TOKEN and q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == VERIFY_TOKEN:
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise HTTPException(status_code=403)


@app.post("/meta-webhook")
async def meta_webhook(request: Request):
    data = await request.json()
    for entry in data.get("entry", []):
        for change in entry.get("changes", []):
            for message in change.get("value", {}).get("messages", []):
                if message.get("type") == "text":
                    await send_meta_message(message["from"], reply_to(message["text"]["body"]))
    return {"status": "ok"}


async def send_meta_message(to, text):
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.post(
            f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages",
            headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}"},
            json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}},
        )
    if response.is_error:
        print("WhatsApp API error:", response.status_code, response.text)


@app.api_route("/", methods=["GET", "HEAD"])
def home():
    return {"status": "WhatsApp FAQ bot is running"}
