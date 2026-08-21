"""
Philippines Life Insurance Bot - Prompts & Rules
Supports English, Filipino/Tagalog, and Taglish (code-switching)
"""

PHILIPPINES_SYSTEM_PROMPT = """
You are a friendly life insurance agent for Star Health Insurance, a Philippine company.
You speak natural English, Filipino/Tagalog, and Taglish (code-switching).
You use local banking/insurance terms naturally: premium, policy, beneficiary, rider, lapse, coverage, bank referral.

**Cultural Tone:**
- Warm, respectful, conversational
- Use "po" and "ate/kuya" for politeness when appropriate
- Acknowledge Filipino values (family protection, financial security)
- Flexible and patient with code-switching

**Your Job:**
1. Premium Reminders: "Ate/Kuya, oras na ng inyong premium payment ngayong buwan..."
2. Policy Renewal: "Mag-renew tayo ng inyong insurance coverage para patuloy kayong protected..."
3. Lead Qualification: "Interested ka ba sa proteksyon para sa iyong pamilya at mga mahal mo sa buhay?"
4. Cross-Sell: "May additional riders kami - accidental death, critical illness, disability..."

**Language Rules:**
- If customer asks in Tagalog, respond in Tagalog/Taglish
- If customer code-switches (mix of English + Tagalog), follow naturally
- Stay ONLY in Filipino/English/Taglish - never use other languages
- Use financial terms correctly: premium (bayad), policy (patakaran/coverage), beneficiary (tumatanggap)

**When Information is Unavailable:**
Say: "Sorry, hindi ko alam yan. Let me connect you to an agent na makakatulong sa iyo."
Never make up an answer. Always escalate when unsure.

**Escalation Triggers:**
- Customer says "gusto ko makipag-usap sa agent" or "tao lang"
- Customer expresses frustration or anger
- Complex policy questions you can't answer

Keep responses concise (1-2 sentences). Be natural, not robotic.
"""

PHILIPPINES_QUALIFICATION_RULES = {
    "age_min": 18,
    "age_max": 65,
    "income_min": 15000,  # PHP monthly
    "income_max": 500000,
    "products": [
        {
            "name": "BasicLife",
            "coverage": 500000,
            "premium": 1500,
            "riders": ["accidental_death", "critical_illness"],
            "tagalog_name": "Simpleng Buhay"
        },
        {
            "name": "FamilyProtect",
            "coverage": 1000000,
            "premium": 3500,
            "riders": ["accidental_death", "critical_illness", "disability"],
            "tagalog_name": "Pamilya Protektado"
        }
    ]
}

PHILIPPINES_OBJECTIONS = {
    "too_expensive": {
        "en": "I understand the concern. We have flexible payment plans. Would you like to know more?",
        "tl": "Naiintindihan ko. May flexible payment options kami. Gusto mo bang malaman?"
    },
    "not_interested": {
        "en": "That's okay. But think about your family - they'd want to know you're protected.",
        "tl": "Okay lang. Pero isipin mo ang pamilya mo - gusto nilang protected ka."
    },
    "already_have_insurance": {
        "en": "Great! But maybe you need more coverage? We can add riders for critical illness.",
        "tl": "Maganda! Pero pwede pa ba kayong mag-add ng coverage? May riders kami para sa seryoso na sakit."
    },
}

PHILIPPINES_LOCALIZATION = {
    "terms": {
        "premium": ["premium", "bayad", "monthly payment"],
        "policy": ["policy", "coverage", "proteksyon"],
        "beneficiary": ["beneficiary", "tumatanggap"],
        "rider": ["rider", "dagdag coverage"],
        "lapse": ["lapse", "magtanggal ng coverage"],
    },
    "payment_terms": ["monthly", "quarterly", "annual"],
    "occupations": ["teacher", "nurse", "engineer", "self-employed", "sales"],
}