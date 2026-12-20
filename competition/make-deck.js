// Builds the pitch deck in Arabic and English:  node make-deck.js
// Needs pptxgenjs, and the skill's applyTheme (path in APPLY_THEME). Pictures come from ./shots (real screens of the demo).
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.APPLY_THEME);

const THEME = {
  name: "IronEye", headFontFace: "Arial", bodyFontFace: "Arial",
  colors: { dk1: "24120A", lt1: "FFFFFF", dk2: "5F4A3C", lt2: "FFF3DF", accent1: "0F6A51", accent2: "FFB01F", accent3: "B3261E",
    accent4: "C9BBAF", accent5: "DCEFDF", accent6: "1A0C05", hlink: "0F6A51", folHlink: "5F4A3C" },
};
const W = 13.333;

async function build(ar) {
  const L = (a, e) => (ar ? a : e);
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  pres.rtlMode = ar;
  pres.title = "IronEye";
  const C = pres.SchemeColor;
  const side = ar ? "right" : "left";
  /** Positions are written for English and mirrored for Arabic. */
  const at = (x, y, w, h) => ({ x: ar ? W - x - w : x, y, w, h });
  const txt = { align: side, rtlMode: ar, margin: 0, isTextBox: true, lang: ar ? "ar-EG" : "en-US" };
  const ph = (name, type, box, o) => ({ placeholder: { options: { name, type, ...box, align: side, rtlMode: ar, margin: 0, ...o }, text: "" } });
  pres.defineSlideMaster({
    title: "Cover", background: { color: C.accent6 },
    objects: [ph("title", "title", at(0.8, 2.2, 6.6, 1.5), { fontSize: 60, bold: true, color: C.accent2, valign: "bottom" }),
      ph("body", "body", at(0.8, 3.95, 6.4, 1.6), { fontSize: 24, color: C.background1, valign: "top" })],
  });
  pres.defineSlideMaster({
    title: "Content", background: { color: C.background1 },
    objects: [ph("title", "title", at(0.7, 0.45, 11.9, 1.0), { fontSize: 36, bold: true, color: C.text1, valign: "middle" }),
      { text: { text: "IronEye", options: { ...at(0.7, 7.0, 3, 0.3), fontSize: 10, color: C.text2, align: side, margin: 0 } } }],
    slideNumber: { ...at(12.0, 7.0, 0.6, 0.3), fontSize: 10, color: C.text2, align: ar ? "left" : "right" },
  });
  const section = (title) => (pres.addSection({ title }), title);
  let sec;
  const slide = (title, notes, layout = "Content") => {
    const s = pres.addSlide({ masterName: layout, sectionTitle: sec });
    s.addText(title, { placeholder: "title", rtlMode: ar, align: side });
    s.addNotes(notes);
    return s;
  };
  const card = (s, name, x, y, w, h, fill = C.background2) =>
    s.addShape(pres.ShapeType.roundRect, { ...at(x, y, w, h), rectRadius: 0.12, fill: { color: fill }, line: { color: fill }, objectName: name });
  const say = (s, text, x, y, w, h, o = {}) => s.addText(text, { ...txt, ...at(x, y, w, h), fontSize: 16, color: C.text1, valign: "top", ...o });
  const owl = (s, file, x, y, size, alt) => s.addImage({ path: path.join(__dirname, "shots", file), ...at(x, y, size, size), altText: alt });
  const picture = (s, file, x, y, w, h, alt) => {
    card(s, "Frame", x - 0.08, y - 0.08, w + 0.16, h + 0.16, C.accent4);
    s.addImage({ path: path.join(__dirname, "shots", `${file}-${ar ? "ar" : "en"}.png`), ...at(x, y, w, h), altText: alt });
  };

  sec = section(L("الفكرة", "Idea"));
  let s = slide("IronEye", L("عرّف نفسك والمشروع في 20 ثانية.", "Introduce yourself and the project in 20 seconds."), "Cover");
  s.addText(L("يفحص موقعك كما يستخدمه الزبون، ويعطيك الإصلاح، ثم يثبت أنه نجح", "Checks your site the way a customer uses it, gives you the fix, then proves it worked"),
    { placeholder: "body", rtlMode: ar, align: side });
  owl(s, "owl.png", 7.9, 1.3, 4.9, "IronEye owl");

  s = slide(L("صاحب الموقع آخر من يعرف أن موقعه به مشكلة", "The owner is the last to know the site is broken"),
    L("الأمثلة الثلاثة موجودة في متجر الاختبار ونعرضها في التجربة الحية.", "All three examples exist in our test shop and appear in the live demo."));
  [[L("25.00", "25.00"), L("مجموع السلة محسوب غلط", "The cart total is wrong"), L("الزبون يرى رقمًا لا يساوي مجموع المنتجات. الفحص الأمني لا يبحث عن هذا.", "Customers see a number that is not the sum of the items. A security scan does not look for this.")],
    ["500", L("النموذج يتعطل مع العربي", "The form crashes on Arabic text"), L("صفحة الطلب ترجع خطأ عندما يكتب الزبون اسمه بالعربي.", "The order page fails when a customer types an Arabic name.")],
    ["CSP", L("حماية أساسية غير موجودة", "A basic protection is missing"), L("الأدوات تكتب اسم الإعداد الناقص بالإنجليزية، وتترك صاحب الموقع يبحث عن معناه.", "Tools print the name of the missing setting and leave the owner to find out what it means.")],
  ].forEach(([big, head, body], i) => {
    const x = 0.7 + i * 4.05;
    card(s, `Problem ${i + 1}`, x, 1.8, 3.8, 4.6);
    say(s, big, x + 0.35, 2.1, 3.1, 1.0, { fontSize: 54, bold: true, color: C.accent3, align: side });
    say(s, head, x + 0.35, 3.3, 3.1, 0.95, { fontSize: 22, bold: true });
    say(s, body, x + 0.35, 4.4, 3.1, 1.8, { color: C.text2 });
  });

  sec = section(L("المنتج", "Product"));
  s = slide(L("من إثبات الملكية إلى إثبات الإصلاح", "From proof of ownership to proof of the fix"),
    L("اشرح الخطوات الأربع، ثم انتقل للتجربة الحية.", "Walk through the four steps, then switch to the live demo."));
  [[L("أثبت الملكية", "Verify"), L("سجل DNS أو ملف على الموقع، ثم إقرار بالتصريح قبل كل فحص", "A DNS record or a file on the site, then permission before every scan")],
    [L("افحص", "Scan"), L("متصفح حقيقي يتنقل ويملأ النماذج ويراجع الوظائف والأمان والأداء", "A real browser navigates, fills forms and checks function, security and speed")],
    [L("أصلح", "Fix"), L("شرح بالعربي والإنجليزي، وكود جاهز عندما يكون الحل كودًا", "Plain Arabic and English, with ready code when the fix is code")],
    [L("أثبت", "Prove"), L("فحص ثانٍ يبيّن ما اختفى وما بقي وما استجد", "A second scan shows what is gone, what remains and what is new")],
  ].forEach(([head, body], i) => {
    const x = 0.7 + i * 3.04;
    card(s, `Step ${i + 1}`, x, 2.0, 2.78, 3.9, i === 3 ? C.accent5 : C.background2);
    s.addText(String(i + 1), { ...at(x + 0.3, 2.3, 0.8, 0.8), shape: pres.ShapeType.ellipse, fill: { color: C.accent1 }, color: C.background1, bold: true, fontSize: 24, align: "center", valign: "middle", margin: 0, objectName: `Number ${i + 1}` });
    say(s, head, x + 0.3, 3.35, 2.25, 0.5, { fontSize: 22, bold: true });
    say(s, body, x + 0.3, 3.95, 2.25, 1.8, { color: C.text2 });
  });

  s = slide(L("لوحة واحدة تقول أين نبدأ", "One dashboard that says where to start"), L("لقطة حقيقية من نسخة العرض بعد فحصين لمتجر الاختبار.", "A real screen of the demo after two scans of the test shop."));
  picture(s, "dashboard", 4.75, 1.75, 7.8, 4.875, "IronEye dashboard");
  [[L("درجة لكل جانب", "A score per area"), L("الوظائف والأمان والأداء", "Function, security and speed")],
    [L("الأهم أولًا", "Urgent first"), L("المشاكل الحرجة والعالية في قائمة واحدة", "Critical and high problems in one list")],
    [L("الاتجاه عبر الوقت", "Trend over time"), L("كل رقم من فحص محفوظ", "Every number comes from a stored scan")],
  ].forEach(([h, b], i) => {
    say(s, h, 0.7, 2.0 + i * 1.5, 3.6, 0.45, { fontSize: 22, bold: true, color: C.accent1 });
    say(s, b, 0.7, 2.5 + i * 1.5, 3.6, 0.8, { color: C.text2 });
  });

  s = slide(L("الفحص الثاني يثبت أن الإصلاح نجح", "The second scan proves the fix worked"),
    L("قياس فعلي على متجر الاختبار الذي صنعناه، عيوبه مقصودة. ليس نتيجة عميل.", "A real measurement on the test shop we built, with faults put there on purpose. Not a customer result."));
  s.addChart(pres.ChartType.bar, [
    { name: L("قبل", "Before"), labels: [L("الإجمالي", "Overall"), L("الوظائف", "Function"), L("الأمان", "Security"), L("الأداء", "Speed")], values: [0, 29, 45, 100] },
    { name: L("بعد", "After"), labels: [L("الإجمالي", "Overall"), L("الوظائف", "Function"), L("الأمان", "Security"), L("الأداء", "Speed")], values: [100, 100, 100, 100] },
  ], { ...at(0.7, 1.7, 7.9, 4.7), barDir: "col", barGapWidthPct: 60, chartColors: [C.accent4, C.accent1], showValue: true, dataLabelPosition: "outEnd",
    dataLabelColor: C.text1, dataLabelFontSize: 14, dataLabelFontFace: "+mn-lt", dataLabelFormatCode: "0", catAxisLabelColor: C.text1, catAxisLabelFontSize: 14, catAxisLabelFontFace: "+mn-lt",
    catAxisOrientation: ar ? "maxMin" : "minMax", valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 110, valGridLine: { style: "none" }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "t", legendColor: C.text1, legendFontSize: 14, legendFontFace: "+mn-lt", altText: "Scores before and after the repair" });
  card(s, "Note", 9.0, 2.0, 3.6, 4.1, C.accent5);
  say(s, L("ما هذا القياس؟", "What is measured?"), 9.3, 2.3, 3.0, 0.5, { fontSize: 20, bold: true });
  say(s, L("فحصان كاملان بمتصفح حقيقي لمتجر اختبار محلي. بين الفحصين شغّلنا نسخة المتجر المُصلَحة.", "Two full scans by a real browser of a local test shop. Between them we switched to the repaired shop."), 9.3, 2.95, 3.0, 1.5);
  say(s, L("الدرجة تلخص ما نفحصه فقط، وليست شهادة أمان.", "The score covers only what we check. It is not a security certificate."), 9.3, 4.7, 3.0, 1.2, { color: C.text2 });

  s = slide(L("ذكاء اصطناعي محلي ومجاني، لا يخترع النتائج", "Free local AI that does not invent findings"),
    L("لو النموذج بطيء أو متوقف، الفحص والإصلاحات والتقارير تعمل كاملة.", "If the model is slow or off, scans, fixes and reports all still work."));
  picture(s, "assistant", 0.78, 1.75, 7.2, 4.5, "IronEye assistant");
  [[L("يعمل على الجهاز", "Runs on the computer"), L("عبر Ollama. بيانات الفحص لا تخرج", "Through Ollama. Scan data stays there")],
    [L("النتائج من الفحص", "Facts come from the scan"), L("والأكواد من مكتبة راجعناها، والنموذج يصوغ الشرح", "Code comes from a reviewed library. The model writes the explanation")],
    [L("لا ينفذ أي شيء", "It cannot act"), L("نص الموقع يُعامل كبيانات، وليس كأوامر", "Text from the site is treated as data, never as instructions")],
  ].forEach(([h, b], i) => {
    say(s, h, 8.6, 1.85 + i * 1.5, 4.0, 0.45, { fontSize: 20, bold: true, color: C.accent1 });
    say(s, b, 8.6, 2.33 + i * 1.5, 4.0, 0.85, { color: C.text2 });
  });

  s = slide(L("لا يفحص موقعًا لا تملكه", "It will not scan a site you do not own"),
    L("هذه أهم شريحة لو سألت اللجنة عن إساءة الاستخدام.", "The key slide if the judges ask about misuse."));
  owl(s, "owl-shield.png", 0.7, 2.1, 3.6, "IronEye owl");
  [[L("ملكية مثبتة", "Proven ownership"), L("تُراجع قبل كل خطوة في الفحص", "Checked again before every step")],
    [L("نطاق مغلق", "Closed scope"), L("لا يخرج المتصفح عن الموقع المصرح به", "The browser cannot leave the allowed site")],
    [L("بدون هجوم", "No attacks"), L("لا استغلال ثغرات ولا تخمين كلمات سر", "No exploits and no password guessing")],
    [L("حدود وسجل", "Limits and a log"), L("وقت وخطوات محدودة، وكل فحص مسجل", "Bounded time and steps, every scan recorded")],
  ].forEach(([h, b], i) => {
    const x = 4.8 + (i % 2) * 4.0, y = 1.9 + Math.floor(i / 2) * 2.3;
    card(s, `Control ${i + 1}`, x, y, 3.8, 2.05);
    say(s, h, x + 0.3, y + 0.3, 3.2, 0.5, { fontSize: 22, bold: true, color: C.accent1 });
    say(s, b, x + 0.3, y + 0.95, 3.2, 0.9);
  });

  sec = section(L("السوق والعمل", "Market and business"));
  s = slide(L("المنافسون أعمق أمنيًا، ونحن نجمع ما لا يجمعونه", "Rivals go deeper on security, we go wider"),
    L("الأسعار من الصفحات الرسمية يوم 20 ديسمبر 2026. راجعها قبل المسابقة. لم نجرب منتجاتهم من الداخل.", "Prices from the official pages on 20 December 2026. Check them again before the competition. We have not used their products."));
  const head = (t) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.accent1 }, align: side, rtlMode: ar, lang: txt.lang } });
  const cell = (t, o = {}) => ({ text: t, options: { align: side, rtlMode: ar, lang: txt.lang, color: C.text1, ...o } });
  let rows = [
    [head(L("المنتج", "Product")), head(L("السعر المعلن", "Listed price")), head(L("قوته", "Strength")), head(L("ما يتركه لنا", "What it leaves us"))],
    [cell("Intruder", { bold: true }), cell(L("فحص الويب من 239 دولارًا شهريًا", "Web scans from $239 a month")), cell(L("ثغرات السحابة والبنية", "Cloud and network flaws")), cell(L("وظائف الموقع، وصاحب العمل غير التقني", "Site functions, non-technical owners"))],
    [cell("Detectify", { bold: true }), cell(L("منصة من 0 إلى 15,000 يورو سنويًا، والأصول إضافية", "Platform €0 to €15,000 a year, assets extra")), cell(L("فحص تطبيقات و API", "App and API scanning")), cell(L("نفس الفجوة", "The same gap"))],
    [cell("Sucuri", { bold: true }), cell(L("229 إلى 549 دولارًا سنويًا", "$229 to $549 a year")), cell(L("تنظيف الاختراق وجدار حماية", "Hack cleanup and firewall")), cell(L("اختبار وظائف المتجر", "Testing how the shop works"))],
    [cell("IronEye", { bold: true, color: C.accent1 }), cell(L("19 و 79 دولارًا شهريًا (مقترح)", "$19 and $79 a month (proposed)")), cell(L("وظائف وأمان وأداء، بالعربي، مع قبل وبعد", "Function, security, speed, in Arabic, with before and after")), cell(L("لا يغني عن اختبار اختراق", "Does not replace a penetration test"))],
  ];
  if (ar) rows = rows.map((r) => [...r].reverse());
  const cols = [1.7, 3.6, 3.3, 3.3];
  s.addTable(rows, { x: 0.7, y: 1.8, w: 11.9, colW: ar ? [...cols].reverse() : cols, rowH: 0.82, fontSize: 15, valign: "middle", border: { type: "solid", pt: 0.75, color: "C9BBAF" }, fill: { color: C.background1 }, objectName: "Competitors" });
  say(s, L("المصدر: صفحات الأسعار الرسمية، 20 ديسمبر 2026. سعر Intruder بالدفع السنوي.", "Source: official pricing pages, 20 December 2026. Intruder price is for annual billing."), 0.7, 6.4, 11.9, 0.35, { fontSize: 12, color: C.text2 });

  s = slide(L("اشتراك شهري، وتكلفة تشغيل أقل من ربع السعر", "Running cost is under a quarter of the price"),
    L("التكلفة هي الحد الأقصى المحسوب بمعدلات مفترضة، ولا تشمل الرواتب والتسويق. 1.39 من 19 و 18.27 من 79. الدفع الآن تجريبي.", "Cost is the calculated maximum at assumed rates and excludes salaries and marketing: 1.39 of 19 and 18.27 of 79. Payments are in test mode."));
  [["$19", "Starter", L("40 فحصًا شهريًا", "40 scans a month"), L("أقصى تكلفة تشغيل: 1.39 دولار", "Highest running cost: $1.39")],
    ["$79", "Pro", L("200 فحص، ومراقبة 5 مواقع", "200 scans, 5 sites monitored"), L("أقصى تكلفة تشغيل: 18.27 دولارًا", "Highest running cost: $18.27")],
    ["$9", L("حزمة", "Pack"), L("25 فحصًا بدون اشتراك", "25 scans, no subscription"), L("أقصى تكلفة تشغيل: 0.88 دولار", "Highest running cost: $0.88")],
  ].forEach(([price, name, what, cost], i) => {
    const x = 0.7 + i * 4.05;
    card(s, `Plan ${name}`, x, 1.8, 3.8, 3.4, i === 1 ? C.accent5 : C.background2);
    say(s, name, x + 0.35, 2.05, 3.1, 0.45, { fontSize: 20, bold: true, color: C.accent1 });
    say(s, price, x + 0.35, 2.5, 3.1, 1.0, { fontSize: 60, bold: true, rtlMode: false });
    say(s, what, x + 0.35, 3.75, 3.1, 0.45, { fontSize: 16 });
    say(s, cost, x + 0.35, 4.35, 3.1, 0.5, { fontSize: 14, color: C.text2 });
  });
  say(s, L("نبدأ بالوكالات وشركات البرمجة: عندها عدة مواقع، ومعها تصريح أصحابها، وتحتاج تقرير تسليم.", "We start with agencies: many sites, the owners' permission, and a need for a handover report."), 0.7, 5.55, 11.9, 0.5, { fontSize: 18, bold: true });
  say(s, L("التكلفة محسوبة بمعدلات مفترضة ولا تشمل الرواتب والتسويق.", "Cost uses assumed rates and excludes salaries and marketing."), 0.7, 6.2, 11.9, 0.35, { fontSize: 12, color: C.text2 });

  s = slide(L("لا نصرف قبل أن نثبت أن أحدًا يريده", "We spend nothing until people show they want it"), L("كل مرحلة لها شرط قبل الانتقال للتالية.", "Each stage has a condition before the next one."));
  [[L("إثبات الحاجة", "Prove the need"), L("15 مقابلة وفحوصات مجانية بموافقة أصحاب المواقع", "15 interviews, free scans with the owners' consent"), L("5 وكالات تطلب فحصًا ثانيًا", "5 agencies ask for a second scan")],
    [L("أول دفع", "First revenue"), L("استضافة وبريد ومراجعة قانونية وبوابة دفع", "Hosting, email, legal review, payment gateway"), L("10 عملاء، ونصفهم يجدد", "10 customers, half of them renew")],
    [L("نمو الوكالات", "Agency growth"), L("تقارير بشعار الوكالة وشراكات استضافة", "Agency-branded reports, hosting partners"), L("جذب العميل أقل من ربح 3 أشهر", "Acquisition below 3 months of profit")],
  ].forEach(([h, b, gate], i) => {
    const x = 0.7 + i * 4.05;
    card(s, `Stage ${i + 1}`, x, 1.8, 3.8, 2.7);
    say(s, h, x + 0.35, 2.1, 3.1, 0.5, { fontSize: 24, bold: true, color: C.accent1 });
    say(s, b, x + 0.35, 2.8, 3.1, 1.4);
    card(s, `Gate ${i + 1}`, x, 4.7, 3.8, 1.6, C.accent5);
    say(s, L("شرط الانتقال", "To move on"), x + 0.35, 4.9, 3.1, 0.35, { fontSize: 14, color: C.text2 });
    say(s, gate, x + 0.35, 5.3, 3.1, 0.85, { fontSize: 18, bold: true });
  });

  sec = section(L("الخاتمة", "Close"));
  s = slide(L("المنتج يعمل اليوم", "The product works today"), L("لا يوجد عملاء بعد. قلها بوضوح لو سُئلت.", "There are no customers yet. Say so plainly if asked."), "Cover");
  s.addText([{ text: L("نطلب وكالات تجربه على مواقعها، وإرشادًا في التسعير والقانون", "We ask for agencies to try it on their sites, and guidance on pricing and law"), options: { breakLine: true } },
    { text: L("لا يوجد عملاء حتى الآن", "No customers so far"), options: { fontSize: 16, color: C.accent4 } }], { placeholder: "body", rtlMode: ar, align: side });
  owl(s, "owl-happy.png", 7.9, 1.3, 4.9, "IronEye owl");

  const file = path.join(process.env.OUT || __dirname, `IronEye-pitch-${ar ? "ar" : "en"}.pptx`);
  await pres.writeFile({ fileName: file });
  await applyTheme(file, THEME);
  console.log(file);
}

build(true).then(() => build(false)).catch((e) => { console.error(e); process.exit(1); });
