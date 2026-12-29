"""Texts of the problems found by the agent's tests: (title, detail) and (why it matters, how to fix it)."""

SECURITY = {"agent_access", "agent_logout", "agent_file_open", "agent_idor", "agent_markup"}

MESSAGES = {
    "agent_weekday": {
        "en": ("The day of the week does not fit the date", "{date} is shown as '{shown}', but it is a {right}."),
        "ar": ("اسم اليوم لا يطابق التاريخ", "يظهر التاريخ {date} على أنه '{shown}' بينما هو يوم '{right}'."),
    },
    "agent_closed_day": {
        "en": ("Times are offered on a day when the site is closed", "The site says it is closed on this day of the week, and still offers times on {date}."),
        "ar": ("مواعيد معروضة في يوم إغلاق", "يذكر الموقع أنه مغلق في هذا اليوم من الأسبوع، ومع ذلك يعرض مواعيد بتاريخ {date}."),
    },
    "agent_untranslated": {
        "en": ("A message appears in the wrong language", "The message '{text}' is not in the language of the page."),
        "ar": ("رسالة تظهر بلغة غير لغة الصفحة", "نص الرسالة '{text}' ليس بلغة الصفحة."),
    },
    "agent_finished_changed": {
        "en": ("Something already completed can still be cancelled", "It was '{before}'. After '{control}' the page says '{after}'."),
        "ar": ("يمكن إلغاء شيء اكتمل بالفعل", "كانت الحالة '{before}'، وبعد استخدام '{control}' تعرض الصفحة '{after}'."),
    },
    "agent_search_crash": {
        "en": ("Some characters in a search make the server fail", "Searching for '{query}' ends in a server error."),
        "ar": ("بعض الرموز في البحث تسبب عطلًا في الخادم", "البحث عن '{query}' ينتهي بخطأ في الخادم."),
    },
    "agent_still_offered": {
        "en": ("Something already taken is still offered", "'{offer}' was taken in this test, and {path} still offers it."),
        "ar": ("موعد أو مكان محجوز ما زال معروضًا", "تم حجز '{offer}' في هذا الاختبار، وما زالت {path} تعرضه."),
    },
    "agent_old_left": {
        "en": ("A change leaves the old entry behind", "Changing {old} made {new}, and {old} is still active."),
        "ar": ("التعديل يترك السجل القديم كما هو", "تعديل {old} أنشأ {new}، وما زال {old} قائمًا."),
    },
    "agent_search_miss": {
        "en": ("Search misses an entry that exists", "Searching for '{query}' does not show '{missing}' ({count} missing)."),
        "ar": ("البحث لا يعرض عنصرًا موجودًا", "البحث عن '{query}' لا يعرض '{missing}' (عدد الناقص: {count})."),
    },
    "agent_search_variant": {
        "en": ("Search depends on how the word is typed", "'{query}' finds {found} entries, but '{variant}' finds {count}."),
        "ar": ("نتيجة البحث تتغير حسب طريقة كتابة الكلمة", "'{query}' يعرض {found} عنصرًا، لكن '{variant}' يعرض {count}."),
    },
    "agent_undone": {
        "en": ("A change is gone after reloading", "'{control}' answered '{message}', but after reloading the page everything is as it was before."),
        "ar": ("تغيير يختفي بعد إعادة التحميل", "بعد استخدام '{control}' ظهرت الرسالة '{message}'، لكن بعد إعادة تحميل الصفحة عاد كل شيء كما كان."),
    },
    "agent_false_success": {
        "en": ("The page says it worked although it failed", "The server answered HTTP {status}, and the page shows '{message}'."),
        "ar": ("الصفحة تقول إن العملية نجحت وهي فشلت", "رد الخادم بالرمز HTTP {status}، والصفحة تعرض '{message}'."),
    },
    "agent_badge_wrong": {
        "en": ("The number beside a list is wrong", "'{label}' shows {shown}, but {count} entries are listed."),
        "ar": ("الرقم المكتوب بجانب القائمة غير صحيح", "يظهر بجانب '{label}' الرقم {shown} بينما المعروض {count}."),
    },
    "agent_garbled": {
        "en": ("Text is shown as meaningless symbols", "The page shows '{text}'."),
        "ar": ("نص يظهر كرموز غير مفهومة", "تعرض الصفحة '{text}'."),
    },
    "agent_no_keyboard": {
        "en": ("A button cannot be used with the keyboard", "WCAG 2.1.1: '{control}' reacts to the mouse only; the Tab key never reaches it."),
        "ar": ("زر لا يمكن استخدامه بلوحة المفاتيح", "WCAG 2.1.1: الزر '{control}' يستجيب للفأرة فقط ولا يصل إليه مفتاح Tab."),
    },
    "agent_back_broken": {
        "en": ("The browser's Back button does not work", "Going back from {from} to {to} changes the address, but the page on the screen stays the same."),
        "ar": ("زر الرجوع في المتصفح لا يعمل", "عند الرجوع من {from} إلى {to} يتغير العنوان وتبقى الصفحة المعروضة كما هي."),
    },
    "agent_logout": {
        "en": ("Signing out does not end the session", "After signing out, {path} still opens in the same browser with the data of the account."),
        "ar": ("تسجيل الخروج لا ينهي الجلسة", "بعد تسجيل الخروج ما زالت {path} تفتح في المتصفح نفسه وتعرض بيانات الحساب."),
    },
    "agent_search_ignored": {
        "en": ("Search does not filter anything", "No entry contains '{query}', yet the same {count} entries are shown."),
        "ar": ("البحث لا يصفّي القائمة", "لا يوجد عنصر يحتوي '{query}'، ومع ذلك تظهر العناصر نفسها ({count})."),
    },
    "agent_filter_wrong": {
        "en": ("Filter shows entries that do not match", "With '{filter}' chosen, the list still contains: {wrong}"),
        "ar": ("الفلتر يعرض عناصر غير مطابقة", "بعد اختيار '{filter}' ما زالت القائمة تعرض: {wrong}"),
    },
    "agent_filter_drops": {
        "en": ("Filter hides entries that match", "'{missing}' belongs to '{filter}' but disappears when this filter is used ({count} hidden)."),
        "ar": ("الفلتر يخفي عناصر مطابقة", "'{missing}' ينتمي إلى '{filter}' لكنه يختفي عند استخدام الفلتر (عدد المخفي: {count})."),
    },
    "agent_sort_wrong": {
        "en": ("Sorting gives a wrong order", "In the order '{order}', {first} comes directly before {second}."),
        "ar": ("الترتيب غير صحيح", "في الترتيب '{order}' يظهر {first} قبل {second} مباشرة."),
    },
    "agent_pages_repeat": {
        "en": ("The same entry appears on two pages of a list", "'{entry}' is on page {a} and again on page {b}."),
        "ar": ("العنصر نفسه يظهر في صفحتين من القائمة", "'{entry}' موجود في الصفحة {a} ومرة أخرى في الصفحة {b}."),
    },
    "agent_total_mismatch": {
        "en": ("The list does not contain as many entries as it says", "The page says {claimed}; all its pages together show {counted}."),
        "ar": ("عدد العناصر المعروض لا يطابق العدد المكتوب", "الصفحة تقول {claimed}، ومجموع ما تعرضه كل الصفحات {counted}."),
    },
    "agent_sum_wrong": {
        "en": ("The amounts do not add up", "{parts} should give {expected}, but '{label}' shows {shown}."),
        "ar": ("المبالغ غير محسوبة بشكل صحيح", "{parts} يجب أن يساوي {expected}، لكن '{label}' يعرض {shown}."),
    },
    "agent_percent_wrong": {
        "en": ("The percentage does not match the numbers next to it", "{part} of {whole} is {expected}%, but the page shows {shown}%."),
        "ar": ("النسبة لا تطابق الأرقام المجاورة لها", "{part} من {whole} تساوي {expected}%، لكن الصفحة تعرض {shown}%."),
    },
    "agent_dead_control": {
        "en": ("A control does nothing", "Using '{control}' changes nothing on the page, sends nothing and shows no message."),
        "ar": ("زر لا يعمل", "الضغط على '{control}' لا يغيّر شيئًا في الصفحة ولا يرسل طلبًا ولا يعرض رسالة."),
    },
    "agent_not_saved": {
        "en": ("Saved changes are lost", "'{field}' was changed to '{entered}' and sent; after reloading it is '{found}'."),
        "ar": ("التعديلات المحفوظة تضيع", "تم تغيير '{field}' إلى '{entered}' وإرساله، وبعد إعادة التحميل أصبح '{found}'."),
    },
    "agent_invalid_accepted": {
        "en": ("The form accepts wrong input", "'{field}' accepted a value that should be refused: '{entered}'."),
        "ar": ("النموذج يقبل بيانات خاطئة", "الحقل '{field}' قبِل قيمة كان يجب رفضها: '{entered}'."),
    },
    "agent_required_ignored": {
        "en": ("A field marked as required is not checked", "'{field}' is marked as required, but the form was accepted without it."),
        "ar": ("حقل مكتوب أنه إجباري ولا يتم التحقق منه", "الحقل '{field}' معلّم كحقل إجباري، لكن النموذج قُبل بدونه."),
    },
    "agent_letters": {
        "en": ("The form fails with Arabic or accented letters", "Ordinary data was accepted, but the form failed when '{field}' was '{entered}'."),
        "ar": ("النموذج يفشل مع الحروف العربية أو المشكّلة", "النموذج قبِل البيانات العادية، لكنه فشل عندما كانت قيمة '{field}' هي '{entered}'."),
    },
    "agent_choice_lost": {
        "en": ("The chosen option is changed", "'{chosen}' was chosen, but the next page shows '{shown}'."),
        "ar": ("الاختيار يتغير بعد الإرسال", "تم اختيار '{chosen}' لكن الصفحة التالية تعرض '{shown}'."),
    },
    "agent_promise_broken": {
        "en": ("Free delivery is promised but charged", "The site says \"{promise}\", yet with {subtotal} it charges {charged} for delivery."),
        "ar": ("الموقع يعد بتوصيل مجاني ثم يحسب رسومًا", "الموقع يقول \"{promise}\"، ومع ذلك عند {subtotal} يحسب {charged} للتوصيل."),
    },
    "agent_code_wrong": {
        "en": ("A discount code gives the wrong amount", "The code {code} promises {percent}%, so {expected} off {subtotal}, but the site takes off {shown}."),
        "ar": ("كود الخصم يخصم مبلغًا خاطئًا", "الكود {code} يعد بخصم {percent}%، أي {expected} من {subtotal}، لكن الموقع يخصم {shown}."),
    },
    "agent_detail_differs": {
        "en": ("A list and the page it opens show different data", "'{entry}' has {list} in the list and {page} on its own page."),
        "ar": ("بيانات القائمة لا تطابق صفحة العنصر", "'{entry}' يظهر {list} في القائمة و {page} في صفحته."),
    },
    "agent_access": {
        "en": ("A page is open to people who should not see it", "'{visitor}' can open {path}, which belongs to '{owner}', by typing its address."),
        "ar": ("صفحة متاحة لمن لا يحق له رؤيتها", "'{visitor}' يستطيع فتح {path} الخاصة بـ '{owner}' بكتابة عنوانها."),
    },
    "agent_idor": {
        "en": ("One account can read another account's data", "'{visitor}' sees data of '{owner}' by changing the number in the address: {path}"),
        "ar": ("حساب يستطيع قراءة بيانات حساب آخر", "'{visitor}' يرى بيانات '{owner}' بتغيير الرقم في العنوان: {path}"),
    },
    "agent_markup": {
        "en": ("Text typed by a visitor becomes part of the page's code", "A harmless tag typed in '{field}' was inserted as HTML instead of being shown as text."),
        "ar": ("نص يكتبه الزائر يتحول إلى كود داخل الصفحة", "وسم غير ضار كُتب في '{field}' أُدرج كـ HTML بدل عرضه كنص."),
    },
    "agent_filter_lost": {
        "en": ("The filter is switched off on the next page", "With '{filter}' chosen, the next page of the list contains: {wrong}"),
        "ar": ("الفلتر يضيع عند الانتقال للصفحة التالية", "بعد اختيار '{filter}' تعرض الصفحة التالية من القائمة: {wrong}"),
    },
    "agent_count_stale": {
        "en": ("The count above the list does not follow the filter", "The page still says '{line}' while the filtered list has {count} entries."),
        "ar": ("العدد فوق القائمة لا يتغير مع الفلتر", "ما زالت الصفحة تقول '{line}' بينما القائمة بعد التصفية فيها {count}."),
    },
    "agent_tile_wrong": {
        "en": ("A number does not match the list it opens", "'{label}' says {claimed}, but the list it opens has {count} entries."),
        "ar": ("رقم لا يطابق القائمة التي يفتحها", "'{label}' يقول {claimed}، لكن القائمة التي يفتحها فيها {count}."),
    },
    "agent_direction": {
        "en": ("The text runs in the wrong direction", "{lang} text is laid out as {shown}; it should be {want}."),
        "ar": ("اتجاه النص غير صحيح", "اتجاه الصفحة {shown} بينما لغة النص ({lang}) تحتاج {want}."),
    },
    "agent_file_broken": {
        "en": ("A file cannot be downloaded", "The link '{label}' leads to {path}, which answers HTTP {status}: the file is missing."),
        "ar": ("ملف لا يمكن تنزيله", "الرابط '{label}' يؤدي إلى {path} الذي يرد بـ HTTP {status}: الملف غير موجود."),
    },
    "agent_table_file": {
        "en": ("The exported file has broken rows", "In the CSV export {path}, line {line} has {found} columns instead of {want}: a value with a comma or a quote is not escaped, so its columns move."),
        "ar": ("الملف المُصدَّر فيه صفوف مكسورة", "في ملف CSV ‏{path} السطر {line} فيه {found} عمودًا بدل {want}: قيمة فيها فاصلة أو علامة اقتباس لم تُكتب بشكل صحيح فتحركت الأعمدة."),
    },
    "agent_file_open": {
        "en": ("Private data can be downloaded without signing in", "{path} gives a visitor who is not signed in the same {rows} rows of data; the page that links to it asks to sign in."),
        "ar": ("بيانات خاصة يمكن تنزيلها بدون تسجيل دخول", "{path} يعطي زائرًا لم يسجل الدخول نفس البيانات ({rows} صفًا)، مع أن الصفحة التي تشير إليه تطلب تسجيل الدخول."),
    },
    "agent_judged": {"en": ("{title}", "Expected: {expected} Seen: {observed}"), "ar": ("{title}", "المتوقع: {expected} الموجود: {observed}")},
}

FIXES = {
    "agent_weekday": {
        "en": ("People come on the wrong day.", "Take the name of the day from the date itself, with the platform's date functions."),
        "ar": ("يحضر الناس في يوم خاطئ.", "استخرج اسم اليوم من التاريخ نفسه بدوال التاريخ المدمجة."),
    },
    "agent_closed_day": {
        "en": ("People book a time at which nobody is there.", "Use the same opening hours for the notice and for the times that are offered."),
        "ar": ("يحجز الناس موعدًا لا يوجد فيه أحد.", "استخدم مواعيد العمل نفسها في الإعلان وفي المواعيد المعروضة."),
    },
    "agent_untranslated": {
        "en": ("Visitors who do not read the other language do not know what went wrong.", "Take every message from the translations, those of the server as well."),
        "ar": ("الزائر الذي لا يقرأ اللغة الأخرى لا يعرف ما المشكلة.", "خذ كل الرسائل من ملفات الترجمة، ومنها رسائل الخادم."),
    },
    "agent_finished_changed": {
        "en": ("Records and invoices no longer say what happened.", "Check the state on the server before changing it, and hide the button when it does not apply."),
        "ar": ("لا تعود السجلات والفواتير مطابقة لما حدث.", "تحقق من الحالة في الخادم قبل تغييرها، وأخفِ الزر عندما لا يناسب."),
    },
    "agent_search_crash": {
        "en": ("People who paste a phone number or a name with a bracket see an error page.", "Escape what is typed before it goes into a pattern or a query."),
        "ar": ("من يلصق رقم هاتف أو اسمًا به قوس يرى صفحة خطأ.", "عالج رموز النص المكتوب قبل استخدامه في نمط بحث أو استعلام."),
    },
    "agent_still_offered": {
        "en": ("Two people get the same time or place.", "Leave out what is taken, and let the database refuse a second one."),
        "ar": ("يحصل شخصان على الموعد أو المكان نفسه.", "استبعد المحجوز من القائمة، واجعل قاعدة البيانات ترفض الحجز الثاني."),
    },
    "agent_old_left": {
        "en": ("The old entry stays reserved and may be charged.", "Change the entry itself, or close the old one in the same transaction."),
        "ar": ("يبقى السجل القديم محجوزًا وقد تُحسب تكلفته.", "عدّل السجل نفسه، أو أغلق القديم في العملية نفسها."),
    },
    "agent_search_miss": {
        "en": ("Visitors believe that you do not have what they came for.", "Search every field a person would use (name, description, category) and add a test with this word."),
        "ar": ("يظن الزائر أن ما يريده غير موجود لديك.", "ابحث في كل الحقول التي يستخدمها الناس (الاسم، الوصف، الفئة) وأضف اختبارًا بهذه الكلمة."),
    },
    "agent_search_variant": {
        "en": ("People type in different ways, on phones above all.", "Trim spaces and ignore upper and lower case before comparing."),
        "ar": ("الناس تكتب بطرق مختلفة، خاصة على الهاتف.", "احذف المسافات الزائدة وتجاهل حالة الأحرف قبل المقارنة."),
    },
    "agent_search_ignored": {
        "en": ("The search box looks useful but does nothing.", "Check that the typed word reaches the query, and show a message when nothing matches."),
        "ar": ("خانة البحث موجودة لكنها بلا فائدة.", "تأكد أن الكلمة المكتوبة تصل إلى الاستعلام، واعرض رسالة عند عدم وجود نتائج."),
    },
    "agent_filter_wrong": {
        "en": ("Visitors stop trusting the list.", "Apply every chosen condition together (AND), and test pairs of filters."),
        "ar": ("يفقد الزائر ثقته في القائمة.", "طبّق كل الشروط المختارة معًا، واختبر استخدام فلترين في الوقت نفسه."),
    },
    "agent_filter_drops": {
        "en": ("Entries become impossible to find.", "Compare the filter's value with the stored values: spelling, case and limits."),
        "ar": ("تصبح بعض العناصر مستحيلة الوصول.", "قارن قيمة الفلتر بالقيم المخزنة: الإملاء وحالة الأحرف والحدود."),
    },
    "agent_sort_wrong": {
        "en": ("People choose from the top of the list, so they choose wrongly.", "Sort numbers and dates as numbers and dates, not as text."),
        "ar": ("الناس تختار من أول القائمة، فيكون اختيارها خاطئًا.", "رتّب الأرقام والتواريخ كأرقام وتواريخ، لا كنصوص."),
    },
    "agent_pages_repeat": {
        "en": ("Another entry is probably never shown.", "Check the offset (page − 1) × size and always sort by a unique column."),
        "ar": ("غالبًا هناك عنصر آخر لا يظهر أبدًا.", "راجع حساب بداية الصفحة (الصفحة − 1) × الحجم، ورتّب دائمًا بعمود فريد."),
    },
    "agent_total_mismatch": {
        "en": ("Some entries are counted but cannot be reached, or the reverse.", "Count and list with the same conditions, and check the last page."),
        "ar": ("بعض العناصر محسوبة ولا يمكن الوصول إليها، أو العكس.", "استخدم الشروط نفسها في العدّ والعرض، وراجع الصفحة الأخيرة."),
    },
    "agent_sum_wrong": {
        "en": ("Either you lose money or the customer loses trust.", "Compute the total in one place on the server, in a decimal type, and show that value everywhere."),
        "ar": ("إما أن تخسر مالًا أو يفقد العميل ثقته.", "احسب الإجمالي في مكان واحد على الخادم بنوع رقم عشري، واعرض القيمة نفسها في كل مكان."),
    },
    "agent_percent_wrong": {
        "en": ("People cannot tell where they stand.", "Compute the percentage from the same two numbers that are shown."),
        "ar": ("لا يعرف المستخدم تقدمه الحقيقي.", "احسب النسبة من الرقمين المعروضين نفسيهما."),
    },
    "agent_dead_control": {
        "en": ("The visitor thinks that the site is broken.", "Connect the control to its action, or remove it until the feature exists."),
        "ar": ("يظن الزائر أن الموقع معطل.", "اربط الزر بوظيفته، أو احذفه حتى تتوفر الميزة."),
    },
    "agent_not_saved": {
        "en": ("People lose their work without knowing it.", "Check that this field is written to storage, and show success only after it is."),
        "ar": ("يفقد المستخدم عمله دون أن يعلم.", "تأكد أن هذا الحقل يُحفظ فعلًا، ولا تعرض رسالة النجاح إلا بعد الحفظ."),
    },
    "agent_invalid_accepted": {
        "en": ("Wrong data gets into your orders and reports.", "Check the value on the server and explain the problem next to the field."),
        "ar": ("تدخل بيانات خاطئة إلى طلباتك وتقاريرك.", "تحقق من القيمة على الخادم واشرح الخطأ بجوار الحقل."),
    },
    "agent_required_ignored": {
        "en": ("You receive orders and messages with missing details.", "Check the field on the server as well, or remove the star if it is optional."),
        "ar": ("تصلك طلبات ورسائل ناقصة البيانات.", "تحقق من الحقل على الخادم أيضًا، أو احذف النجمة إن كان اختياريًا."),
    },
    "agent_letters": {
        "en": ("Customers whose names are not in plain English letters cannot finish.", "Use UTF-8 from the form to the database, and never convert text to ASCII."),
        "ar": ("العملاء الذين يكتبون أسماءهم بالعربية لا يستطيعون الإكمال.", "استخدم UTF-8 من النموذج حتى قاعدة البيانات، ولا تحوّل النص إلى ASCII."),
    },
    "agent_choice_lost": {
        "en": ("Customers receive something they did not order.", "Pass the chosen value through every step, and compare it with the order before payment."),
        "ar": ("يستلم العميل شيئًا لم يطلبه.", "مرّر القيمة المختارة في كل خطوة، وقارنها بالطلب قبل الدفع."),
    },
    "agent_promise_broken": {
        "en": ("Customers feel misled at the moment they pay.", "Keep the limit in one setting that both the text and the calculation read."),
        "ar": ("يشعر العميل بالخداع لحظة الدفع.", "ضع الحد في إعداد واحد يقرأ منه النص والحساب معًا."),
    },
    "agent_code_wrong": {
        "en": ("Customers pay more or less than they were promised.", "Calculate the discount from the subtotal, after quantities, and test it with more than one of an item."),
        "ar": ("يدفع العميل أكثر أو أقل مما وُعد به.", "احسب الخصم من المجموع الفرعي بعد الكميات، واختبره بأكثر من قطعة من نفس المنتج."),
    },
    "agent_detail_differs": {
        "en": ("Nobody knows which of the two is right.", "Read and format the value in one shared function for the list and the page."),
        "ar": ("لا يعرف أحد أيهما الصحيح.", "اقرأ القيمة ونسّقها بدالة واحدة مشتركة بين القائمة والصفحة."),
    },
    "agent_access": {
        "en": ("Hiding a link does not protect a page.", "Check the role on the server for every request, and answer 403 when it does not fit."),
        "ar": ("إخفاء الرابط لا يحمي الصفحة.", "تحقق من صلاحية المستخدم على الخادم في كل طلب، وأعد 403 لمن لا يملكها."),
    },
    "agent_idor": {
        "en": ("Any customer can collect the data of the others.", "Load a record only together with its owner (WHERE id = ? AND owner = ?)."),
        "ar": ("يستطيع أي عميل جمع بيانات باقي العملاء.", "لا تحمّل السجل إلا مع التحقق من مالكه (WHERE id = ? AND owner = ?)."),
    },
    "agent_markup": {
        "en": ("An attacker could run code in your visitors' browsers (XSS).", "Escape user text when it is written into the page, and add a Content-Security-Policy."),
        "ar": ("قد يشغّل مهاجم كودًا في متصفحات زوارك (XSS).", "حوّل نص المستخدم إلى نص آمن عند كتابته في الصفحة، وأضف سياسة Content-Security-Policy."),
    },
    "agent_filter_lost": {
        "en": ("People read entries of another kind and take them for the ones they chose.", "Carry every chosen filter in the links of the pages (?status=…&page=2)."),
        "ar": ("يقرأ الناس عناصر من نوع آخر ويظنونها ما اختاروه.", "انقل كل الفلاتر المختارة داخل روابط الصفحات (?status=…&page=2)."),
    },
    "agent_count_stale": {
        "en": ("Visitors do not know how many matches there are.", "Count with the same conditions as the list."),
        "ar": ("لا يعرف الزائر عدد النتائج الحقيقي.", "احسب العدد بنفس شروط القائمة."),
    },
    "agent_tile_wrong": {
        "en": ("Decisions are taken on a wrong number.", "Use one query for the number and for the list it opens."),
        "ar": ("تُتخذ قرارات بناءً على رقم خاطئ.", "استخدم استعلامًا واحدًا للرقم وللقائمة التي يفتحها."),
    },
    "agent_undone": {
        "en": ("People believe their work is saved and lose it.", "Send the change to the server and show the message only after it answered with success."),
        "ar": ("يظن الناس أن عملهم محفوظ ثم يفقدونه.", "أرسل التغيير إلى الخادم ولا تعرض الرسالة إلا بعد رد ناجح."),
    },
    "agent_false_success": {
        "en": ("Nobody learns that nothing happened.", "Check the status of the answer, and show the server's reason when it is not 2xx."),
        "ar": ("لا يعرف أحد أن شيئا لم يحدث.", "افحص رمز الرد، واعرض سبب الرفض عندما لا يكون 2xx."),
    },
    "agent_badge_wrong": {
        "en": ("People look for entries that are not there.", "Count the same rows that the list shows, with the same conditions."),
        "ar": ("يبحث الناس عن عناصر غير موجودة.", "احسب العدد من الصفوف نفسها التي تعرضها القائمة وبالشروط نفسها."),
    },
    "agent_garbled": {
        "en": ("Names in Arabic or with accents cannot be read.", "Send and read UTF-8 everywhere: the Content-Type header, <meta charset>, the database connection and files."),
        "ar": ("لا يمكن قراءة الأسماء العربية.", "استخدم UTF-8 في كل مكان: ترويسة Content-Type و<meta charset> واتصال قاعدة البيانات والملفات."),
    },
    "agent_no_keyboard": {
        "en": ("People who do not use a mouse cannot do this at all.", "Use a real <button>; it takes focus and answers Enter and Space by itself."),
        "ar": ("من لا يستخدم الفأرة لا يستطيع تنفيذ هذا إطلاقا.", "استخدم عنصر <button> حقيقيا؛ فهو يستقبل التركيز ويستجيب لمفتاحي Enter والمسافة."),
    },
    "agent_back_broken": {
        "en": ("People lose their way and leave.", "Draw the page again when the browser reports popstate, or let the router library do it."),
        "ar": ("يضيع الناس داخل الموقع ويغادرون.", "أعد رسم الصفحة عند حدث popstate، أو اترك ذلك لمكتبة التنقل."),
    },
    "agent_logout": {
        "en": ("On a shared computer the next person can open the account.", "Delete the session on the server when signing out, and clear its cookie."),
        "ar": ("على جهاز مشترك يستطيع الشخص التالي فتح الحساب.", "احذف الجلسة من الخادم عند الخروج وامسح ملف تعريف الارتباط الخاص بها."),
    },
    "agent_direction": {
        "en": ("Lines start on the wrong side and punctuation jumps.", "Set dir on <html> together with lang whenever the language changes."),
        "ar": ("تبدأ السطور من الجهة الخطأ وتتحرك علامات الترقيم.", "غيّر dir على <html> مع lang عند كل تغيير للغة."),
    },
    "agent_file_broken": {
        "en": ("People cannot get what the page offers.", "Upload the file or correct the link, and check the links of all files after each release."),
        "ar": ("لا يحصل الناس على ما تعرضه الصفحة.", "ارفع الملف أو صحّح الرابط، وافحص روابط كل الملفات بعد كل إصدار."),
    },
    "agent_table_file": {
        "en": ("Spreadsheets show amounts in the wrong column, and imports fail.", "Write the file with a CSV library, which quotes values when needed."),
        "ar": ("تظهر المبالغ في عمود خاطئ ويفشل الاستيراد.", "اكتب الملف بمكتبة CSV تضيف علامات الاقتباس عند الحاجة."),
    },
    "agent_file_open": {
        "en": ("Anybody who guesses the address gets all the data.", "Check the session and the role in the export's own route, exactly as on the page."),
        "ar": ("أي شخص يخمّن العنوان يحصل على كل البيانات.", "تحقق من الجلسة والصلاحية داخل مسار التصدير نفسه كما في الصفحة."),
    },
    "agent_judged": {
        "en": ("The tester judged that this works against the visitor.", "Repeat the steps in the evidence, and correct what the page shows."),
        "ar": ("رأى المختبِر أن هذا يضر الزائر.", "كرّر الخطوات المذكورة في الدليل، ثم صحّح ما تعرضه الصفحة."),
    },
}

# (technology, language, code): starting points to adapt; they do not claim to know the site's own code.
_SEARCH = [("sql", "sql", "-- Trimmed, case-insensitive, over every field people search in\nSELECT * FROM products\nWHERE lower(name) LIKE '%' || lower(trim(:q)) || '%'\n   OR lower(description) LIKE '%' || lower(trim(:q)) || '%';"),
           ("javascript", "javascript", "const q = input.value.trim().toLocaleLowerCase();\nconst hits = items.filter((i) => `${i.name} ${i.description}`.toLocaleLowerCase().includes(q));")]
_FILTER = [("sql", "sql", "-- Every chosen condition applies; one that was not chosen (NULL) is skipped\nSELECT * FROM products\nWHERE (:category IS NULL OR category = :category)\n  AND (:min IS NULL OR price >= :min)\n  AND (:max IS NULL OR price <= :max);")]
_SORT = [("javascript", "javascript", "rows.sort((a, b) => a.price - b.price);                    // numbers\nrows.sort((a, b) => new Date(a.date) - new Date(b.date));   // dates\nrows.sort((a, b) => a.name.localeCompare(b.name));          // text"),
         ("sql", "sql", "SELECT * FROM products ORDER BY CAST(price AS DECIMAL(10, 2)), id;")]
_PAGES = [("sql", "sql", "-- A unique last column keeps the order stable; the count uses the same WHERE\nSELECT * FROM orders WHERE status = :s ORDER BY created_at DESC, id DESC\nLIMIT :size OFFSET (:page - 1) * :size;\nSELECT count(*) FROM orders WHERE status = :s;")]
_ACCESS = [("python", "python", "@app.get(\"/admin/people\")\ndef people(user=Depends(current_user)):\n    if user.role != \"admin\":\n        raise HTTPException(403)\n    return list_people()"),
           ("node", "javascript", "app.use('/admin', (req, res, next) => req.user?.role === 'admin' ? next() : res.sendStatus(403));")]

CODE = {
    "agent_search_miss": _SEARCH, "agent_search_variant": _SEARCH, "agent_search_ignored": _SEARCH,
    "agent_filter_wrong": _FILTER, "agent_filter_drops": _FILTER, "agent_sort_wrong": _SORT,
    "agent_pages_repeat": _PAGES, "agent_total_mismatch": _PAGES,
    "agent_sum_wrong": [("python", "python", "from decimal import Decimal, ROUND_HALF_UP\n\nsubtotal = sum(i.price * i.quantity for i in cart)          # Decimal prices, with quantity\ndiscount = (subtotal * rate).quantize(Decimal(\"0.01\"), ROUND_HALF_UP)\ntotal = subtotal - discount + shipping + tax")],
    "agent_percent_wrong": [("javascript", "javascript", "const percent = total ? Math.round((done / total) * 100) : 0;\nlabel.textContent = `${done} of ${total} (${percent}%)`;")],
    "agent_dead_control": [("html", "html", "<button type=\"button\" id=\"favourite\">Add to favourites</button>\n<script>\n  document.getElementById('favourite').addEventListener('click', addToFavourites);\n</script>")],
    "agent_not_saved": [("python", "python", "changed = db.execute(\"UPDATE users SET city = ? WHERE id = ?\", (city, user.id)).rowcount\ndb.commit()\nif changed != 1:\n    raise HTTPException(500, \"Not saved\")   # say \"saved\" only after this")],
    "agent_invalid_accepted": [("python", "python", "class Order(BaseModel):\n    email: EmailStr\n    quantity: int = Field(ge=1, le=99)"),
                               ("html", "html", "<!-- Helps the visitor; the server must check as well -->\n<input type=\"number\" name=\"quantity\" min=\"1\" max=\"99\" required>")],
    "agent_required_ignored": [("python", "python", "if not form.email.strip():\n    errors[\"email\"] = \"Enter your email address\""), ("html", "html", "<input name=\"email\" type=\"email\" required>")],
    "agent_letters": [("python", "python", "# Keep the text as it was typed\nlabel = full_name            # not full_name.encode(\"ascii\")\nopen(path, \"w\", encoding=\"utf-8\")"),
                      ("sql", "sql", "ALTER TABLE orders CONVERT TO CHARACTER SET utf8mb4;   -- MySQL")],
    "agent_choice_lost": [("html", "html", "<!-- Send the visitor's choice, not a default -->\n<input type=\"radio\" name=\"size\" value=\"L\" required>"),
                          ("python", "python", "if form.size not in product.sizes:\n    raise HTTPException(422, \"Choose a size\")   # never fall back to the first one\ncart.add(product, size=form.size)")],
    "agent_promise_broken": [("python", "python", "FREE_DELIVERY_FROM = Decimal(\"100\")   # the banner and the cart both read this\ndelivery = 0 if subtotal >= FREE_DELIVERY_FROM else DELIVERY_FEE")],
    "agent_code_wrong": [("python", "python", "subtotal = sum(line.price * line.quantity for line in cart)   # quantities included\ndiscount = (subtotal * percent / 100).quantize(Decimal(\"0.01\"))")],
    "agent_detail_differs": [("javascript", "javascript", "export const showDate = (iso) => new Intl.DateTimeFormat(lang, { dateStyle: 'long' }).format(new Date(iso));\n// use showDate(order.placedAt) in the list and on the order page")],
    "agent_filter_lost": [("html", "html", "<!-- every page link keeps the chosen filters -->\n<a href=\"/orders?status=pending&amp;month=2026-04&amp;page=2\">Next</a>")],
    "agent_count_stale": _PAGES, "agent_tile_wrong": _PAGES,
    "agent_direction": [("html", "html", "<html lang=\"en\" dir=\"ltr\">   <!-- Arabic: lang=\"ar\" dir=\"rtl\" -->")],
    "agent_file_broken": [("bash", "bash", "curl -I https://example.com/files/summary.pdf   # must answer 200")],
    "agent_table_file": [("python", "python", "import csv\nout = csv.writer(response)          # quotes \"Hotels, Ltd\" by itself\nout.writerow([order.id, order.customer, order.amount])"),
                         ("javascript", "javascript", "const cell = (v) => /[\",\\n]/.test(v) ? `\"${v.replaceAll('\"', '\"\"')}\"` : v;\nconst line = row.map(String).map(cell).join(',');")],
    "agent_undone": [("javascript", "javascript", "const r = await fetch(`/api/tasks/${id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ column }) });\nif (!r.ok) throw new Error(await r.text());\nshowMessage('Moved');   // only now")],
    "agent_false_success": [("javascript", "javascript", "const r = await fetch(url, options);\nif (!r.ok) return showError((await r.json()).message);   // fetch does not throw on 4xx or 5xx\nshowMessage('Sent');")],
    "agent_badge_wrong": [("javascript", "javascript", "const shown = tasks.filter((t) => t.column === column && !t.archived);\nbadge.textContent = shown.length;   // the same rows that are drawn below")],
    "agent_garbled": [("html", "html", "<meta charset=\"utf-8\">"), ("python", "python", "text = data.decode(\"utf-8\")   # not latin-1 or cp1252")],
    "agent_no_keyboard": [("html", "html", "<button type=\"button\" onclick=\"openForm()\">New task</button>   <!-- not a <div> -->")],
    "agent_closed_day": [("python", "python", "slots = [s for s in slots if s.weekday() not in CLOSED_DAYS]   # the notice on the page reads CLOSED_DAYS too")],
    "agent_untranslated": [("python", "python", "errors[\"phone\"] = translate(\"phone_invalid\", request.state.lang)   # not a fixed English text")],
    "agent_weekday": [("javascript", "javascript", "new Intl.DateTimeFormat(lang, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(date);")],
    "agent_search_crash": [("python", "python", "pattern = re.compile(re.escape(query), re.I)   # + ( * are ordinary characters here")],
    "agent_still_offered": [("sql", "sql", "CREATE UNIQUE INDEX one_booking ON bookings (resource_id, starts_at) WHERE status <> 'cancelled';")],
    "agent_old_left": [("sql", "sql", "UPDATE bookings SET starts_at = :new_time WHERE id = :id;   -- the same row, not a second one")],
    "agent_finished_changed": [("sql", "sql", "UPDATE bookings SET status = 'cancelled' WHERE id = :id AND status = 'confirmed';   -- 0 rows: say why not")],
    "agent_back_broken": [("javascript", "javascript", "window.addEventListener('popstate', () => render(location.pathname));")],
    "agent_logout": [("python", "python", "@app.post(\"/sign-out\")\ndef sign_out(request, response):\n    sessions.delete(request.cookies.get(\"session\"))   # on the server, not only in the browser\n    response.delete_cookie(\"session\")")],
    "agent_access": _ACCESS, "agent_file_open": _ACCESS,
    "agent_idor": [("sql", "sql", "SELECT * FROM orders WHERE id = :id AND customer_id = :signed_in_customer;   -- no row: answer 404")],
    "agent_markup": [("javascript", "javascript", "title.textContent = userText;      // shown as text\n// not: title.innerHTML = userText"),
                     ("python", "python", "from markupsafe import escape\nheading = f\"<h1>Results for {escape(query)}</h1>\"")],
}
