import { BRAND } from "@/lib/brand";

/** Landing copy, kept apart from the app's strings: the Arabic here is spoken Egyptian, the app's is formal. */
const en = {
  title: "Find your site's faults", titleEm: "before your customers do",
  lead: `The ${BRAND} owl walks your site like any customer: she opens the pages, fills in the forms and adds up the cart. She comes back with every fault, its picture and how to fix it.`,
  watch: "Watch her work", start: "Start free", open: "Open command center", signIn: "Sign in",
  props: ["Cart", "Forms", "Links", "Safety"], owlAlt: "The owl holding a magnifying glass",
  navDoes: "What she does", navDemo: "See a scan", navPrices: "Prices", navFaq: "Questions",
  patrolTitle: "The owl inside a shop",
  patrolLead: "These pictures were taken during a real scan of a practice shop we built with faults in it. She stops where the browser measured each one.",
  stats: ["planted faults caught", "steps in the browser", "browser time", "score out of 100"], sec: "s",
  doesTitle: "Work for a whole team", doesLead: "All of this is checked in one scan. Monitoring carries on afterwards.",
  features: [
    ["cart", "Checks the cart's sums", "Price times quantity and the subtotal, line by line. The fault that costs you money without showing."],
    ["rtl", "Tries it in Arabic", "Types an Arabic name into the form to see whether it goes through or crashes, and checks right-to-left pages."],
    ["form", "Argues with forms", "Leaves required fields empty to see if your site accepts it, and reports passwords sent without protection."],
    ["link", "Finds broken links", "And the pictures and files that do not load."],
    ["peek", "Looks from a phone", "Opens the page at phone size and points at whatever spills off the screen."],
    ["bug", "Catches hidden errors", "Server and JavaScript errors your customer feels but never reports, and code left showing in the page."],
    ["bell", "Tells you when the site is down", "Every 15 minutes, every hour or every day. You choose."],
    ["report", "Hands you a report to send", "In Arabic or English, with your company's name and logo."],
  ] as [string, string, string][],
  more: ["Faint text", "Oversized pictures", "Loading time", "Screen-reader checks", "HTTPS certificate", "DNS changes"],
  evTitle: "The full record of that scan", evLead: "For whoever will fix the faults: every step, its picture and its recorded hash.", evOpen: "Show every step",
  faqTitle: "Before you ask",
  faq: [
    ["Can I scan any site?", "Only your own. You prove it is yours with a DNS record or a small file, and then the scan can start."],
    ["Could a scan break something?", "The owl avoids delete buttons, never leaves your site and has a limit on time and steps. She does submit forms for real, so start with a test copy of your site if you have one."],
    ["Do I need to be a programmer?", "No. Each fault is written in plain words with a picture and how to fix it. The technical details are there if you want to pass them on."],
    ["Is this a penetration test?", "No. It is a quality check with monitoring and protection advice. It does not try to break in."],
    ["Does a clean scan mean no faults?", "No. It means none were found in the pages she visited within the limits you set."],
  ] as [string, string][],
  endTitle: "Let the owl take a walk", endLead: "Start with the free trial. No card needed.",
  footer: "Payments are in test mode: nothing is charged.",
};

const ar: typeof en = {
  title: "اعرف عيوب موقعك", titleEm: "قبل زباينك",
  lead: `بومة ${BRAND} بتلف في موقعك زي أي زبون: تفتح الصفحات، وتملا الفورمات، وتراجع حساب السلة. وترجعلك بكل غلطة ومعاها صورتها وطريقة إصلاحها.`,
  watch: "شوفها وهي بتفحص", start: "ابدأ مجانًا", open: "افتح لوحة التحكم", signIn: "تسجيل الدخول",
  props: ["السلة", "الفورمات", "اللينكات", "الحماية"], owlAlt: "البومة ماسكة عدسة مكبرة",
  navDoes: "بتعمل إيه", navDemo: "شوف فحص", navPrices: "الأسعار", navFaq: "أسئلة",
  patrolTitle: "البومة جوه متجر",
  patrolLead: "الصور دي من فحص حقيقي لمتجر تجريبي عملناه وحطينا فيه أخطاء. البومة بتقف عند المكان اللي المتصفح قاس فيه كل غلطة.",
  stats: ["أخطاء مزروعة اتمسكت", "خطوة في المتصفح", "وقت المتصفح", "الدرجة من 100"], sec: "ث",
  doesTitle: "شغلانة فريق كامل", doesLead: "كل ده بيتراجع في الفحص الواحد، وبعده المراقبة مكمّلة لوحدها.",
  features: [
    ["cart", "تراجع حساب السلة", "السعر في الكمية، والمجموع الفرعي، سطر سطر. الغلطة اللي بتخسّرك من غير ما تظهر."],
    ["rtl", "تجرّب بالعربي", "تكتب اسم عربي في الفورم وتشوف هيعدي ولا يقع، وتتأكد إن الصفحة من اليمين للشمال."],
    ["form", "تعاند الفورمات", "تسيب الخانات الإجبارية فاضية وتشوف الموقع هيقبل ولا لأ، وتبلّغك لو الباسورد بيتبعت من غير حماية."],
    ["link", "تلاقي اللينكات المكسورة", "وكمان الصور والملفات اللي مش بتحمّل."],
    ["peek", "تبص من الموبايل", "تفتح الصفحة بمقاس الموبايل وتشاور على أي حاجة طالعة بره الشاشة."],
    ["bug", "تصطاد الأخطاء المستخبية", "أعطال السيرفر وJavaScript اللي الزبون بيحس بيها ومش بيبلّغك، والكود اللي ظاهر في الصفحة بالغلط."],
    ["bell", "تنبّهك لو الموقع وقع", "بتعدّي عليه كل 15 دقيقة، أو كل ساعة، أو كل يوم. إنت تختار."],
    ["report", "تسلّمك تقرير يتبعت", "عربي أو إنجليزي، باسم شركتك ولوجوها."],
  ],
  more: ["الكلام الباهت", "الصور التقيلة", "وقت التحميل", "فحوص لقارئ الشاشة", "شهادة HTTPS", "تغييرات DNS"],
  evTitle: "سجل الفحص ده بالكامل", evLead: "للي هيصلّح الأخطاء: كل خطوة وصورتها وبصمتها المسجّلة.", evOpen: "اعرض كل الخطوات",
  faqTitle: "قبل ما تسأل",
  faq: [
    ["ينفع أفحص أي موقع؟", "لأ، موقعك بس. بتثبت إنه بتاعك بسجل DNS أو ملف صغير، وبعدها الفحص يبدأ."],
    ["ممكن الفحص يبوّظ حاجة؟", "البومة بتتجنب أزرار الحذف، ومش بتخرج بره موقعك، وليها حد أقصى للوقت والخطوات. بس بتبعت الفورمات فعلًا، فالأفضل تبدأ بنسخة تجريبية من موقعك لو عندك."],
    ["لازم أكون مبرمج؟", "لأ. كل غلطة مكتوبة بكلام عادي ومعاها صورة وطريقة إصلاحها. والتفاصيل التقنية موجودة لو هتبعتها للمبرمج."],
    ["ده فحص اختراق؟", "لأ. ده فحص جودة ومراقبة ونصايح حماية، ومش بيحاول يخترق موقعك."],
    ["لو الفحص طلع سليم، يبقى مفيش أخطاء؟", "لأ. معناه إن مفيش أخطاء ظهرت في الصفحات اللي زارتها، في حدود الوقت والخطوات اللي حددتها."],
  ],
  endTitle: "سيب البومة تلف لفة", endLead: "ابدأ بالتجربة المجانية، من غير كارت.",
  footer: "الدفع في وضع الاختبار: مفيش أي مبلغ بيتخصم.",
};

export const COPY = { en, ar };
