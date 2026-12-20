"use client";

import { PublicChrome } from "./PublicChrome";
import { BRAND } from "@/lib/brand";
import { usePrefs } from "@/lib/prefs";

/** Set by the operator at build time; until then the pages say so instead of inventing a company. */
const COMPANY = process.env.NEXT_PUBLIC_LEGAL_NAME ?? "";
const EMAIL = process.env.NEXT_PUBLIC_SUPPORT_EMAIL ?? "";
/** Set to the approval date (for example 2027-01-31) once a lawyer has approved the texts. */
const APPROVED = process.env.NEXT_PUBLIC_LEGAL_APPROVED ?? "";

type Section = [string, string[]];
type Doc = { title: string; sections: Section[] };

const DOCS: Record<"terms" | "privacy" | "refunds", Record<"en" | "ar", Doc>> = {
  terms: {
    en: { title: "Terms of service", sections: [
      ["What the service does", [
        `${BRAND} opens a website in a real browser, uses it like a visitor, and reports the faults it observed with pictures. It can also check the site's home page at intervals.`,
        "It is a quality check. It is not a penetration test, a security certificate or a legal accessibility audit. A scan that finds nothing does not prove there are no faults."]],
      ["Sites you may scan", [
        "You may scan only sites you own or are authorised to test. You must prove control of the exact domain, and the proof has to be renewed.",
        "You may not use the service to disrupt a site, to collect other people's personal data, or to get around a site's protection."]],
      ["Scans submit forms", [
        "A scan fills in and sends forms for real, so it can create test orders or messages on your site. Use a test copy when you have one. You are responsible for what your site does with those submissions."]],
      ["Your account", [
        "Keep your password to yourself and give accurate contact details. The owner of an organization decides who joins it and is responsible for its use.",
        "You can delete your account at any time from Settings."]],
      ["Plans and payment", [
        "Prices are on the price page. A paid period lasts the number of days shown there and does not renew by itself. Unused scans of a plan end with its period."]],
      ["Availability and liability", [
        "The service can be interrupted for maintenance or faults. [To be completed by the lawyer: liability limits, governing law and dispute handling for the operator's country.]"]],
      ["Ending use", [
        "Accounts that scan sites without authorisation can be suspended. [To be completed by the lawyer: notice periods and changes to these terms.]"]],
    ] },
    ar: { title: "شروط الخدمة", sections: [
      ["ما الذي تقدمه الخدمة", [
        `تفتح ${BRAND} الموقع في متصفح حقيقي وتستخدمه كزائر، ثم تعرض الأخطاء التي لاحظتها مع صورها. ويمكنها أيضًا مراجعة الصفحة الرئيسية على فترات.`,
        "هذا فحص جودة. ليس اختبار اختراق ولا شهادة أمان ولا تدقيقًا قانونيًا لسهولة الوصول. والفحص الذي لا يجد شيئًا لا يثبت خلو الموقع من الأخطاء."]],
      ["المواقع المسموح بفحصها", [
        "تفحص فقط المواقع التي تملكها أو لديك إذن باختبارها. يجب أن تثبت سيطرتك على النطاق نفسه، وأن تجدد الإثبات.",
        "لا يجوز استخدام الخدمة لتعطيل موقع، أو لجمع بيانات أشخاص آخرين، أو لتجاوز حماية أي موقع."]],
      ["الفحص يرسل النماذج", [
        "يملأ الفحص النماذج ويرسلها فعلًا، فقد ينشئ طلبات أو رسائل تجريبية على موقعك. استخدم نسخة تجريبية إن وُجدت. وأنت مسؤول عما يفعله موقعك بهذه البيانات."]],
      ["حسابك", [
        "احتفظ بكلمة مرورك لنفسك وقدّم بيانات اتصال صحيحة. مالك المؤسسة يقرر من ينضم إليها وهو مسؤول عن استخدامها.",
        "يمكنك حذف حسابك في أي وقت من الإعدادات."]],
      ["الباقات والدفع", [
        "الأسعار في صفحة الأسعار. مدة الفترة المدفوعة هي عدد الأيام المذكور هناك ولا تتجدد تلقائيًا. والفحوص غير المستخدمة من الباقة تنتهي بانتهاء فترتها."]],
      ["توفر الخدمة والمسؤولية", [
        "قد تتوقف الخدمة للصيانة أو بسبب عطل. [يستكملها المحامي: حدود المسؤولية والقانون الحاكم وطريقة حل النزاعات في بلد المشغّل.]"]],
      ["إنهاء الاستخدام", [
        "يمكن إيقاف الحسابات التي تفحص مواقع دون إذن. [يستكملها المحامي: مدد الإخطار وتعديل هذه الشروط.]"]],
    ] },
  },
  privacy: {
    en: { title: "Privacy policy", sections: [
      ["What is stored", [
        "Account: your name, email address, a one-way hash of your password, your display preferences and the organizations you belong to.",
        "Scans: the addresses visited, the steps taken, the faults found and pictures of the pages. If a page shows personal data, its picture can contain it.",
        "Monitoring: response status and time, certificate and DNS details, and alerts.",
        "Payments: the item, the amount and the status. Card details are never entered in this service."]],
      ["Cookies and tracking", [
        "One cookie keeps you signed in. Your colour and language choices are kept in your browser. There are no advertising or analytics trackers."]],
      ["Who can see it", [
        "Members of your organization. Organizations cannot see each other's data.",
        "If the operator turns on AI planning, text from the scanned pages is sent to Anthropic, the AI provider, to choose the next step. Whether it is on is shown in Settings.",
        "[To be completed by the operator: the hosting, email and payment companies used, and their countries.]"]],
      ["How long it is kept", [
        "Until you delete it. Deleting your account removes it, and removes any organization of which you are the only member, with its scans, pictures, domains and monitors.",
        "Payment records are kept for accounting. They hold ids and amounts, without a name or an email address. Copies can remain in backups until those are replaced."]],
      ["Your choices", [
        "An organization's owner can download its data from Settings. Anyone can delete their own account there. For anything else, write to the contact below."]],
    ] },
    ar: { title: "سياسة الخصوصية", sections: [
      ["ما الذي نخزّنه", [
        "الحساب: اسمك وبريدك الإلكتروني وبصمة كلمة مرورك (لا يمكن استرجاع الكلمة منها) وتفضيلات العرض والمؤسسات التي تنتمي إليها.",
        "الفحوص: العناوين التي زارتها والخطوات والأخطاء وصور الصفحات. وإن ظهرت بيانات شخصية في صفحة فقد تظهر في صورتها.",
        "المراقبة: حالة الاستجابة وزمنها وبيانات الشهادة وDNS والتنبيهات.",
        "المدفوعات: البند والمبلغ والحالة. لا تُكتب بيانات البطاقة داخل هذه الخدمة أبدًا."]],
      ["ملفات الارتباط والتتبع", [
        "ملف ارتباط واحد يبقيك مسجّلًا. واختيارات الألوان واللغة تُحفظ في متصفحك. لا توجد أدوات تتبع للإعلانات أو الإحصاءات."]],
      ["من يمكنه رؤيتها", [
        "أعضاء مؤسستك. ولا ترى أي مؤسسة بيانات مؤسسة أخرى.",
        "إذا شغّل المشغّل التخطيط بالذكاء الاصطناعي، يُرسل نص من الصفحات المفحوصة إلى شركة Anthropic لاختيار الخطوة التالية. وتظهر حالة تشغيله في الإعدادات.",
        "[يستكملها المشغّل: شركات الاستضافة والبريد والدفع المستخدمة وبلدانها.]"]],
      ["مدة الاحتفاظ", [
        "حتى تحذفها. حذف حسابك يزيلها، ويزيل أي مؤسسة أنت عضوها الوحيد بفحوصها وصورها ونطاقاتها ومراقباتها.",
        "تبقى سجلات المدفوعات للمحاسبة، وفيها معرّفات ومبالغ دون اسم أو بريد إلكتروني. وقد تبقى نسخ في النسخ الاحتياطية حتى تُستبدل."]],
      ["اختياراتك", [
        "يمكن لمالك المؤسسة تنزيل بياناتها من الإعدادات، ويمكن لأي شخص حذف حسابه منها. ولأي طلب آخر راسل جهة الاتصال أدناه."]],
    ] },
  },
  refunds: {
    en: { title: "Refunds", sections: [
      ["What can be refunded", [
        "The unused part of a payment. For a plan, that is the share of its scans not used yet while the period is running. For extra scans, the share still left. For an extra monitored site, the full price."]],
      ["What happens", [
        "A refunded plan ends at once. Refunded scans or monitoring places are removed from the account."]],
      ["Scans that failed through our fault", [
        "A scan that did no work because of a fault on our side, or that you cancelled before its first step, is returned to your balance automatically."]],
      ["How to ask", [
        "The organization's owner can ask from the Billing page. [To be completed by the operator and the lawyer: the time limit, how long the money takes to arrive, and any rights consumers have by law.]"]],
    ] },
    ar: { title: "استرداد المبالغ", sections: [
      ["ما الذي يمكن استرداده", [
        "الجزء غير المستخدم من الدفعة. في الباقة: نسبة الفحوص التي لم تُستخدم بعد أثناء سريان الفترة. وفي الفحوص الإضافية: النسبة المتبقية. وفي مراقبة موقع إضافي: السعر كاملًا."]],
      ["ما الذي يحدث", [
        "الباقة المستردة تنتهي فورًا. وتُزال من الحساب الفحوص أو أماكن المراقبة المستردة."]],
      ["الفحوص التي فشلت بسببنا", [
        "الفحص الذي لم ينجز شيئًا بسبب عطل لدينا، أو الذي ألغيته قبل خطوته الأولى، يعود إلى رصيدك تلقائيًا."]],
      ["كيف تطلبه", [
        "يطلبه مالك المؤسسة من صفحة الفوترة. [يستكملها المشغّل والمحامي: المهلة، ومدة وصول المبلغ، وحقوق المستهلك في القانون.]"]],
    ] },
  },
};

export function LegalPage({ doc }: { doc: keyof typeof DOCS }) {
  const { lang } = usePrefs();
  const ar = lang === "ar";
  const d = DOCS[doc][lang];
  return (
    <PublicChrome>
      <article className="pub legal">
        <h1>{d.title}</h1>
        {APPROVED ? (
          <p className="pub-lead">{ar ? "سارية منذ" : "In force since"} <bdi>{APPROVED}</bdi></p>
        ) : (
          <p className="notice" data-testid="legal-draft">
            {ar ? "مسودة لم يراجعها محامٍ بعد، وليست سارية." : "Draft. A lawyer has not reviewed it yet, and it is not in force."}
          </p>
        )}
        {d.sections.map(([h, ps]) => (
          <section key={h}>
            <h2>{h}</h2>
            {ps.map((p) => <p key={p}>{p}</p>)}
          </section>
        ))}
        <section>
          <h2>{ar ? "التواصل" : "Contact"}</h2>
          <p>
            {COMPANY || (ar ? "[اسم الشركة]" : "[company name]")}{ar ? "، " : ", "}
            {EMAIL ? <a href={`mailto:${EMAIL}`} dir="ltr">{EMAIL}</a> : ar ? "[بريد الدعم]" : "[support email]"}
          </p>
        </section>
      </article>
    </PublicChrome>
  );
}
