"""Interface translations (Khmer and English).

The interface is available in the languages listed in SUPPORTED_LANGUAGES. AI answers
are not limited to these: the AI replies in whatever language the user writes in.

Usage:  t("km", "menu.chat")  /  t(lang, "welcome.new", name="Dara")
"""

from __future__ import annotations

DEFAULT_LANGUAGE = "en"

# code -> name shown in the language picker (each in its own language)
SUPPORTED_LANGUAGES: dict[str, str] = {
    "en": "🇬🇧 English",
    "km": "🇰🇭 ភាសាខ្មែរ",
}

TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        "welcome.new": (
            "🎓 Hello, <b>{name}</b>!\n\n"
            "I'm your <b>Academic English AI Tutor</b> inside Telegram. I can help you with "
            "essays, grammar &amp; proofreading, academic paraphrasing, IELTS/TOEFL scoring, "
            "academic vocabulary, citations, research papers, and Khmer explanations.\n\n"
            "✅ This service is <b>free</b> for everyone.\n\n"
            "Choose what you'd like to do:"
        ),
        "welcome.back": (
            "🎓 Welcome back, <b>{name}</b>!\n\nChoose an Academic English tool or start chatting:"
        ),
        "menu.title": "🎓 <b>Academic English Tutor — Main Menu</b>\n\nChoose what you'd like to practice:",
        "menu.chat": "💬 Academic AI Tutor",
        "menu.academic": "🎓 Academic Studio",
        "menu.models": "🧠 AI Models",
        "menu.image": "🎨 Image Generation",
        "menu.document": "📄 Academic Papers (PDF/DOCX)",
        "menu.translate": "🌐 Academic Translation",
        "menu.coding": "💻 Coding Assistant",
        "menu.voice": "🎙 Speaking Coach (Voice)",
        "menu.history": "🗂 Conversation History",
        "menu.profile": "👤 My Profile",
        "menu.settings": "⚙️ Settings",
        "menu.help": "❓ Help",
        "button.back": "⬅️ Back",
        "button.back_to_chat": "⬅️ Back to Chat",
        "button.main_menu": "🏠 Main menu",
        "button.language": "🌍 Language",
        "feature.unavailable": (
            "⏳ <b>{feature}</b> is not available yet.\n\n"
            "It is still being set up and will be enabled in an upcoming update."
        ),
        "help.text": (
            "❓ <b>Help — Academic English Tutor</b>\n\n"
            "<b>Commands</b>\n"
            "/start – start the bot and show the main menu\n"
            "/new – start a new Academic English chat\n"
            "/academic – open Academic Studio (Essay, Grammar, Paraphrase, IELTS, Vocab, Citations)\n"
            "/menu – show the main menu\n"
            "/language – change the interface language (English / Khmer)\n"
            "/help – show this help\n\n"
            "<b>Tips</b>\n"
            "• Send any essay, paragraph, or question directly to get Academic English coaching.\n"
            "• Ask in Khmer anytime if you want grammar rules or feedback explained in Khmer.\n"
            "• Upload a PDF/DOCX reading or research paper to analyze or summarize it.\n\n"
            "Your conversations are private: other users can never see them."
        ),
        "settings.title": (
            "⚙️ <b>Settings</b>\n\n"
            "Language: {language}\n"
            "Default model: <b>{model}</b>\n"
            "Response style: <b>{style}</b>\n"
            "Save history: <b>{history}</b>\n"
            "Context window: <b>{context} messages</b>"
        ),
        "settings.on": "ON",
        "settings.off": "OFF",
        "settings.style.choose": (
            "✨ <b>Response style</b>\n\nChoose how detailed the AI's answers should be:"
        ),
        "settings.style.balanced": "⚖️ Balanced",
        "settings.style.concise": "⚡ Concise",
        "settings.style.detailed": "📚 Detailed",
        "settings.style.changed": "✅ Response style updated to {style}.",
        "settings.history.enabled": "✅ Conversation history saving is now ON.",
        "settings.history.disabled": "✅ Conversation history saving is now OFF.",
        "settings.context.choose": (
            "🧠 <b>Context window</b>\n\nChoose how many recent messages the AI remembers in a conversation:"
        ),
        "settings.context.changed": "✅ Context window set to {count} messages.",
        "settings.delete.confirm": (
            "🗑 <b>Delete my data</b>\n\n"
            "This will permanently delete all of your conversations ({conversations}), "
            "documents ({documents}), and generated images ({images}).\n\n"
            "This cannot be undone. Are you sure?"
        ),
        "settings.delete.done": "✅ All of your conversations, documents, and images have been deleted.",
        "button.style": "✨ Response Style",
        "button.history_on": "💾 Save History: ON",
        "button.history_off": "💾 Save History: OFF",
        "button.context": "🧠 Context: {count}",
        "button.delete_data": "🗑 Delete My Data",
        "button.confirm_delete_all": "✅ Yes, delete everything",
        "profile.title": (
            "👤 <b>My Profile</b>\n\n"
            "Name: <b>{name}</b>\n"
            "Telegram ID: <code>{telegram_id}</code>\n"
            "Language: {language}\n"
            "Default model: <b>{model}</b>\n"
            "Response style: <b>{style}</b>\n"
            "Save history: <b>{history}</b>\n\n"
            "<b>Your activity</b>\n"
            "💬 Conversations: {conversations} ({messages} messages)\n"
            "📄 Documents: {documents}\n"
            "🎨 Images: {images}"
        ),
        "language.choose": "🌍 Choose your language:",
        "language.changed": "✅ Language changed to English.",
        "account.banned": (
            "⛔ Your account has been blocked from using this bot.\n"
            "If you believe this is a mistake, please contact the administrator."
        ),
        "account.inactive": (
            "⚠️ Your account is currently deactivated.\nPlease contact the administrator for help."
        ),
        "rate_limit.exceeded": (
            "⏳ You're sending requests too quickly. Please wait a moment and try again."
        ),
        "rate_limit.cooldown": (
            "🛑 Too many rapid requests. Please wait {seconds} seconds before trying again."
        ),
        "fallback.text": ("Please send a text message to chat with the AI, or use the menu below."),
        "error.generic": "⚠️ Something went wrong. Please try again in a moment.",
        "command.start": "Start the bot",
        "command.new": "Start a new chat",
        "command.model": "Choose AI model",
        "command.academic": "Open Academic English Studio",
        "command.menu": "Main menu",
        "command.language": "Change language",
        "command.help": "Help",
        "button.new_chat": "➕ New Chat",
        "button.switch_model": "🧠 Model",
        "button.history": "🗂 History",
        "button.continue_chat": "💬 Continue",
        "button.delete": "🗑 Delete",
        "button.confirm_delete": "✅ Yes, delete",
        "button.cancel": "❌ Cancel",
        "button.prev_page": "⬅️ Prev",
        "button.next_page": "Next ➡️",
        "chat.ready": (
            "🎓 <b>Academic AI Tutor (All-in-One)</b>\n\n"
            "Model: <b>{model}</b>\n\n"
            "Send any essay, question, Q&amp;A for literal breakdown, voice note, or PDF/DOCX "
            "paper — or reply to any message."
        ),
        "chat.ready_active": (
            "🎓 <b>Academic AI Tutor (All-in-One)</b>\n\n"
            "Conversation: <b>{title}</b>\n"
            "Model: <b>{model}</b>\n\n"
            "Send a message, voice note, or PDF/DOCX paper to continue, or reply to any message."
        ),
        "chat.new_started": (
            "🆕 <b>New conversation</b>\n\n"
            "Model: <b>{model}</b>\n\n"
            "Send any message, voice note, or document — or choose a tool below."
        ),
        "chat.continued": ("💬 Continuing <b>{title}</b>\nModel: <b>{model}</b>\n\nSend your next message."),
        "chat.fallback_note": "<i>⚡ Answered by {model} (default model was busy).</i>",
        "chat.unavailable": ("⏳ The AI service is temporarily unavailable. Please try again in a moment."),
        "chat.blocked": ("⚠️ The AI could not answer this request due to safety guidelines."),
        "chat.too_long": ("⚠️ Your message is too long. Please keep it under {limit} characters."),
        "chat.empty": "Please send a text message.",
        "history.title": (
            "🗂 <b>Conversation History</b> ({total})\n\nChoose a conversation to view or continue:"
        ),
        "history.empty": (
            "🗂 <b>Conversation History</b>\n\n"
            "You don't have any saved conversations yet. Start a chat to create one."
        ),
        "history.view": ("💬 <b>{title}</b>\nModel: <b>{model}</b> · Messages: {count}\n\n{preview}"),
        "history.no_messages": "<i>No messages yet.</i>",
        "history.not_found": "This conversation was not found or has already been deleted.",
        "history.confirm_delete": ("🗑 Delete conversation <b>{title}</b>?\n\nThis cannot be undone."),
        "history.deleted": "🗑 Conversation deleted.",
        "history.role_user": "You",
        "history.role_assistant": "AI",
        "models.title": (
            "🧠 <b>AI Models</b>\n\n"
            "Current model: <b>{model}</b>\n\n"
            "Choose the model the assistant uses for you. If it is busy, "
            "another available model answers automatically."
        ),
        "models.none": (
            "🧠 <b>AI Models</b>\n\nNo AI models are available right now. Please try again later."
        ),
        "models.selected": "✅ {model} selected.",
        "models.unavailable": "This model is no longer available. Please choose another one.",
        "category.general": "General",
        "category.reasoning": "Reasoning",
        "category.coding": "Coding",
        "category.fast": "Fast",
        "category.image": "Image",
        "category.other": "Other",
        "image.no_model": (
            "🎨 <b>Image Generation</b>\n\n"
            "No image generation model is enabled right now. Please try again later."
        ),
        "image.prompt_ask": (
            "🎨 <b>Image Generation</b>\n\nDescribe the image you want to create and send it as a message."
        ),
        "image.too_long": "⚠️ Your image description is too long. Please keep it under {limit} characters.",
        "image.blocked": "⚠️ That image prompt was blocked by safety guidelines.",
        "image.unavailable": "⏳ Image generation is temporarily unavailable. Please try again shortly.",
        "image.caption": "🎨 Generated by <b>{model}</b>",
        "doc.menu": (
            "📄 <b>Document Assistant</b>\n\n"
            "Send a <b>PDF, DOCX, TXT, CSV, or XLSX</b> file (up to {max_mb} MB) to analyze it, "
            "or choose one of your saved documents below:"
        ),
        "doc.ready": (
            "📄 <b>{name}</b> ({chunks} sections)\n\n"
            "Ask any question about this document, or tap Summarize below."
        ),
        "doc.too_large": "⚠️ File is too large. Maximum allowed size is {max_mb} MB.",
        "doc.unsupported": "⚠️ Unsupported file type. Please upload PDF, DOCX, TXT, CSV, or XLSX.",
        "doc.invalid": "⚠️ This file could not be read or its content does not match its file type.",
        "doc.empty": "⚠️ No readable text was found in this document.",
        "doc.not_found": "This document was not found or has already been deleted.",
        "doc.deleted": "🗑 Document deleted.",
        "file.generated_caption": "📎 <b>{title}</b>\nFormat: {fmt}",
        "button.summarize": "📝 Summarize",
        "button.my_documents": "📄 My documents",
        "translate.choose": (
            "🌐 <b>Translation</b>\n\nChoose a target language, then send the text you want to translate:"
        ),
        "translate.ready": (
            "🌐 <b>Translation</b>\n\nTarget: <b>{target}</b>\n\nSend any text to translate."
        ),
        "coding.ready": (
            "💻 <b>Coding Assistant</b>\n\nMode: <b>{mode}</b>\n\nSend your code or programming question."
        ),
        "coding.mode.write": "✍️ Write Code",
        "coding.mode.explain": "📖 Explain",
        "coding.mode.debug": "🐛 Debug",
        "coding.mode.review": "🔍 Review",
        "academic.all_ready": (
            "🎓 <b>Academic English Studio (All-in-One)</b>\n\n"
            "Send any text — or reply to any message — and I will automatically help with:\n"
            "• 📝 Essay coaching &amp; IELTS/TOEFL Band scoring\n"
            "• ✅ Grammar, proofreading &amp; formal paraphrasing\n"
            "• 🔍 Literal breakdown of Questions &amp; Answers\n"
            "• 📚 Academic vocabulary, collocations &amp; APA/MLA citations\n\n"
            "<i>Tip: Ask in Khmer anytime for bilingual explanations.</i>"
        ),
        "academic.ready": (
            "🎓 <b>Academic English Studio</b>\n\n"
            "Mode: <b>{mode}</b>\n"
            "{hint}\n\n"
            "<i>Tip: You can ask in Khmer for bilingual explanations.</i>"
        ),
        "academic.mode.essay": "📝 Essay Coach",
        "academic.mode.grammar": "✅ Grammar & Proofread",
        "academic.mode.paraphrase": "🔄 Academic Paraphrase",
        "academic.mode.ielts": "🎯 IELTS / TOEFL Score",
        "academic.mode.vocab": "📚 Vocab & Collocations",
        "academic.mode.citation": "📖 Citations & Style",
        "academic.mode.breakdown": "🔍 Literal Breakdown (Q&A)",
        "academic.hint.essay": (
            "Send an essay, paragraph, or topic outline for structure, thesis, and tone feedback."
        ),
        "academic.hint.grammar": "Send your English text to fix grammar, syntax, and academic register.",
        "academic.hint.paraphrase": "Send casual or draft sentences to upgrade into formal Academic English.",
        "academic.hint.ielts": (
            "Send an IELTS Task 1/2 or TOEFL essay for Band Score evaluation & Band 8+ rewrite."
        ),
        "academic.hint.vocab": (
            "Send a word, casual phrase, or topic to get Academic Word List upgrades & collocations."
        ),
        "academic.hint.citation": (
            "Send source details or a draft sentence for APA 7th, MLA 9th, or Harvard formatting."
        ),
        "academic.hint.breakdown": (
            "Send a Question & Answer (or reply to any message) for a literal word-by-word breakdown."
        ),
        "voice.no_model": (
            "🎙 <b>Voice Assistant</b>\n\n"
            "No voice transcription model is enabled right now. Please try again later."
        ),
        "voice.ready": (
            "🎙 <b>Voice Assistant</b>\n\n"
            "Send a voice message or audio file and I will transcribe it and reply."
        ),
        "voice.invalid": "⚠️ That audio file is empty or too large to process.",
        "voice.transcript_label": "Transcript",
        "voice.audio_caption": "🔊 Spoken reply ({model})",
        "voice.tts_on": "🔊 Voice reply: ON",
        "voice.tts_off": "🔇 Voice reply: OFF",
    },
    "km": {
        "welcome.new": (
            "🎓 សួស្តី <b>{name}</b>!\n\n"
            "ខ្ញុំជា <b>គ្រូបង្រៀន AI ភាសាអង់គ្លេសសិក្សា (Academic English)</b> របស់អ្នកនៅក្នុង Telegram។ "
            "ខ្ញុំអាចជួយអ្នកសរសេរអត្ថបទ Essay កែវេយ្យាករណ៍ Paraphrase ជាភាសាផ្លូវការ វាយតម្លៃពិន្ទុ IELTS/TOEFL "
            "ពាក្យសិក្សា ការដកស្រង់ឯកសារ (APA/MLA) និងពន្យល់ជាភាសាខ្មែរ។\n\n"
            "✅ សេវាកម្មនេះ <b>ឥតគិតថ្លៃ</b> សម្រាប់អ្នកប្រើប្រាស់ទាំងអស់។\n\n"
            "សូមជ្រើសរើសអ្វីដែលអ្នកចង់រៀន៖"
        ),
        "welcome.back": (
            "🎓 សូមស្វាគមន៍ការត្រឡប់មកវិញ <b>{name}</b>!\n\nសូមជ្រើសរើសឧបករណ៍ Academic English ឬចាប់ផ្តើមជជែក៖"
        ),
        "menu.title": "🎓 <b>គ្រូបង្រៀន Academic English — ម៉ឺនុយមេ</b>\n\nសូមជ្រើសរើសអ្វីដែលអ្នកចង់ហ្វឹកហាត់៖",
        "menu.chat": "💬 ជជែកជាមួយគ្រូ AI",
        "menu.academic": "🎓 Academic Studio",
        "menu.models": "🧠 ម៉ូដែល AI",
        "menu.image": "🎨 បង្កើតរូបភាព",
        "menu.document": "📄 វិភាគឯកសារសិក្សា (PDF/DOCX)",
        "menu.translate": "🌐 បកប្រែភាសាសិក្សា",
        "menu.coding": "💻 ជំនួយការសរសេរកូដ",
        "menu.voice": "🎙 ហ្វឹកហាត់និយាយ (សំឡេង)",
        "menu.history": "🗂 ប្រវត្តិការសន្ទនា",
        "menu.profile": "👤 ប្រវត្តិរូបរបស់ខ្ញុំ",
        "menu.settings": "⚙️ ការកំណត់",
        "menu.help": "❓ ជំនួយ",
        "button.back": "⬅️ ត្រឡប់ក្រោយ",
        "button.back_to_chat": "⬅️ ត្រឡប់ទៅជជែក",
        "button.main_menu": "🏠 ម៉ឺនុយមេ",
        "button.language": "🌍 ភាសា",
        "feature.unavailable": (
            "⏳ មុខងារ <b>{feature}</b> មិនទាន់អាចប្រើបាននៅឡើយទេ។\n\n"
            "យើងកំពុងរៀបចំ ហើយវានឹងត្រូវបើកឱ្យប្រើក្នុងការអាប់ដេតឆាប់ៗនេះ។"
        ),
        "help.text": (
            "❓ <b>ជំនួយ — គ្រូបង្រៀន Academic English</b>\n\n"
            "<b>ពាក្យបញ្ជា</b>\n"
            "/start – ចាប់ផ្តើម bot និងបង្ហាញម៉ឺនុយមេ\n"
            "/new – ចាប់ផ្តើមការសន្ទនា Academic English ថ្មី\n"
            "/academic – បើក Academic Studio (Essay, វេយ្យាករណ៍, Paraphrase, IELTS, ពាក្យសិក្សា, ឯកសារយោង)\n"
            "/menu – បង្ហាញម៉ឺនុយមេ\n"
            "/language – ប្តូរភាសា (អង់គ្លេស / ខ្មែរ)\n"
            "/help – បង្ហាញជំនួយនេះ\n\n"
            "<b>គន្លឹះប្រើប្រាស់</b>\n"
            "• ផ្ញើ Essay កថាខណ្ឌ ឬសំណួរណាមួយ ដើម្បីទទួលបានការកែលម្អជា Academic English។\n"
            "• អ្នកអាចសួរជាភាសាខ្មែរបានគ្រប់ពេល ដើម្បីឱ្យ AI ពន្យល់វេយ្យាករណ៍ជាភាសាខ្មែរ។\n"
            "• ផ្ញើឯកសារ PDF/DOCX ដើម្បីវិភាគ ឬសង្ខេបអត្ថបទស្រាវជ្រាវ។\n\n"
            "ការសន្ទនារបស់អ្នកជាឯកជន៖ អ្នកប្រើប្រាស់ផ្សេងទៀតមិនអាចមើលឃើញបានទេ។"
        ),
        "settings.title": (
            "⚙️ <b>ការកំណត់</b>\n\n"
            "ភាសា៖ {language}\n"
            "ម៉ូដែលលំនាំដើម៖ <b>{model}</b>\n"
            "រចនាប័ទ្មចម្លើយ៖ <b>{style}</b>\n"
            "រក្សាទុកប្រវត្តិ៖ <b>{history}</b>\n"
            "ការចងចាំសារ៖ <b>{context} សារ</b>"
        ),
        "settings.on": "បើក",
        "settings.off": "បិទ",
        "settings.style.choose": "✨ <b>រចនាប័ទ្មចម្លើយ</b>\n\nសូមជ្រើសរើសកម្រិតលម្អិតនៃចម្លើយ AI៖",
        "settings.style.balanced": "⚖️ មានតុល្យភាព",
        "settings.style.concise": "⚡ សង្ខេប",
        "settings.style.detailed": "📚 លម្អិត",
        "settings.style.changed": "✅ បានប្តូររចនាប័ទ្មចម្លើយទៅជា {style}។",
        "settings.history.enabled": "✅ បានបើកការរក្សាទុកប្រវត្តិការសន្ទនា។",
        "settings.history.disabled": "✅ បានបិទការរក្សាទុកប្រវត្តិការសន្ទនា។",
        "settings.context.choose": ("🧠 <b>ការចងចាំសារ</b>\n\nសូមជ្រើសរើសចំនួនសារចុងក្រោយដែល AI ចងចាំក្នុងការសន្ទនាមួយ៖"),
        "settings.context.changed": "✅ បានកំណត់ការចងចាំសារទៅ {count} សារ។",
        "settings.delete.confirm": (
            "🗑 <b>លុបទិន្នន័យរបស់ខ្ញុំ</b>\n\n"
            "សកម្មភាពនេះនឹងលុបការសន្ទនា ({conversations}) ឯកសារ ({documents}) "
            "និងរូបភាពដែលបានបង្កើត ({images}) របស់អ្នកទាំងអស់ជាអចិន្ត្រៃយ៍។\n\n"
            "មិនអាចត្រឡប់វិញបានទេ។ តើអ្នកប្រាកដទេ?"
        ),
        "settings.delete.done": "✅ បានលុបការសន្ទនា ឯកសារ និងរូបភាពរបស់អ្នកទាំងអស់។",
        "button.style": "✨ រចនាប័ទ្មចម្លើយ",
        "button.history_on": "💾 រក្សាទុកប្រវត្តិ៖ បើក",
        "button.history_off": "💾 រក្សាទុកប្រវត្តិ៖ បិទ",
        "button.context": "🧠 ការចងចាំ៖ {count}",
        "button.delete_data": "🗑 លុបទិន្នន័យរបស់ខ្ញុំ",
        "button.confirm_delete_all": "✅ បាទ/ចាស លុបទាំងអស់",
        "profile.title": (
            "👤 <b>ប្រវត្តិរូបរបស់ខ្ញុំ</b>\n\n"
            "ឈ្មោះ៖ <b>{name}</b>\n"
            "Telegram ID៖ <code>{telegram_id}</code>\n"
            "ភាសា៖ {language}\n"
            "ម៉ូដែលលំនាំដើម៖ <b>{model}</b>\n"
            "រចនាប័ទ្មចម្លើយ៖ <b>{style}</b>\n"
            "រក្សាទុកប្រវត្តិ៖ <b>{history}</b>\n\n"
            "<b>សកម្មភាពរបស់អ្នក</b>\n"
            "💬 ការសន្ទនា៖ {conversations} ({messages} សារ)\n"
            "📄 ឯកសារ៖ {documents}\n"
            "🎨 រូបភាព៖ {images}"
        ),
        "language.choose": "🌍 សូមជ្រើសរើសភាសា៖",
        "language.changed": "✅ បានប្តូរភាសាទៅជាភាសាខ្មែរ។",
        "account.banned": (
            "⛔ គណនីរបស់អ្នកត្រូវបានហាមឃាត់មិនឱ្យប្រើ bot នេះ។\nប្រសិនបើអ្នកគិតថានេះជាកំហុស សូមទាក់ទងអ្នកគ្រប់គ្រង។"
        ),
        "account.inactive": "⚠️ គណនីរបស់អ្នកត្រូវបានផ្អាកជាបណ្តោះអាសន្ន។\nសូមទាក់ទងអ្នកគ្រប់គ្រងដើម្បីទទួលបានជំនួយ។",
        "rate_limit.exceeded": "⏳ អ្នកកំពុងផ្ញើសំណើលឿនពេក។ សូមរង់ចាំបន្តិច រួចព្យាយាមម្តងទៀត។",
        "rate_limit.cooldown": "🛑 មានសំណើលឿនពេកច្រើនដង។ សូមរង់ចាំ {seconds} វិនាទី មុនពេលព្យាយាមម្តងទៀត។",
        "fallback.text": "សូមផ្ញើសារជាអក្សរដើម្បីជជែកជាមួយ AI ឬប្រើម៉ឺនុយខាងក្រោម។",
        "error.generic": "⚠️ មានបញ្ហាបានកើតឡើង។ សូមព្យាយាមម្តងទៀតក្នុងពេលបន្តិចទៀត។",
        "command.start": "ចាប់ផ្តើម bot",
        "command.new": "ចាប់ផ្តើមការជជែកថ្មី",
        "command.model": "ជ្រើសរើសម៉ូដែល AI",
        "command.academic": "បើក Academic English Studio",
        "command.menu": "ម៉ឺនុយមេ",
        "command.language": "ប្តូរភាសា",
        "command.help": "ជំនួយ",
        "button.new_chat": "➕ ជជែកថ្មី",
        "button.switch_model": "🧠 ម៉ូដែល",
        "button.history": "🗂 ប្រវត្តិ",
        "button.continue_chat": "💬 បន្តជជែក",
        "button.delete": "🗑 លុប",
        "button.confirm_delete": "✅ បាទ/ចាស លុប",
        "button.cancel": "❌ បោះបង់",
        "button.prev_page": "⬅️ មុន",
        "button.next_page": "បន្ទាប់ ➡️",
        "chat.ready": (
            "🎓 <b>គ្រូបង្រៀន Academic AI (រួមបញ្ចូលទាំងអស់)</b>\n\n"
            "ម៉ូដែល៖ <b>{model}</b>\n\n"
            "ផ្ញើ Essay សំណួរ ចម្លើយសម្រាប់វិភាគពាក្យផ្ទាល់ សំឡេង ឬឯកសារ PDF/DOCX — ឬ Reply លើសារណាមួយ។"
        ),
        "chat.ready_active": (
            "🎓 <b>គ្រូបង្រៀន Academic AI (រួមបញ្ចូលទាំងអស់)</b>\n\n"
            "ការសន្ទនា៖ <b>{title}</b>\n"
            "ម៉ូដែល៖ <b>{model}</b>\n\n"
            "ផ្ញើសារ សំឡេង ឬឯកសារ PDF/DOCX ដើម្បីបន្ត — ឬ Reply លើសារណាមួយ។"
        ),
        "chat.new_started": (
            "🆕 <b>ការសន្ទនាថ្មី</b>\n\nម៉ូដែល៖ <b>{model}</b>\n\nសូមផ្ញើសារ សំឡេង ឬឯកសារណាមួយ — ឬជ្រើសរើសឧបករណ៍ខាងក្រោម។"
        ),
        "chat.continued": ("💬 កំពុងបន្ត <b>{title}</b>\nម៉ូដែល៖ <b>{model}</b>\n\nសូមផ្ញើសារបន្ទាប់របស់អ្នក។"),
        "chat.fallback_note": "<i>⚡ ឆ្លើយដោយ {model} (ម៉ូដែលលំនាំដើមរវល់)។</i>",
        "chat.unavailable": ("⏳ សេវា AI មិនអាចប្រើបានជាបណ្តោះអាសន្ន។ សូមព្យាយាមម្តងទៀតក្នុងពេលបន្តិចទៀត។"),
        "chat.blocked": ("⚠️ AI មិនអាចឆ្លើយសំណើនេះបានទេ ដោយសារគោលការណ៍សុវត្ថិភាព។"),
        "chat.too_long": ("⚠️ សាររបស់អ្នកវែងពេក។ សូមសរសេរឱ្យតិចជាង {limit} តួអក្សរ។"),
        "chat.empty": "សូមផ្ញើសារជាអក្សរ។",
        "history.title": ("🗂 <b>ប្រវត្តិការសន្ទនា</b> ({total})\n\nសូមជ្រើសរើសការសន្ទនាដើម្បីមើល ឬបន្ត៖"),
        "history.empty": (
            "🗂 <b>ប្រវត្តិការសន្ទនា</b>\n\nអ្នកមិនទាន់មានប្រវត្តិការសន្ទនាដែលបានរក្សាទុកនៅឡើយទេ។ សូមចាប់ផ្តើមជជែកដើម្បីបង្កើត។"
        ),
        "history.view": ("💬 <b>{title}</b>\nម៉ូដែល៖ <b>{model}</b> · សារ៖ {count}\n\n{preview}"),
        "history.no_messages": "<i>មិនទាន់មានសារនៅឡើយទេ។</i>",
        "history.not_found": "រកមិនឃើញការសន្ទនានេះទេ ឬវាត្រូវបានលុបរួចហើយ។",
        "history.confirm_delete": ("🗑 លុបការសន្ទនា <b>{title}</b> មែនទេ?\n\nសកម្មភាពនេះមិនអាចត្រឡប់វិញបានទេ។"),
        "history.deleted": "🗑 បានលុបការសន្ទនា។",
        "history.role_user": "អ្នក",
        "history.role_assistant": "AI",
        "models.title": (
            "🧠 <b>ម៉ូដែល AI</b>\n\n"
            "ម៉ូដែលបច្ចុប្បន្ន៖ <b>{model}</b>\n\n"
            "សូមជ្រើសរើសម៉ូដែលដែលជំនួយការប្រើសម្រាប់អ្នក។ ប្រសិនបើម៉ូដែលនោះរវល់ "
            "ម៉ូដែលផ្សេងទៀតដែលអាចប្រើបាននឹងឆ្លើយដោយស្វ័យប្រវត្តិ។"
        ),
        "models.none": "🧠 <b>ម៉ូដែល AI</b>\n\nបច្ចុប្បន្នមិនមានម៉ូដែល AI ដែលអាចប្រើបានទេ។ សូមព្យាយាមម្តងទៀតនៅពេលក្រោយ។",
        "models.selected": "✅ បានជ្រើសរើស {model}។",
        "models.unavailable": "ម៉ូដែលនេះមិនអាចប្រើបានទៀតទេ។ សូមជ្រើសរើសម៉ូដែលផ្សេង។",
        "category.general": "ទូទៅ",
        "category.reasoning": "ការវែកញែក",
        "category.coding": "សរសេរកូដ",
        "category.fast": "រហ័ស",
        "category.image": "រូបភាព",
        "category.other": "ផ្សេងៗ",
        "image.no_model": (
            "🎨 <b>បង្កើតរូបភាព</b>\n\nបច្ចុប្បន្នមិនមានម៉ូដែលបង្កើតរូបភាពដែលអាចប្រើបានទេ។ សូមព្យាយាមម្តងទៀតនៅពេលក្រោយ។"
        ),
        "image.prompt_ask": ("🎨 <b>បង្កើតរូបភាព</b>\n\nសូមពិពណ៌នារូបភាពដែលអ្នកចង់បង្កើត រួចផ្ញើជាសារ។"),
        "image.too_long": "⚠️ ការពិពណ៌នារូបភាពវែងពេក។ សូមសរសេរឱ្យតិចជាង {limit} តួអក្សរ។",
        "image.blocked": "⚠️ សំណើបង្កើតរូបភាពនេះត្រូវបានរារាំងដោយគោលការណ៍សុវត្ថិភាព។",
        "image.unavailable": "⏳ សេវាបង្កើតរូបភាពមិនអាចប្រើបានជាបណ្តោះអាសន្ន។ សូមព្យាយាមម្តងទៀតក្នុងពេលបន្តិចទៀត។",
        "image.caption": "🎨 បង្កើតដោយ <b>{model}</b>",
        "doc.menu": (
            "📄 <b>ជំនួយការឯកសារ</b>\n\n"
            "សូមផ្ញើឯកសារ <b>PDF, DOCX, TXT, CSV, ឬ XLSX</b> (អតិបរមា {max_mb} MB) ដើម្បីវិភាគ "
            "ឬជ្រើសរើសឯកសាររបស់អ្នកខាងក្រោម៖"
        ),
        "doc.ready": ("📄 <b>{name}</b> ({chunks} ផ្នែក)\n\nសូមសួរសំណួរអំពីឯកសារនេះ ឬចុច សង្ខេប ខាងក្រោម។"),
        "doc.too_large": "⚠️ ឯកសារធំពេក។ ទំហំអតិបរមាគឺ {max_mb} MB។",
        "doc.unsupported": "⚠️ ប្រភេទឯកសារមិនត្រូវបានគាំទ្រទេ។ សូមផ្ញើ PDF, DOCX, TXT, CSV ឬ XLSX។",
        "doc.invalid": "⚠️ មិនអាចអានឯកសារនេះបានទេ ឬខ្លឹមសារមិនត្រូវនឹងប្រភេទឯកសារ។",
        "doc.empty": "⚠️ រកមិនឃើញអក្សរដែលអាចអានបាននៅក្នុងឯកសារនេះទេ។",
        "doc.not_found": "រកមិនឃើញឯកសារនេះទេ ឬវាត្រូវបានលុបរួចហើយ។",
        "doc.deleted": "🗑 បានលុបឯកសារ។",
        "file.generated_caption": "📎 <b>{title}</b>\nប្រភេទឯកសារ៖ {fmt}",
        "button.summarize": "📝 សង្ខេប",
        "button.my_documents": "📄 ឯកសាររបស់ខ្ញុំ",
        "translate.choose": ("🌐 <b>ការបកប្រែ</b>\n\nសូមជ្រើសរើសភាសាគោលដៅ រួចផ្ញើអក្សរដែលអ្នកចង់បកប្រែ៖"),
        "translate.ready": "🌐 <b>ការបកប្រែ</b>\n\nភាសាគោលដៅ៖ <b>{target}</b>\n\nសូមផ្ញើអក្សរដើម្បីបកប្រែ។",
        "coding.ready": ("💻 <b>ជំនួយការសរសេរកូដ</b>\n\nរបៀប៖ <b>{mode}</b>\n\nសូមផ្ញើកូដ ឬសំណួរសរសេរកម្មវិធីរបស់អ្នក។"),
        "coding.mode.write": "✍️ សរសេរកូដ",
        "coding.mode.explain": "📖 ពន្យល់",
        "coding.mode.debug": "🐛 កែកំហុស",
        "coding.mode.review": "🔍 ពិនិត្យកូដ",
        "academic.all_ready": (
            "🎓 <b>Academic English Studio (រួមបញ្ចូលទាំងអស់)</b>\n\n"
            "ផ្ញើអត្ថបទណាមួយ ឬ Reply លើសារណាមួយ ខ្ញុំនឹងជួយដោយស្វ័យប្រវត្តិ៖\n"
            "• 📝 ជួយសរសេរ Essay និងវាយតម្លៃពិន្ទុ IELTS/TOEFL\n"
            "• ✅ កែវេយ្យាករណ៍ និង Paraphrase ជាភាសាផ្លូវការ\n"
            "• 🔍 វិភាគពាក្យផ្ទាល់ (Literal Breakdown) នៃសំណួរ និងចម្លើយ\n"
            "• 📚 ពាក្យសិក្សា Collocations និងឯកសារយោង (APA/MLA)\n\n"
            "<i>គន្លឹះ៖ សួរជាភាសាខ្មែរបានគ្រប់ពេល ដើម្បីឱ្យ AI ពន្យល់ជាភាសាខ្មែរ។</i>"
        ),
        "academic.ready": (
            "🎓 <b>Academic English Studio</b>\n\n"
            "របៀប៖ <b>{mode}</b>\n"
            "{hint}\n\n"
            "<i>គន្លឹះ៖ អ្នកអាចសួរជាភាសាខ្មែរដើម្បីឱ្យ AI ពន្យល់ជាភាសាខ្មែរ។</i>"
        ),
        "academic.mode.essay": "📝 ជួយសរសេរ Essay",
        "academic.mode.grammar": "✅ កែវេយ្យាករណ៍",
        "academic.mode.paraphrase": "🔄 Paraphrase ផ្លូវការ",
        "academic.mode.ielts": "🎯 វាយតម្លៃ IELTS / TOEFL",
        "academic.mode.vocab": "📚 ពាក្យសិក្សា & Collocations",
        "academic.mode.citation": "📖 ឯកសារយោង (APA/MLA)",
        "academic.mode.breakdown": "🔍 វិភាគពាក្យផ្ទាល់ (Q&A)",
        "academic.hint.essay": "សូមផ្ញើ Essay កថាខណ្ឌ ឬគម្រោងអត្ថបទ ដើម្បីទទួលបានការវាយតម្លៃរចនាសម្ព័ន្ធ និងកែលម្អ។",
        "academic.hint.grammar": "សូមផ្ញើអត្ថបទអង់គ្លេសរបស់អ្នក ដើម្បីកែវេយ្យាករណ៍ និងរចនាប័ទ្មសិក្សា។",
        "academic.hint.paraphrase": "សូមផ្ញើប្រយោគធម្មតា ដើម្បីបម្លែងទៅជា Academic English ផ្លូវការ។",
        "academic.hint.ielts": "សូមផ្ញើ IELTS Task 1/2 ឬ TOEFL Essay ដើម្បីប៉ាន់ស្មាន Band Score និងកែលម្អទៅ Band 8+។",
        "academic.hint.vocab": "សូមផ្ញើពាក្យ ឬប្រធានបទ ដើម្បីទទួលបានពាក្យសិក្សា (AWL) និង Collocations។",
        "academic.hint.citation": "សូមផ្ញើព័ត៌មានឯកសារ ដើម្បីរៀបចំឯកសារយោងតាម APA 7th, MLA 9th ឬ Harvard។",
        "academic.hint.breakdown": (
            "សូមផ្ញើសំណួរ និងចម្លើយ (ឬ Reply លើសារណាមួយ) ដើម្បីវិភាគពាក្យផ្ទាល់ និងរចនាសម្ព័ន្ធប្រយោគ។"
        ),
        "voice.no_model": (
            "🎙 <b>ជំនួយការសំឡេង</b>\n\nបច្ចុប្បន្នមិនមានម៉ូដែលបំប្លែងសំឡេងដែលអាចប្រើបានទេ។ សូមព្យាយាមម្តងទៀតនៅពេលក្រោយ។"
        ),
        "voice.ready": ("🎙 <b>ជំនួយការសំឡេង</b>\n\nសូមផ្ញើសារសំឡេង ឬឯកសារអូឌីយ៉ូ ខ្ញុំនឹងបំប្លែងជាអក្សរ និងឆ្លើយតប។"),
        "voice.invalid": "⚠️ ឯកសារសំឡេងនេះទទេ ឬធំពេកមិនអាចដំណើរការបាន។",
        "voice.transcript_label": "អក្សរពីសំឡេង",
        "voice.audio_caption": "🔊 ការឆ្លើយតបជាសំឡេង ({model})",
        "voice.tts_on": "🔊 ឆ្លើយជាសំឡេង៖ បើក",
        "voice.tts_off": "🔇 ឆ្លើយជាសំឡេង៖ បិទ",
    },
}


def normalize_language(code: str | None) -> str:
    """Map a Telegram language_code (e.g. 'km', 'en-US') to a supported interface language."""
    if not code:
        return DEFAULT_LANGUAGE
    base = code.split("-")[0].lower()
    return base if base in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE


def t(lang: str | None, key: str, **kwargs: object) -> str:
    """Translate `key`. Falls back to English, then to the key itself (so a missing text is visible)."""
    lang = lang if lang in TRANSLATIONS else DEFAULT_LANGUAGE
    text = TRANSLATIONS[lang].get(key) or TRANSLATIONS[DEFAULT_LANGUAGE].get(key) or key
    return text.format(**kwargs) if kwargs else text
