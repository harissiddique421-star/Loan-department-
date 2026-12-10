# Tooba AI — Loan Department portal mein setup

Tooba AI portal ke har user (Admin, Reviewer, Staff) ko ek private chat deta hai. Har user ki chats sirf
wohi dekh sakta hai, Admin bhi kisi aur ki chat nahi dekh sakta. Jab tak neeche wali setting na ho,
portal pehle ki tarah chalta rahega aur Tooba AI page "set up nahi" dikhayega.

Tooba AI ke paas applications, applicants, disbursement ya Foundation ki policies ka data **nahi** hai.
Aise sawal par woh saaf keh deta hai ke yeh maloomat us ke paas nahi, kuch ghar kar nahi batata.
Woh loan approve/reject ya koi record badal nahi sakta.

## Qadam (Roman Urdu)

1. **Database update:** Supabase (Loan Department wala project) → **SQL Editor** →
   `supabase/migrations/20261210000000_tooba_ai.sql` ki poori file paste karein → **Run**.
   (Dobara chalane se kuch kharab nahi hota. Purana data bilkul nahi chhua jata.)
2. **Gemini key:** **aistudio.google.com** par Foundation ke Google account se login → **Get API key** → key banayein.
   Billing (paid tier) ON karein: free tier mein Google sawal apne products behtar karne ke liye istemal kar sakta hai,
   jo loan department ke liye theek nahi.
3. **Vercel:** Loan Department project → **Settings → Environment Variables** →
   `GEMINI_API_KEY` = woh key. Key kisi ko WhatsApp/email na karein.
4. **Deployments → Redeploy.**
5. Check: portal mein login karein → menu mein **Tooba AI** → koi sawal poochein.

## Ikhtiyari settings (default theek hain)

| Setting | Default | Kya karti hai |
| --- | --- | --- |
| `AI_CHAT_MODEL` | `gemini-4-hydrogen` | Gemini model ([list](https://ai.google.dev/gemini-api/docs/models)) |
| `AI_THINKING_LEVEL` | `low` | Model kitna soche (`minimal`, `low`, `medium`, `high`) |
| `AI_MAX_OUTPUT_TOKENS` | `2048` | Ek jawab ki lambai ki had |
| `AI_DAILY_MESSAGE_LIMIT` | `100` | Har user rozana kitne sawal pooch sakta hai (raat 12 baje Pakistan time reset) |
| `AI_HISTORY_TOKENS` | `24000` | Chat ki kitni purani baatein har sawal ke saath bheji jayein |
| `AI_TIMEOUT_SECONDS` | `50` | Gemini ka intezar kitni der |

## Kya kahan mehfooz hota hai

- Chats Supabase ki `ai_conversation` aur `ai_message` tables mein. Row Level Security: sirf malik user.
- Chat delete karne se woh chhup jati hai (`deleted_at`), database se mitti nahi.
- Har jawab ka record Audit Log mein ("Tooba AI se sawal poocha"), sawal ka text nahi, sirf model, waqt aur tokens.
- Gemini key sirf server par rehti hai, browser mein kabhi nahi jati.

## Wapas lena (rollback)

`GEMINI_API_KEY` hata dein to Tooba AI band. Tables mitani hon to SQL Editor mein:
`drop table public.ai_message, public.ai_conversation;` (sirf chats mitti hain, applications nahi).
