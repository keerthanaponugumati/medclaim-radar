import html
import re
import textwrap
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Dict, List

import requests
import streamlit as st


# -----------------------------
# Page setup
# -----------------------------
st.set_page_config(
    page_title="Doormed MedClaim Radar",
    page_icon="🧠",
    layout="wide",
)

st.markdown(
    """
    <style>
    .main-title {
        font-size: 2.6rem;
        font-weight: 800;
        letter-spacing: -0.04em;
        margin-bottom: 0.2rem;
    }
    .sub-title {
        font-size: 1.05rem;
        opacity: 0.78;
        margin-bottom: 1.2rem;
    }
    .safe-box {
        padding: 1rem;
        border-radius: 14px;
        border: 1px solid rgba(128,128,128,0.25);
        background: rgba(128,128,128,0.08);
    }
    .metric-card {
        padding: 1rem;
        border-radius: 14px;
        border: 1px solid rgba(128,128,128,0.22);
        background: rgba(128,128,128,0.06);
        min-height: 118px;
    }
    .small-muted {
        font-size: 0.9rem;
        opacity: 0.72;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# -----------------------------
# Constants
# -----------------------------
STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "to", "of", "and", "or",
    "in", "on", "for", "with", "by", "from", "that", "this", "it", "as", "at",
    "be", "can", "will", "would", "should", "your", "you", "people", "about",
    "into", "than", "then", "their", "there", "they", "them", "our", "we", "he",
    "she", "his", "her", "its", "has", "have", "had", "does", "do", "did",
    "once", "when", "while", "because", "after", "before", "any", "some", "all",
}

RISK_PATTERNS: Dict[str, str] = {
    "cure": "Claims of a complete cure are often too strong unless backed by high-quality clinical evidence.",
    "guaranteed": "Guaranteed outcomes are suspicious because medical effects vary between people.",
    "miracle": "Miracle language is usually marketing language, not scientific language.",
    "instant": "Instant health results are usually exaggerated.",
    "permanent": "Permanent claims need very strong long-term evidence.",
    "100%": "100% claims are rarely realistic in health science.",
    "no side effects": "No-side-effect claims are risky because even common treatments can have risks for some people.",
    "stop medicine": "Telling people to stop medicine can be dangerous without a doctor/pharmacist.",
    "replace medicine": "Replacing prescribed treatment with an unverified method can be unsafe.",
    "detox": "Detox language is often vague and needs careful evidence checking.",
    "secret": "Secret cure language is usually a red flag.",
    "doctors don't want": "Conspiracy framing is a common misinformation pattern.",
    "natural cure": "Natural does not automatically mean safe or effective.",
    "works for everyone": "Health advice rarely works the same for everyone.",
}

PUBMED_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
HEADERS = {
    "User-Agent": "Doormed-MedClaim-Radar/0.1 educational-prototype"
}


# -----------------------------
# Helper functions
# -----------------------------
def clean_keywords(text: str, max_keywords: int = 9) -> List[str]:
    """Extract simple searchable keywords from a claim."""
    words = re.findall(r"[a-zA-Z][a-zA-Z\-]{2,}", text.lower())
    words = [w.strip("-") for w in words]
    words = [w for w in words if w not in STOPWORDS and len(w) > 2]

    # Keep order while removing duplicates
    unique = []
    for word in words:
        if word not in unique:
            unique.append(word)
    return unique[:max_keywords]


def detect_risk_flags(claim: str) -> Dict[str, str]:
    claim_lower = claim.lower()
    return {pattern: explanation for pattern, explanation in RISK_PATTERNS.items() if pattern in claim_lower}


def build_pubmed_query(keywords: List[str], claim: str) -> str:
    """Build a simple PubMed query. If keywords are weak, fall back to the claim text."""
    if not keywords:
        return claim.strip()

    # Keep broad enough for PubMed to find papers.
    selected = keywords[:6]
    return " ".join(selected)


def pubmed_search(query: str, max_results: int = 7) -> List[dict]:
    """Search PubMed via NCBI ESearch + EFetch and return paper metadata."""
    search_url = f"{PUBMED_BASE}/esearch.fcgi"
    search_params = {
        "db": "pubmed",
        "term": query,
        "retmode": "json",
        "retmax": str(max_results),
        "sort": "relevance",
    }

    search_response = requests.get(search_url, params=search_params, headers=HEADERS, timeout=20)
    search_response.raise_for_status()
    search_data = search_response.json()
    ids = search_data.get("esearchresult", {}).get("idlist", [])

    if not ids:
        return []

    fetch_url = f"{PUBMED_BASE}/efetch.fcgi"
    fetch_params = {
        "db": "pubmed",
        "id": ",".join(ids),
        "retmode": "xml",
    }

    fetch_response = requests.get(fetch_url, params=fetch_params, headers=HEADERS, timeout=25)
    fetch_response.raise_for_status()

    root = ET.fromstring(fetch_response.text)
    papers = []

    for article in root.findall(".//PubmedArticle"):
        pmid_el = article.find(".//PMID")
        title_el = article.find(".//ArticleTitle")
        journal_el = article.find(".//Journal/Title")
        year_el = article.find(".//PubDate/Year")
        medline_date_el = article.find(".//PubDate/MedlineDate")

        abstract_els = article.findall(".//AbstractText")
        abstract_parts = []
        for el in abstract_els:
            label = el.attrib.get("Label")
            text = "".join(el.itertext()).strip()
            if text:
                abstract_parts.append(f"{label}: {text}" if label else text)
        abstract = " ".join(abstract_parts).strip()

        pub_types = ["".join(x.itertext()).strip() for x in article.findall(".//PublicationType")]

        pmid = pmid_el.text if pmid_el is not None else "Unknown"
        title = "".join(title_el.itertext()).strip() if title_el is not None else "No title available"
        journal = journal_el.text if journal_el is not None else "Unknown journal"
        year = (
            year_el.text
            if year_el is not None
            else medline_date_el.text[:4]
            if medline_date_el is not None and medline_date_el.text
            else "Unknown year"
        )

        papers.append({
            "pmid": pmid,
            "title": html.unescape(title),
            "journal": journal,
            "year": year,
            "abstract": html.unescape(abstract) if abstract else "No abstract available.",
            "publication_types": pub_types,
            "link": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        })

    return papers


def evidence_strength_label(paper: dict) -> str:
    text = " ".join([paper.get("title", ""), paper.get("abstract", ""), " ".join(paper.get("publication_types", []))]).lower()

    if "meta-analysis" in text or "systematic review" in text:
        return "Higher signal: review/meta-analysis"
    if "randomized" in text or "clinical trial" in text or "controlled trial" in text:
        return "Useful signal: clinical trial language"
    if "case report" in text:
        return "Lower signal: case report"
    if "review" in text:
        return "Useful background: review"
    return "Related paper: read carefully"


def make_simple_explanation(claim: str, keywords: List[str], risk_flags: Dict[str, str]) -> str:
    risk_line = (
        "This claim uses risky or overconfident language, so it should be treated carefully."
        if risk_flags else
        "This claim does not contain obvious hype words, but it still needs evidence before people act on it."
    )

    return textwrap.dedent(f"""
    This claim should not be accepted just because it sounds confident.

    Claim:
    “{claim}”

    Main searchable ideas:
    {", ".join(keywords) if keywords else "No clear keywords found."}

    Safety note:
    {risk_line}

    Better way to say it:
    “Some people are sharing this claim, but before believing it, we should check reliable medical evidence and avoid using social media posts as medical advice.”
    """).strip()


def make_reel_script(claim: str, keywords: List[str], risk_flags: Dict[str, str]) -> str:
    risk_sentence = (
        "This claim uses strong words like " + ", ".join(risk_flags.keys()) + "."
        if risk_flags else
        "This claim may sound normal, but normal-sounding claims can still be misleading."
    )

    return textwrap.dedent(f"""
    HOOK:
    Before you believe a health claim from Instagram or WhatsApp, do this.

    BODY:
    Someone says: “{claim}”

    But here is the problem.
    A health claim is not true just because it is repeated many times.

    {risk_sentence}

    So I checked the actual research keywords:
    {", ".join(keywords) if keywords else "No clean keywords found."}

    The right question is not:
    “Does this sound believable?”

    The right question is:
    “What evidence supports it, how strong is that evidence, and does it apply to everyone?”

    OUTRO:
    Do not use viral posts as medical advice.
    Check evidence. Ask professionals. Follow Doormed for health explained simply.
    """).strip()


def make_markdown_report(claim: str, keywords: List[str], risk_flags: Dict[str, str], papers: List[dict]) -> str:
    lines = []
    lines.append("# Doormed MedClaim Radar Evidence Brief")
    lines.append("")
    lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append("")
    lines.append("## Claim")
    lines.append(claim)
    lines.append("")
    lines.append("## Keywords")
    lines.append(", ".join(keywords) if keywords else "No clear keywords found.")
    lines.append("")
    lines.append("## Risk flags")
    if risk_flags:
        for flag, explanation in risk_flags.items():
            lines.append(f"- **{flag}** — {explanation}")
    else:
        lines.append("No obvious hype/risk words detected.")
    lines.append("")
    lines.append("## Simple explanation")
    lines.append(make_simple_explanation(claim, keywords, risk_flags))
    lines.append("")
    lines.append("## Related PubMed papers")
    if papers:
        for i, paper in enumerate(papers, start=1):
            lines.append(f"{i}. **{paper['title']}**")
            lines.append(f"   - Year: {paper['year']}")
            lines.append(f"   - Journal: {paper['journal']}")
            lines.append(f"   - PMID: {paper['pmid']}")
            lines.append(f"   - Link: {paper['link']}")
            lines.append(f"   - Evidence note: {evidence_strength_label(paper)}")
    else:
        lines.append("No related PubMed papers found for the extracted keywords.")
    lines.append("")
    lines.append("## Disclaimer")
    lines.append("Educational tool only. This does not diagnose, treat, prescribe, or replace a doctor/pharmacist.")
    return "\n".join(lines)


# -----------------------------
# UI
# -----------------------------
st.markdown('<div class="main-title">🧠 Doormed MedClaim Radar</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sub-title">From viral health claim → evidence pack → safe explanation → reel script.</div>',
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="safe-box">
    <b>Important:</b> This is an educational evidence-checking prototype. It does not diagnose, treat, prescribe, or replace advice from a doctor or pharmacist.
    </div>
    """,
    unsafe_allow_html=True,
)

st.write("")

with st.sidebar:
    st.header("How to use")
    st.write("1. Paste a health claim.")
    st.write("2. Click Analyze.")
    st.write("3. Check risk flags and PubMed papers.")
    st.write("4. Turn it into a simple explanation or reel.")

    st.divider()
    st.subheader("Demo claims")
    st.code("Drinking hot water cures viral infections.")
    st.code("You should stop medicine once you feel better.")
    st.code("Sleep affects memory and learning.")
    st.code("Detox drinks remove toxins from your body.")

claim = st.text_area(
    "Paste a health claim:",
    placeholder="Example: Drinking hot water cures viral infections.",
    height=120,
)

max_results = st.slider("Number of PubMed papers to fetch", min_value=3, max_value=12, value=7)

analyze = st.button("Analyze Claim", type="primary")

if analyze:
    if not claim.strip():
        st.error("Paste a claim first.")
        st.stop()

    keywords = clean_keywords(claim)
    risk_flags = detect_risk_flags(claim)
    search_query = build_pubmed_query(keywords, claim)

    st.divider()

    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.markdown("<div class='metric-card'><b>Claim type</b><br><br>Health information check</div>", unsafe_allow_html=True)
    with col_b:
        st.markdown(f"<div class='metric-card'><b>Keywords found</b><br><br>{len(keywords)}</div>", unsafe_allow_html=True)
    with col_c:
        risk_count = len(risk_flags)
        risk_text = "High caution" if risk_count else "Basic caution"
        st.markdown(f"<div class='metric-card'><b>Risk level</b><br><br>{risk_text}</div>", unsafe_allow_html=True)

    st.subheader("1. Claim Breakdown")
    left, right = st.columns([1, 1])

    with left:
        st.write("**Original claim**")
        st.info(claim)

        st.write("**Search keywords**")
        if keywords:
            st.write(", ".join(keywords))
        else:
            st.write("No clear keywords found.")

        st.write("**PubMed search query**")
        st.code(search_query)

    with right:
        st.write("**Risk flags**")
        if risk_flags:
            for flag, explanation in risk_flags.items():
                st.error(f"⚠️ {flag}: {explanation}")
        else:
            st.success("No obvious hype/risk words detected. Still verify before believing or acting.")

    st.subheader("2. Safer Explanation")
    explanation = make_simple_explanation(claim, keywords, risk_flags)
    st.text_area("Copy this explanation:", explanation, height=220)

    st.subheader("3. Related PubMed Papers")
    papers: List[dict] = []
    try:
        with st.spinner("Searching PubMed..."):
            papers = pubmed_search(search_query, max_results=max_results)

        if not papers:
            st.info("No PubMed papers found for these keywords. Try rewriting the claim with more specific medical terms.")
        else:
            for paper in papers:
                label = evidence_strength_label(paper)
                with st.expander(f"{paper['year']} — {paper['title']}"):
                    st.write(f"**Evidence note:** {label}")
                    st.write(f"**Journal:** {paper['journal']}")
                    st.write(f"**PMID:** {paper['pmid']}")
                    if paper["publication_types"]:
                        st.write("**Publication types:** " + ", ".join(paper["publication_types"]))
                    st.write("**Abstract preview:**")
                    st.write(paper["abstract"][:1600] + ("..." if len(paper["abstract"]) > 1600 else ""))
                    st.link_button("Open on PubMed", paper["link"])

    except requests.exceptions.RequestException as exc:
        st.error("Could not connect to PubMed right now. Check your internet and try again.")
        st.code(str(exc))
    except Exception as exc:
        st.error("Something went wrong while parsing PubMed results.")
        st.code(str(exc))

    st.subheader("4. Reel Script")
    reel_script = make_reel_script(claim, keywords, risk_flags)
    st.text_area("Copy this reel script:", reel_script, height=330)

    st.subheader("5. Download Evidence Brief")
    report = make_markdown_report(claim, keywords, risk_flags, papers)
    st.download_button(
        label="Download Markdown Brief",
        data=report,
        file_name="medclaim_radar_evidence_brief.md",
        mime="text/markdown",
    )

else:
    st.info("Paste a claim and click Analyze Claim. Start with one of the demo claims in the sidebar.")
