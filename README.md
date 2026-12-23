# AI Supplier Support Assistant

An AI assistant that drafts replies to supplier support emails and **checks every claim in the draft before a person sends it**.

AI can draft support replies quickly, but it sometimes states things that aren't true. On a platform where suppliers rely on support to submit their data correctly, a confident wrong answer causes real problems. This project keeps the speed of AI drafting and adds a check to catch those errors.

> The platform here, "PackTrace", is fictional. Its help guide and the supplier emails were written for this demo.

## How it works

```
Supplier email ──┐
                 ├──► Writer LLM drafts a reply ──► Checker LLM verifies each claim ──► Human reviews & approves
Help guide ──────┘                                        ▲
     └────────────────────────────────────────────────────┘
```

1. **Draft:** the writer model answers the supplier's email using only the help guide, in short, simple sentences for suppliers writing in their second language.
2. **Check:** a separate checker model goes through every factual sentence in the draft and marks it as:
   - ✅ **Supported**: the guide says this (the exact quote and section are shown)
   - ⚠️ **Not in guide**: possibly made up or assumed, so a person should verify it
   - ❌ **Contradicts guide**: the guide says something different

   It also lists important points from the guide that the reply left out.
3. **Review:** a person can edit the reply and re-check it. A reply can only be approved after its current version has been checked.

### Why a separate checker model?

A model checking its own writing tends to approve its own mistakes (self-preference bias). The writer and checker use different models by default, and you can change either in the sidebar. The checking approach comes from my Master's research on detecting unsupported claims in AI-generated explanations.

## Run it locally

Requires Python 3.10+ and a [Gemini API key](https://aistudio.google.com/).

```bash
git clone <this-repo-url>
cd <repo-folder>
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

export GEMINI_API_KEY="your-key-here"
streamlit run app.py
```

Without an API key, the app runs in **preview mode** and shows a saved example result.

You can change the models with the `WRITER_MODEL` and `CHECKER_MODEL` environment variables, or in the sidebar.

## Files

| File | What it is |
|---|---|
| `app.py` | The Streamlit app: prompts, LLM calls and the page |
| `help_guide.md` | The fictional platform's help guide that the AI answers from |
| `sample_emails.py` | Example supplier emails |

## How I built it

Built with Claude Code, Python, Streamlit and the Gemini API. I designed the workflow and checking approach, and used Claude Code to write and iterate on the code. While testing, I found that the edit option was hard to find, so I made the drafted reply directly editable with a re-check button, so a reviewer's own changes get verified too. I also added automatic retries, because some models were often overloaded and returned errors.
