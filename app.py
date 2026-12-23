"""Supplier Support Assistant: drafts a reply from the help guide, then checks every claim against it."""

import json
import os
import re
import time
from pathlib import Path

import streamlit as st

from sample_emails import SAMPLE_EMAILS

GUIDE = (Path(__file__).parent / "help_guide.md").read_text()
WRITER_MODEL = os.environ.get("WRITER_MODEL", "gemini-3.5-flash-lite")
CHECKER_MODEL = os.environ.get("CHECKER_MODEL", "gemini-3.1-flash-lite")

# ---------- Prompts ----------

WRITER_PROMPT = """You are a friendly support agent for PackTrace, a packaging data platform.
Many suppliers write in their second language, so use short, simple, warm sentences.

Answer the supplier's email using ONLY the help guide below. If the guide doesn't cover
something, say you'll check with the team instead of guessing.
Sign off as "The PackTrace Support Team". Return only the email reply text.

HELP GUIDE:
{guide}

SUPPLIER EMAIL:
{email}
"""

CHECKER_PROMPT = """You check support replies for accuracy against a help guide.

1. Split the reply into sentences. Ignore sentences with no factual claim
   (greetings, thanks, sign-offs, offers to help).
2. For each factual sentence, decide:
   - "supported": the guide clearly says this
   - "unsupported": the guide does not say this (it may be made up or assumed)
   - "contradicted": the guide says something different
3. List important points from the guide that are directly relevant to the supplier's
   question but missing from the reply ("omissions"). Only include genuinely useful ones.

Cite sections like "Section 3: Weights and units". For evidence, quote the guide exactly.

Return JSON only, in this shape:
{{
  "claims": [
    {{"sentence": "...", "verdict": "supported|unsupported|contradicted",
      "section": "... or null", "evidence": "exact quote or null", "note": "short explanation"}}
  ],
  "omissions": [{{"point": "...", "section": "..."}}]
}}

HELP GUIDE:
{guide}

SUPPLIER EMAIL:
{email}

REPLY TO CHECK:
{reply}
"""

# ---------- Preview data (used when no API key is set) ----------

PREVIEW_REPLY = """Hi Minh,

Thank you for your message. The problem is the unit. PackTrace needs all weights in grams, not kilograms. So for your cap, please enter 25 instead of 0.025. After you change it, your data will save straight away.

Kind regards,
The PackTrace Support Team"""

PREVIEW_CHECK = {
    "claims": [
        {"sentence": "PackTrace needs all weights in grams, not kilograms.", "verdict": "supported",
         "section": "Section 3: Weights and units",
         "evidence": "All component weights must be entered in grams (g), up to two decimal places.",
         "note": "Matches the guide."},
        {"sentence": "So for your cap, please enter 25 instead of 0.025.", "verdict": "supported",
         "section": "Section 3: Weights and units",
         "evidence": "For example, a 0.025 kg cap must be entered as 25.",
         "note": "Same example as the guide."},
        {"sentence": "After you change it, your data will save straight away.", "verdict": "unsupported",
         "section": None, "evidence": None,
         "note": "The guide doesn't promise this. Saving works, but the spec still needs validation."},
    ],
    "omissions": [
        {"point": "Specs are only sent to the customer after clicking \"Submit for validation\".",
         "section": "Section 2: Submitting a packaging specification"},
    ],
}

# ---------- LLM calls ----------


def get_api_key():
    try:
        if "GEMINI_API_KEY" in st.secrets:
            return st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
    return os.environ.get("GEMINI_API_KEY", "")


def call_gemini(api_key, model, prompt, as_json=False):
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(
        temperature=0 if as_json else 0.4,
        response_mime_type="application/json" if as_json else "text/plain",
    )
    # Popular models are sometimes briefly overloaded (503), so retry a few times.
    for attempt in range(4):
        try:
            return client.models.generate_content(model=model, contents=prompt, config=config).text
        except Exception as e:
            if attempt == 3 or not any(s in str(e) for s in ("503", "UNAVAILABLE", "429")):
                raise
            time.sleep(2 ** attempt)


def parse_json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    return json.loads(text)


def draft_reply(api_key, model, email):
    return call_gemini(api_key, model, WRITER_PROMPT.format(guide=GUIDE, email=email)).strip()


def check_reply(api_key, model, email, reply):
    raw = call_gemini(api_key, model, CHECKER_PROMPT.format(guide=GUIDE, email=email, reply=reply), as_json=True)
    return parse_json(raw)


# ---------- Page ----------

st.set_page_config(page_title="Supplier Support Assistant", page_icon="📦", layout="centered")

with st.sidebar:
    st.header("Settings")
    api_key = get_api_key() or st.text_input("Gemini API key", type="password",
                                             help="Get one free at aistudio.google.com")
    writer_model = st.text_input("Writer model", WRITER_MODEL)
    checker_model = st.text_input("Checker model", CHECKER_MODEL,
                                  help="Using a different model here reduces self-preference bias.")
    st.divider()
    with st.expander("📖 Help guide the AI uses"):
        st.markdown(GUIDE)

st.title("📦 Supplier Support Assistant")
st.caption("Drafts replies from the help guide, then checks every claim before a human sends it.")

if not api_key:
    st.info("**Preview mode:** no API key set, so the weight-error example shows a saved result. "
            "Add a Gemini key in the sidebar to run it live.")

# 1. Email
st.subheader("1. Supplier email")
choice = st.selectbox("Pick an example", list(SAMPLE_EMAILS) + ["Write my own"])
email = st.text_area("Email", value=SAMPLE_EMAILS.get(choice, ""), height=170,
                     key=f"email_{choice}", label_visibility="collapsed")

if st.button("✉️ Draft reply", type="primary", disabled=not email.strip()):
    st.session_state.pop("approved", None)
    result = None
    if api_key:
        try:
            with st.spinner("Writing reply…"):
                reply = draft_reply(api_key, writer_model, email)
            with st.spinner("Checking reply against the help guide…"):
                result = (reply, check_reply(api_key, checker_model, email, reply))
        except Exception as e:
            st.error(f"Something went wrong calling Gemini: {e}")
    elif choice.startswith("Weight error"):
        result = (PREVIEW_REPLY, PREVIEW_CHECK)
    else:
        st.warning("In preview mode only the weight-error example works. Add an API key to try others.")
    if result:
        reply, check = result
        # reply_box is the editable text area; checked_reply is the version the checker last saw.
        st.session_state.update(email=email, reply_box=reply, checked_reply=reply, check=check)

if "checked_reply" in st.session_state:
    # 2. Reply (editable)
    st.subheader("2. Drafted reply")
    st.caption("✎ You can edit the reply below, then re-check it.")
    edited = st.text_area("Drafted reply", key="reply_box", height=260, label_visibility="collapsed")
    is_edited = edited.strip() != st.session_state.checked_reply.strip()

    if is_edited:
        st.info("You've edited the reply. Re-check it to see if it's still accurate.")
        if st.button("🔁 Re-check edited reply", type="primary", disabled=not edited.strip()):
            if not api_key:
                st.warning("Re-checking needs a Gemini API key (add one in the sidebar).")
            else:
                try:
                    with st.spinner("Re-checking against the help guide…"):
                        check = check_reply(api_key, checker_model, st.session_state.email, edited)
                    st.session_state.update(checked_reply=edited, check=check)
                    st.session_state.pop("approved", None)
                    st.rerun()
                except Exception as e:
                    st.error(f"Something went wrong calling Gemini: {e}")

    # 3. Check results (hidden while they're out of date)
    if not is_edited:
        check = st.session_state.check
        claims = check.get("claims", [])
        counts = {v: sum(c.get("verdict") == v for c in claims)
                  for v in ("supported", "unsupported", "contradicted")}

        st.subheader("3. Check results")
        a, b, c = st.columns(3)
        a.metric("✅ Supported", counts["supported"])
        b.metric("⚠️ Not in guide", counts["unsupported"])
        c.metric("❌ Contradicts guide", counts["contradicted"])

        if counts["contradicted"]:
            st.error("**Do not send.** Part of this reply contradicts the help guide.")
        elif counts["unsupported"]:
            st.warning("**Needs review.** Some claims aren't in the help guide. Check them before sending.")
        else:
            st.success("**Safe to send.** Every factual claim is backed by the help guide.")

        icons = {"supported": "✅", "unsupported": "⚠️", "contradicted": "❌"}
        for claim in claims:
            with st.container(border=True):
                st.markdown(f"{icons.get(claim.get('verdict'), '•')} **\"{claim.get('sentence', '')}\"**")
                if claim.get("evidence"):
                    st.caption(f"📖 {claim.get('section') or 'Guide'}: \"{claim['evidence']}\"")
                if claim.get("note"):
                    st.caption(claim["note"])

        if check.get("omissions"):
            st.markdown("**🔍 Possibly missing from the reply**")
            for o in check["omissions"]:
                st.markdown(f"- {o.get('point')} *({o.get('section')})*")

        # 4. Human decision
        st.subheader("4. Human review")
        if st.button("✓ Approve & send", use_container_width=True):
            st.session_state.approved = True
        if st.session_state.get("approved"):
            st.success("Approved. (Demo only, no email was actually sent.)")
