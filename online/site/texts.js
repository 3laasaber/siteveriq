"use strict";
/* Texts of both pages, and the choice of the language. Nothing is loaded from elsewhere. */
const TEXTS = {
  en: {
    lang: "العربية", list: "Online list", hero: "Find out what is broken on your website, before your customers do",
    heroText: "IronEye opens your site in a real browser, clicks through it, tries the cart and the forms, and shows you every problem with a picture and a way to fix it. It runs on your own computer.",
    "get.windows": "Download for Windows ({mb} MB)", "get.linux": "Download for Linux ({mb} MB)", noFiles: "The download is not published yet.", sum: "SHA-256:",
    start: "How to start", start1: "Download the file and extract it.", start2: "Open the folder and start “Start IronEye”. Nothing is installed.", start3: "Scan the practice shop first. Then your own site.",
    stays: "What stays with you", stays1: "Your scans, pictures, recordings and reports stay on your computer. You need no account, no card and, for sites on your own computer, no internet.",
    stays2: "If you like, short summaries of websites that you choose go into an online list, so that you can look at them on your phone. It is off until you turn it on.",
    know: "Good to know", know1: "Windows shows “unknown publisher”, because the file is not signed yet.", know2: "It tests while your computer is on. A switched-off computer tests nothing.", know3: "There is no version for Mac yet.",
    unset: "The online list is not set up here. IronEye works completely without it.",
    doorText: "Summaries from your computers, if you turned that on there. Pictures, addresses and findings are not here; they stay on your computer.",
    email: "Email", password: "Password", passwordHelp: "At least 10 characters.", signIn: "Sign in", signUp: "Create an account", signOut: "Sign out",
    sites: "Websites", again: "Refresh", none: "No summaries yet. Connect a computer below, choose a website there, and scan it.",
    site: "Website", score: "Score", checked: "Checked", problems: "Problems", when: "Last scan", withheld: "Too little checked", "problems.of": "{high} high, {medium} medium, {low} low",
    computers: "Computers", pair: "Connect a computer", lineText: "On that computer open IronEye, “This computer”, “Online list”, and paste this line. It works once.",
    copy: "Copy the line", copied: "Copied", left: "Works for {n} more seconds", over: "This line is too old. Ask for a new one.",
    remove: "Remove", removed: "removed", never: "has sent nothing yet", last: "last sent {at}", noPcs: "No computer is connected.",
    data: "Your data", dataText: "Summaries are kept for 400 days. Deleting them here changes nothing on your computers.", empty: "Delete all summaries", gone: "Delete the account",
    "sure.remove": "Remove “{name}”? It cannot send anything any more.", "sure.empty": "Delete all summaries from the online list?", "sure.gone": "Delete your account with everything in this list? It cannot be undone.",
    yes: "Yes, do it", no: "Cancel", confirm: "Look into your email, open the link there, and then sign in here.",
    "why.away": "The online list cannot be reached now. Your scans are on your computer and are not affected.", "why.quota": "The online list has used up its free amount for now. Your scans are on your computer and are not affected.",
    "why.login": "This email and password do not match.", "why.busy": "Too many attempts. Wait a few minutes.", "why.over": "You were signed out. Sign in again.", "why.signup": "The account could not be created. Is there one with this email already?",
  },
  ar: {
    lang: "English", list: "القائمة الأونلاين", hero: "اعرف ما الذي لا يعمل في موقعك قبل أن يعرفه عملاؤك",
    heroText: "يفتح IronEye موقعك في متصفح حقيقي، ويتنقل فيه، ويجرب السلة والنماذج، ثم يريك كل مشكلة بصورتها وطريقة إصلاحها. وهو يعمل على كمبيوترك أنت.",
    "get.windows": "نزّل نسخة ويندوز ({mb} ميجابايت)", "get.linux": "نزّل نسخة لينكس ({mb} ميجابايت)", noFiles: "ملف التنزيل لم يُنشر بعد.", sum: "‏SHA-256:",
    start: "كيف تبدأ", start1: "نزّل الملف وفك ضغطه.", start2: "افتح المجلد وشغّل «Start IronEye». لا شيء يُثبَّت على الجهاز.", start3: "افحص متجر التدريب أولًا، ثم موقعك.",
    stays: "ما الذي يبقى عندك", stays1: "فحوصاتك وصورك وتسجيلاتك وتقاريرك تبقى على كمبيوترك. لا تحتاج إلى حساب ولا بطاقة، ولا إلى إنترنت للمواقع الموجودة على جهازك.",
    stays2: "إن أردت، تذهب ملخصات قصيرة للمواقع التي تختارها إلى قائمة أونلاين لتراها من هاتفك. وهي متوقفة حتى تشغّلها أنت.",
    know: "من المفيد أن تعرف", know1: "يعرض ويندوز «ناشر غير معروف»، لأن الملف غير موقّع بعد.", know2: "يعمل الفحص والكمبيوتر مفتوح. الكمبيوتر المغلق لا يفحص شيئًا.", know3: "لا توجد نسخة لأجهزة Mac بعد.",
    unset: "القائمة الأونلاين غير مُعدّة هنا. يعمل IronEye كاملًا من دونها.",
    doorText: "ملخصات من أجهزتك، إن شغّلت ذلك عليها. الصور والعناوين وتفاصيل المشاكل ليست هنا، بل تبقى على كمبيوترك.",
    email: "البريد الإلكتروني", password: "كلمة المرور", passwordHelp: "10 أحرف على الأقل.", signIn: "ادخل", signUp: "أنشئ حسابًا", signOut: "اخرج",
    sites: "المواقع", again: "حدّث", none: "لا توجد ملخصات بعد. اربط كمبيوتر من الأسفل، واختر عليه موقعًا، ثم افحصه.",
    site: "الموقع", score: "الدرجة", checked: "ما فُحص", problems: "المشاكل", when: "آخر فحص", withheld: "فُحص القليل", "problems.of": "{high} خطيرة، {medium} متوسطة، {low} بسيطة",
    computers: "الأجهزة", pair: "اربط كمبيوتر", lineText: "على ذلك الكمبيوتر افتح IronEye ثم «هذا الكمبيوتر» ثم «القائمة الأونلاين» والصق هذا السطر. يعمل مرة واحدة.",
    copy: "انسخ السطر", copied: "نُسخ", left: "يعمل {n} ثانية أخرى", over: "انتهت مدة هذا السطر. اطلب سطرًا جديدًا.",
    remove: "أزِله", removed: "أُزيل", never: "لم يرسل شيئًا بعد", last: "آخر إرسال {at}", noPcs: "لا يوجد كمبيوتر مربوط.",
    data: "بياناتك", dataText: "تُحفظ الملخصات 400 يوم. حذفها هنا لا يغيّر شيئًا على أجهزتك.", empty: "احذف كل الملخصات", gone: "احذف الحساب",
    "sure.remove": "إزالة «{name}»؟ لن يستطيع إرسال أي شيء بعدها.", "sure.empty": "حذف كل الملخصات من القائمة الأونلاين؟", "sure.gone": "حذف حسابك وكل ما في هذه القائمة؟ لا يمكن التراجع.",
    yes: "نعم، نفّذ", no: "إلغاء", confirm: "افتح بريدك واضغط على الرابط، ثم ادخل من هنا.",
    "why.away": "لا يمكن الوصول إلى القائمة الأونلاين الآن. فحوصاتك على كمبيوترك ولم تتأثر.", "why.quota": "استهلكت القائمة الأونلاين حصتها المجانية مؤقتًا. فحوصاتك على كمبيوترك ولم تتأثر.",
    "why.login": "البريد وكلمة المرور غير متطابقين.", "why.busy": "محاولات كثيرة. انتظر بضع دقائق.", "why.over": "انتهت جلستك. ادخل من جديد.", "why.signup": "تعذّر إنشاء الحساب. هل يوجد حساب بهذا البريد؟",
  },
};
const store = (() => { try { return window.localStorage; } catch { return null; } })();
let lang = store?.getItem("lang") ?? (navigator.language?.startsWith("ar") ? "ar" : "en");
const t = (key, with_ = {}) => (TEXTS[lang][key] ?? key).replace(/\{(\w+)\}/g, (_, k) => with_[k] ?? "");
const locale = () => lang === "ar" ? "ar-EG" : "en-GB";
const num = (n) => new Intl.NumberFormat(locale()).format(n);
const $ = (id) => document.getElementById(id);

function speak() {
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  for (const el of document.querySelectorAll("[data-t]")) el.textContent = t(el.dataset.t);
  $("lang").textContent = t("lang");
  $("lang").lang = lang === "ar" ? "en" : "ar";
  window.spoken?.();
}
$("lang").addEventListener("click", () => {
  lang = lang === "ar" ? "en" : "ar";
  store?.setItem("lang", lang);
  speak();
});
