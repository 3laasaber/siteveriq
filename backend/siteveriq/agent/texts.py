"""Texts of the problems found by the agent's tests: (title, detail) and (why it matters, how to fix it)."""

SECURITY = {"agent_access", "agent_addresses_shown", "agent_logout", "agent_file_open", "agent_file_role", "agent_idor", "agent_markup", "agent_name_shown", "agent_open_data", "agent_private_shown", "agent_secret_shown"}

MESSAGES = {
    "agent_house_rule": {
        "en": ("The site breaks a rule that it states itself", "The site says '{rule}', and the page shows {shown}."),
        "ar": ("الموقع يخالف قاعدة كتبها بنفسه", "الموقع يقول '{rule}'، بينما تعرض الصفحة {shown}."),
    },
    "agent_secret_shown": {
        "en": ("Something the site calls confidential is shown", "The site says '{rule}', yet the page shows '{label}'."),
        "ar": ("بيانات يصفها الموقع بأنها سرية تظهر للناس", "الموقع يقول '{rule}'، ومع ذلك تعرض الصفحة '{label}'."),
    },
    "agent_empty_silent": {
        "en": ("When nothing fits, the page stays empty without a word", "A search or filter without a result takes away the list of {count} entries and says nothing."),
        "ar": ("عند عدم وجود نتائج تبقى الصفحة فارغة بلا أي كلام", "بحث أو تصفية بلا نتائج تُخفي قائمة من {count} عنصرًا دون أي رسالة."),
    },
    "agent_digits_ignored": {
        "en": ("Arabic digits are ignored", "'{field}' takes {plain}, but {value} changes nothing: the whole list is shown."),
        "ar": ("الأرقام العربية تُتجاهل", "الحقل '{field}' يعمل مع {plain}، لكن {value} لا يغير شيئًا وتظهر القائمة كاملة."),
    },
    "agent_silent_error": {
        "en": ("Something is refused, and the page does not say so", "'{control}' was not accepted, and no text on the page says that it failed or why."),
        "ar": ("الموقع يرفض الطلب ولا يخبر المستخدم", "لم يُقبل '{control}'، ولا يوجد نص في الصفحة يقول إنه فشل أو لماذا."),
    },
    "agent_field_ignored": {
        "en": ("A calculator ignores one of its fields", "With {values} in '{field}' the result stays the same, while it changes with '{other}'."),
        "ar": ("حاسبة تتجاهل أحد حقولها", "عند اختيار {values} في '{field}' تبقى النتيجة كما هي، بينما تتغير مع '{other}'."),
    },
    "agent_not_returned": {
        "en": ("Cancelling does not give everything back", "{path}, '{what}': {before} at first, {taken} after something was taken, {after} after it was cancelled."),
        "ar": ("الإلغاء لا يعيد كل ما حُجز", "{path}، '{what}': كان {before}، ثم {taken} بعد الحجز، ثم {after} بعد الإلغاء."),
    },
    "agent_way_matters": {
        "en": ("The result depends on what was chosen before", "'{field}' on '{value}' first shows '{first}'. After another choice and back to '{value}' it shows '{then}'."),
        "ar": ("النتيجة تتغير حسب الاختيار السابق", "عند اختيار '{value}' في '{field}' ظهر أولًا '{first}'. وبعد اختيار آخر ثم الرجوع إلى '{value}' ظهر '{then}'."),
    },
    "agent_filter_widens": {
        "en": ("Two filters together show more instead of less", "'{first}' alone shows {one} entries, together with '{second}' {both}, among them: {extra}"),
        "ar": ("فلتران معًا يعرضان أكثر لا أقل", "'{first}' وحده يعرض {one}، ومع '{second}' يعرض {both}، منها: {extra}"),
    },
    "agent_filter_page": {
        "en": ("A filter chosen on a later page shows nothing", "'{filter}' has {count} entries on the first page of the list. Chosen on a later page, the list is empty."),
        "ar": ("الفلتر لا يعرض شيئًا إذا اختير من صفحة تالية", "للفلتر '{filter}' عدد {count} من النتائج. لكن عند اختياره من صفحة تالية تظهر القائمة فارغة."),
    },
    "agent_language_home": {
        "en": ("Changing the language leaves the page", "'{link}' on {path} opens the start page {to}."),
        "ar": ("تغيير اللغة يخرجك من الصفحة", "الرابط '{link}' في {path} يفتح صفحة البداية {to}."),
    },
    "agent_sent_twice": {
        "en": ("A double click does it twice", "After pressing '{control}' twice quickly, {path} names '{entry}' {more} times more than before."),
        "ar": ("الضغط المزدوج ينفذ العملية مرتين", "بعد ضغط '{control}' مرتين بسرعة، تعرض {path} '{entry}' {more} مرة إضافية."),
    },
    "agent_text_replaced": {
        "en": ("A button deletes what was already written", "'{control}' replaces the text in '{field}' instead of adding to it."),
        "ar": ("زر يمسح ما كُتب من قبل", "الزر '{control}' يستبدل نص '{field}' بدل أن يضيف إليه."),
    },
    "agent_list_stale": {
        "en": ("The list keeps the old value after a change", "After '{field}' of '{entry}' was changed from {old} to {new}, {path} still says {old}."),
        "ar": ("القائمة تحتفظ بالقيمة القديمة بعد التعديل", "بعد تغيير '{field}' للعنصر '{entry}' من {old} إلى {new}، ما زالت {path} تعرض {old}."),
    },
    "agent_marks_lost": {
        "en": ("Saving again removes the earlier ticks", "After '{added}' was ticked and saved, {count} ticks that had been saved earlier are gone: {lost}."),
        "ar": ("الحفظ مرة أخرى يزيل العلامات السابقة", "بعد تحديد '{added}' والحفظ، اختفت {count} من العلامات المحفوظة سابقًا: {lost}."),
    },
    "agent_state_differs": {
        "en": ("Two states are mixed up in the translation", "{record} is '{here}' in one language and '{there}' in the other. For {other} it is the other way round."),
        "ar": ("حالتان مختلطتان في الترجمة", "حالة {record} هي '{here}' في لغة و'{there}' في الأخرى، والعكس مع {other}."),
    },
    "agent_time_wrong": {
        "en": ("A time is wrong in the other way of writing it", "'{one}' becomes '{other}' when the clock is switched between 12 and 24 hours."),
        "ar": ("الوقت يصبح خاطئًا عند تغيير نظام الساعة", "'{one}' يتحول إلى '{other}' عند التبديل بين نظام 12 و24 ساعة."),
    },
    "agent_person_shown": {
        "en": ("Everybody can read what a customer did", "Without signing in, {path} shows the full name of a customer beside what that person borrowed, booked or bought."),
        "ar": ("أي زائر يعرف ما فعله عميل بالاسم", "بدون تسجيل دخول تعرض {path} الاسم الكامل لعميل بجوار ما استعاره أو حجزه أو اشتراه."),
    },
    "agent_removed_other": {
        "en": ("Removing one entry takes away another", "'{control}' beside '{entry}' removed '{gone}'."),
        "ar": ("حذف عنصر يزيل عنصرًا آخر", "استخدام '{control}' بجوار '{entry}' أزال '{gone}'."),
    },
    "agent_file_empty": {
        "en": ("A file is empty", "The link '{label}' gives {path}, a file of 0 bytes."),
        "ar": ("ملف فارغ", "الرابط '{label}' يعطي الملف {path} وحجمه 0 بايت."),
    },
    "agent_file_incomplete": {
        "en": ("The downloaded file leaves entries out", "The page lists {count} entries, and the file {path} has {rows}."),
        "ar": ("الملف الذي يتم تنزيله ناقص", "تعرض الصفحة {count} عنصرًا بينما يحتوي الملف {path} على {rows}."),
    },
    "agent_file_other": {
        "en": ("The file beside an entry belongs to another one", "The row '{label}' should give {want}, but its file has {found}."),
        "ar": ("الملف بجوار العنصر يخص عنصرًا آخر", "الصف '{label}' يجب أن يعطي {want}، لكن ملفه يحتوي على {found}."),
    },
    "agent_example_refused": {
        "en": ("The form refuses its own example", "'{field}' gives {example} as an example and answers '{message}' when it is entered."),
        "ar": ("النموذج يرفض المثال الذي يعرضه", "الحقل '{field}' يعرض {example} كمثال، ثم يرد '{message}' عند إدخاله."),
    },
    "agent_tech_text": {
        "en": ("A message for programmers is shown to users", "The page shows '{text}'."),
        "ar": ("رسالة تقنية تظهر للمستخدم", "تعرض الصفحة '{text}'."),
    },
    "agent_number_reversed": {
        "en": ("A telephone number is shown in the wrong order", "{number} appears on the page as {seen}."),
        "ar": ("رقم هاتف يظهر بترتيب معكوس", "الرقم {number} يظهر في الصفحة هكذا: {seen}."),
    },
    "agent_period_differs": {
        "en": ("The two languages give the same amount for different times", "One language says '{there}', the other '{here}'."),
        "ar": ("اللغتان تعرضان نفس المبلغ لمدتين مختلفتين", "لغة تقول '{there}' والأخرى تقول '{here}'."),
    },
    "agent_raw_code": {
        "en": ("Signs in the text appear as code", "The page shows '{text}'."),
        "ar": ("رموز في النص تظهر ككود", "تعرض الصفحة '{text}'."),
    },
    "agent_tab_wrong": {
        "en": ("A list contains entries that do not belong in it", "'{tab}' contains an entry that says '{says}': {entry}"),
        "ar": ("قائمة فيها عناصر لا تخصها", "قائمة '{tab}' فيها عنصر مكتوب فيه '{says}': {entry}"),
    },
    "agent_closed_form": {
        "en": ("A form is offered although the page says it is closed", "The page says '{notice}' and still offers '{control}'."),
        "ar": ("نموذج متاح رغم أن الصفحة تقول إنه مغلق", "تقول الصفحة '{notice}' وما زالت تعرض '{control}'."),
    },
    "agent_currency": {
        "en": ("One page shows another currency", "{amount} is shown in {shown} here and in {usual} on the other pages."),
        "ar": ("صفحة تعرض عملة مختلفة", "المبلغ {amount} يظهر هنا بعملة {shown} وفي باقي الصفحات بعملة {usual}."),
    },
    "agent_opens_other": {
        "en": ("A control opens the wrong entry", "'{control}' opens '{opened}'."),
        "ar": ("زر يفتح عنصرًا آخر", "استخدام '{control}' يفتح '{opened}'."),
    },
    "agent_input_lost": {
        "en": ("A refused form loses what was typed", "After the message, '{field}' is empty and has to be written again."),
        "ar": ("النموذج المرفوض يفقد ما كُتب فيه", "بعد رسالة الخطأ يصبح '{field}' فارغًا ويجب كتابته من جديد."),
    },
    "agent_limit_ignored": {
        "en": ("A limit that the page names is not enforced", "The page allows {limit} in '{field}', and {entered} was accepted."),
        "ar": ("حد مكتوب في الصفحة ولا يتم تطبيقه", "الصفحة تسمح بـ {limit} في '{field}' وتم قبول {entered}."),
    },
    "agent_threshold": {
        "en": ("A discount is missing exactly at its limit", "The page says '{promise}'. With {count} there is no discount, with {next} there is."),
        "ar": ("الخصم لا يُحسب عند الحد نفسه", "تقول الصفحة '{promise}'. مع {count} لا يوجد خصم، ومع {next} يوجد."),
    },
    "agent_overlap": {
        "en": ("Days that are already taken can be booked again", "{start} to {end} is offered, although {taken} is taken."),
        "ar": ("أيام محجوزة يمكن حجزها مرة أخرى", "الفترة من {start} إلى {end} متاحة رغم أن {taken} محجوزة."),
    },
    "agent_extra_kept": {
        "en": ("Something taken out of the order stays in it", "'{choice}' was ticked, taken out again, and is still in the order."),
        "ar": ("إضافة تم إلغاؤها تبقى في الطلب", "تم اختيار '{choice}' ثم إلغاؤه، وما زال موجودًا في الطلب."),
    },
    "agent_declined_ok": {
        "en": ("An order counts as paid although the card was declined", "The payment for {ref} was declined, and {path} says '{says}'."),
        "ar": ("طلب يُعتبر مدفوعًا رغم رفض البطاقة", "تم رفض الدفع للطلب {ref}، ومع ذلك تعرض {path} الحالة '{says}'."),
    },
    "agent_forgotten": {
        "en": ("A change is forgotten after reloading", "'{control}' changes the page, and after a reload everything is as before."),
        "ar": ("التغيير يضيع بعد إعادة التحميل", "استخدام '{control}' يغيّر الصفحة، وبعد إعادة التحميل يعود كل شيء كما كان."),
    },
    "agent_vote_repeat": {
        "en": ("One person can count more than once", "Using '{control}' {times} times moved the number from {first} to {last}."),
        "ar": ("شخص واحد يُحتسب أكثر من مرة", "استخدام '{control}' عدد {times} مرات غيّر الرقم من {first} إلى {last}."),
    },
    "agent_private_shown": {
        "en": ("Something hidden in the settings is public", "'{option}' is switched off, and {path} shows it to everybody."),
        "ar": ("بيانات مخفية في الإعدادات تظهر للجميع", "الخيار '{option}' مغلق، ومع ذلك تعرضه {path} للجميع."),
    },
    "agent_open_data": {
        "en": ("The data behind a public page holds too much", "{path} answers everybody with these fields: {fields}."),
        "ar": ("بيانات الصفحة العامة تحتوي على أكثر من اللازم", "{path} يعيد لأي زائر هذه الحقول: {fields}."),
    },
    "agent_loading": {
        "en": ("The page never finishes loading", "It still says '{text}' after several seconds."),
        "ar": ("الصفحة لا تنتهي من التحميل", "ما زالت تعرض '{text}' بعد عدة ثوانٍ."),
    },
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
    "agent_choice_reset": {
        "en": ("One choice undoes another", "'{field}' was set to '{chosen}'. After a choice under '{other}' it is back at '{now}', without a word."),
        "ar": ("اختيار يلغي اختيارًا آخر", "ضُبط '{field}' على '{chosen}'، وبعد الاختيار في '{other}' عاد إلى '{now}' دون تنبيه."),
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
    "agent_file_role": {
        "en": ("Data can be downloaded by an account that may not see it", "{path} gives '{visitor}' the same {rows} rows as '{owner}', although the page {page} is closed to '{visitor}'."),
        "ar": ("بيانات يمكن تنزيلها من حساب لا يحق له رؤيتها", "{path} يعطي '{visitor}' نفس البيانات التي يراها '{owner}' ({rows} صفًا)، مع أن الصفحة {page} مغلقة أمام '{visitor}'."),
    },
    "agent_colour_only": {
        "en": ("Information is given by colour alone", "The column '{column}' shows only coloured marks, without words and without a name for screen readers."),
        "ar": ("معلومة تظهر باللون فقط", "العمود '{column}' يعرض علامات ملونة فقط، بلا كلمات وبلا اسم لقارئ الشاشة."),
    },
    "agent_lang_wrong": {
        "en": ("The page declares the wrong language", "The page says lang=\"{declared}\", but it is written in the language \"{real}\"."),
        "ar": ("الصفحة تعلن لغة غير لغتها", "الصفحة مكتوب فيها lang=\"{declared}\" بينما نصها باللغة \"{real}\"."),
    },
    "agent_rule_ignored": {
        "en": ("The form does not apply a rule that it states", "The page says '{rule}', yet it accepted: {entered} ('{field}')."),
        "ar": ("النموذج لا يطبق قاعدة مكتوبة فيه", "الصفحة تقول '{rule}'، ومع ذلك قبلت: {entered} ('{field}')."),
    },
    "agent_code_repeat": {
        "en": ("A discount code can be used again and again", "The code '{code}', entered a second time, lowered the total once more: from {before} to {after}."),
        "ar": ("كود الخصم يمكن استخدامه أكثر من مرة في نفس الطلب", "عند إدخال الكود '{code}' مرة ثانية انخفض الإجمالي مرة أخرى: من {before} إلى {after}."),
    },
    "agent_ends_reversed": {
        "en": ("The end may lie before the beginning", "The form accepted '{low}' = {low_value} together with '{high}' = {high_value}."),
        "ar": ("النموذج يقبل نهاية أصغر من البداية", "قبل النموذج '{low}' = {low_value} مع '{high}' = {high_value}."),
    },
    "agent_total_moved": {
        "en": ("The amount to pay changes without a reason", "The total was {before}, and then {after} is asked for. Nothing on the page explains the difference."),
        "ar": ("المبلغ المطلوب يتغير بدون سبب", "كان الإجمالي {before} ثم أصبح المطلوب {after} ولا شيء في الصفحة يوضح الفرق."),
    },
    "agent_step_lost": {
        "en": ("Going one step back loses what was typed", "After going back, '{field}' is empty and has to be written again."),
        "ar": ("الرجوع خطوة يفقد ما كُتب", "بعد الرجوع خطوة يصبح '{field}' فارغًا ويجب كتابته من جديد."),
    },
    "agent_removed_more": {
        "en": ("Taking out one entry takes out others too", "'{control}' was used once: of {before} entries, {after} are left."),
        "ar": ("حذف عنصر واحد يحذف عناصر أخرى", "استُخدم '{control}' مرة واحدة فبقي {after} من أصل {before}."),
    },
    "agent_no_effect": {
        "en": ("The page confirms a change that was not made", "'{control}' answered '{message}', and everything is as it was before."),
        "ar": ("الصفحة تؤكد تغييرًا لم يحدث", "بعد استخدام '{control}' ظهرت الرسالة '{message}' وبقي كل شيء كما كان."),
    },
    "agent_dialog_keyboard": {
        "en": ("A window ignores the keyboard", "'{control}' opens a window. The focus stays on the page behind it, and Escape does not close it."),
        "ar": ("نافذة لا تستجيب للوحة المفاتيح", "'{control}' يفتح نافذة، لكن التركيز يبقى في الصفحة خلفها ومفتاح Escape لا يغلقها."),
    },
    "agent_bag_lost": {
        "en": ("Changing the language empties the basket", "The basket held something. In the other language the page says '{text}'."),
        "ar": ("تغيير اللغة يفرغ السلة", "كانت السلة تحتوي على منتجات، وفي اللغة الأخرى تقول الصفحة '{text}'."),
    },
    "agent_judged": {"en": ("{title}", "Expected: {expected} Seen: {observed}"), "ar": ("{title}", "المتوقع: {expected} الموجود: {observed}")},
    "agent_late_early": {
        "en": ("Something is called late on the day it is due", "'{entry}' is due today and already marked as late."),
        "ar": ("يظهر كمتأخر في يوم استحقاقه نفسه", "‏'{entry}' موعده اليوم، ومع ذلك يظهر كمتأخر."),
    },
    "agent_addresses_shown": {
        "en": ("The email addresses of other people are shown", "A message that went to several people names {count} addresses, and everybody who reads it sees them."),
        "ar": ("عناوين بريد أشخاص آخرين ظاهرة", "رسالة أُرسلت إلى عدة أشخاص تعرض {count} عنوان بريد، ويراها كل من يقرأها."),
    },
    "agent_steps_mirrored": {
        "en": ("Steps run against the direction of reading", "The page is read from right to left, and its steps go the other way: '{last}' stands where '{first}' should."),
        "ar": ("الخطوات مرتبة عكس اتجاه القراءة", "الصفحة تُقرأ في اتجاه والخطوات مرسومة في الاتجاه الآخر: '{last}' مكان '{first}'."),
    },
    "agent_tab_jumps": {
        "en": ("The Tab key jumps back and forth", "After '{first}' the Tab key goes to '{second}' in the other part of the form, and then back again."),
        "ar": ("مفتاح Tab يقفز ذهابًا وإيابًا", "بعد '{first}' ينتقل Tab إلى '{second}' في الجزء الآخر من النموذج ثم يعود."),
    },
    "agent_time_differs": {
        "en": ("Two languages name different times", "The page says {here} here and {there} in its other language: '{text}'."),
        "ar": ("اللغتان تذكران وقتين مختلفين", "الصفحة تقول {here} هنا و{there} في لغتها الأخرى: '{text}'."),
    },
    "agent_total_partial": {
        "en": ("The total counts only what is on the screen", "It was {was} before '{control}' and {now} after it, although nothing was added."),
        "ar": ("الإجمالي يحسب ما يظهر على الشاشة فقط", "كان {was} قبل '{control}' وأصبح {now} بعده مع أنه لم يُضف شيء."),
    },
    "agent_moves_alone": {
        "en": ("Content moves by itself and cannot be stopped", "The text changes every few seconds ('{text}'), and there is no pause button."),
        "ar": ("محتوى يتحرك وحده ولا يمكن إيقافه", "النص يتغير كل بضع ثوانٍ ('{text}') ولا يوجد زر إيقاف."),
    },
    "agent_sort_one_way": {
        "en": ("A column sorts in one direction only", "Each click on '{order}' gives the same order; it never turns round."),
        "ar": ("العمود يُرتب في اتجاه واحد فقط", "كل ضغطة على '{order}' تعطي الترتيب نفسه ولا ينعكس أبدًا."),
    },
    "agent_typing_race": {
        "en": ("Typing quickly leaves the wrong results", "After typing '{query}' the list also shows '{extra}', which belongs to an earlier, shorter search."),
        "ar": ("الكتابة السريعة تترك نتائج خاطئة", "بعد كتابة '{query}' تعرض القائمة أيضًا '{extra}' وهي من بحث سابق أقصر."),
    },
    "agent_swap_partial": {
        "en": ("Swapping leaves one field behind", "'{control}' exchanges the two sides, but '{field}' stays where it was."),
        "ar": ("التبديل يترك حقلًا في مكانه", "‏'{control}' يبدّل الطرفين لكن '{field}' يبقى في مكانه."),
    },
    "agent_hover_only": {
        "en": ("Buttons appear only under the mouse", "{names} can be seen only while the mouse is over the entry."),
        "ar": ("أزرار لا تظهر إلا تحت الماوس", "‏{names} لا تظهر إلا عند مرور الماوس فوق العنصر."),
    },
    "agent_comma_ignored": {
        "en": ("A comma in a number is swallowed", "In '{field}' {entered} is taken as {as}."),
        "ar": ("الفاصلة في الرقم تُحذف", "في '{field}' القيمة {entered} تُحسب كأنها {as}."),
    },
    "agent_unit_ignored": {
        "en": ("The chosen unit changes nothing", "'{first}' and '{second}' under '{field}' give the same result for the same number."),
        "ar": ("الوحدة المختارة لا تغير شيئًا", "‏'{first}' و'{second}' في '{field}' تعطيان النتيجة نفسها للرقم نفسه."),
    },
    "agent_empty_kept": {
        "en": ("A field cannot be emptied", "'{field}' was emptied and saved, and it still holds '{value}'."),
        "ar": ("لا يمكن إفراغ أحد الحقول", "أُفرغ '{field}' وحُفظ، وما زال فيه '{value}'."),
    },
    "agent_zero_lost": {
        "en": ("Zero is not kept", "0 was entered in '{field}' and saved, and it is gone afterwards."),
        "ar": ("الصفر لا يُحفظ", "كُتب 0 في '{field}' وحُفظ ثم اختفى."),
    },
    "agent_import_short": {
        "en": ("An import leaves a row out without saying so", "{sent} rows were sent, and {taken} were taken."),
        "ar": ("الاستيراد يترك صفًا دون أن يقول ذلك", "أُرسل {sent} صفوف وأُخذ {taken} فقط."),
    },
    "agent_file_ending": {
        "en": ("A photo is refused because of its capital letters", "'{field}' refuses {name} and takes the same photo when its name is in small letters."),
        "ar": ("الصورة تُرفض بسبب الحروف الكبيرة في اسمها", "‏'{field}' يرفض {name} ويقبل الصورة نفسها باسم حروفه صغيرة."),
    },
    "agent_form_stuck": {
        "en": ("After a change of mind the form does nothing", "After choosing '{first}' and then '{then}', '{control}' does nothing and says nothing."),
        "ar": ("بعد تغيير الاختيار لا يستجيب النموذج", "بعد اختيار '{first}' ثم '{then}' لا يفعل '{control}' شيئًا ولا يقول شيئًا."),
    },
    "agent_failed_stored": {
        "en": ("It says that it failed, and it was stored", "The page says '{text}', but the new entry is in the list at {path}."),
        "ar": ("يقول إنه فشل مع أنه حُفظ", "الصفحة تقول '{text}' لكن العنصر الجديد موجود في القائمة في {path}."),
    },
    "agent_edit_added": {
        "en": ("A change makes a second entry", "After '{control}' the list has {now} entries in place of {was}: the old one is still there."),
        "ar": ("التعديل ينشئ نسخة ثانية", "بعد '{control}' أصبح في القائمة {now} بدل {was}: القديم ما زال موجودًا."),
    },
    "agent_name_shown": {
        "en": ("A name is shown although it was to be hidden", "'{field}' was chosen, and everybody can read the name at {path}."),
        "ar": ("يظهر الاسم مع طلب إخفائه", "تم اختيار '{field}' ومع ذلك يستطيع أي زائر قراءة الاسم في {path}."),
    },
}

FIXES = {
    "agent_house_rule": {
        "en": ("People are charged or treated in another way than they were told, and complain with good reason.", "Keep the limit in one place, apply it where the value is calculated, and let the text read the same setting."),
        "ar": ("يُحاسَب الناس أو يُعامَلون بخلاف ما قيل لهم، وشكواهم في محلها.", "احفظ الحد في مكان واحد وطبّقه وقت الحساب، واجعل النص يقرأ نفس الإعداد."),
    },
    "agent_secret_shown": {
        "en": ("People see what was promised to stay hidden from them.", "Leave the value out on the server for everybody who may not see it. Hiding it in the page is not enough."),
        "ar": ("يرى الناس ما وُعد بألا يروه.", "احذف القيمة على الخادم لكل من لا يحق له رؤيتها. إخفاؤها في الصفحة لا يكفي."),
    },
    "agent_empty_silent": {
        "en": ("People think that the page is broken and leave.", "Say that nothing fits, name the filters in use, and offer a link to the whole list."),
        "ar": ("يظن الزائر أن الصفحة معطلة ويغادر.", "اكتب أنه لا توجد نتائج، واذكر المرشحات المستخدمة، وضع رابطًا للقائمة كاملة."),
    },
    "agent_digits_ignored": {
        "en": ("People who type on an Arabic keyboard get results that do not fit and are not told.", "Turn Arabic digits into 0-9 on the server before the value is read."),
        "ar": ("من يكتب بلوحة مفاتيح عربية يحصل على نتائج خاطئة دون تنبيه.", "حوّل الأرقام العربية إلى 0-9 على الخادم قبل قراءة القيمة."),
    },
    "agent_silent_error": {
        "en": ("People press again and again, or believe that it worked. A colour alone is not seen by everybody.", "Show the reason that the server gives, in words, beside the field or button and with role=\"alert\"."),
        "ar": ("يضغط المستخدم مرارًا أو يظن أن الطلب تم. واللون وحده لا يراه الجميع.", "اعرض سبب الرفض بالكلام بجوار الحقل أو الزر مع role=\"alert\"."),
    },
    "agent_field_ignored": {
        "en": ("People decide with a wrong number.", "Read this field in the calculation, and calculate again when it changes."),
        "ar": ("يبني الناس قرارهم على رقم خاطئ.", "استخدم هذا الحقل في الحساب، وأعد الحساب عند تغييره."),
    },
    "agent_not_returned": {
        "en": ("Places or pieces stay blocked although nobody has them, and are never sold again.", "Work out what is left from the entries that are not cancelled, instead of adding and subtracting a stored number."),
        "ar": ("تبقى أماكن أو قطع محجوزة دون صاحب، فلا تُباع مرة أخرى.", "احسب المتبقي من الطلبات غير الملغاة، بدل زيادة رقم محفوظ وإنقاصه."),
    },
    "agent_way_matters": {
        "en": ("People see a price or a total that does not belong to what they have chosen.", "Work out the result from the values that stand in the form now, after every change, and not from the last result."),
        "ar": ("يرى الناس سعرًا أو مجموعًا لا يخص ما اختاروه.", "احسب النتيجة بعد كل تغيير من القيم الموجودة في النموذج الآن، لا من النتيجة السابقة."),
    },
    "agent_filter_widens": {
        "en": ("People who search more exactly find less of what they want.", "Connect the conditions with AND and not with OR."),
        "ar": ("من يبحث بدقة أكبر يجد ما يريده بصعوبة أكبر.", "اربط الشروط بـ AND وليس بـ OR."),
    },
    "agent_filter_page": {
        "en": ("People believe that there is nothing of this kind.", "Go back to page 1 whenever a filter changes."),
        "ar": ("يظن الناس أنه لا يوجد شيء من هذا النوع.", "ارجع إلى الصفحة 1 كلما تغيّر الفلتر."),
    },
    "agent_language_home": {
        "en": ("People have to look for the page again in the other language.", "Let the link lead to the same page in the other language."),
        "ar": ("يضطر الناس للبحث عن الصفحة من جديد باللغة الأخرى.", "اجعل الرابط يفتح الصفحة نفسها باللغة الأخرى."),
    },
    "agent_sent_twice": {
        "en": ("People pay or book twice without noticing.", "Refuse the second request on the server with a key for each attempt, and switch the button off while the first one runs."),
        "ar": ("يدفع الناس أو يحجزون مرتين دون أن ينتبهوا.", "ارفض الطلب الثاني على الخادم بمفتاح لكل محاولة، وعطّل الزر أثناء تنفيذ الأول."),
    },
    "agent_text_replaced": {
        "en": ("Work is lost without a warning.", "Insert the text where the cursor is, and keep the rest."),
        "ar": ("يضيع العمل دون تحذير.", "أدرج النص في مكان المؤشر واترك الباقي كما هو."),
    },
    "agent_list_stale": {
        "en": ("People choose by a value that is no longer true.", "Read the list from the same stored value as the page, or clear the cached list when the entry is saved."),
        "ar": ("يختار الناس بناءً على قيمة لم تعد صحيحة.", "اقرأ القائمة من نفس القيمة المخزنة، أو امسح النسخة المؤقتة للقائمة عند حفظ العنصر."),
    },
    "agent_marks_lost": {
        "en": ("Work that was saved earlier is wiped without a word.", "Send and store all ticked boxes, not only the ones that changed since the page was opened."),
        "ar": ("عمل محفوظ من قبل يُمسح دون أي تنبيه.", "أرسل كل المربعات المحددة واحفظها، وليس فقط ما تغيّر منذ فتح الصفحة."),
    },
    "agent_state_differs": {
        "en": ("Readers of one language act on the wrong state.", "Correct the two translations, and keep each state with one key for all languages."),
        "ar": ("يتصرف قرّاء إحدى اللغتين بناءً على حالة خاطئة.", "صحّح الترجمتين، واستخدم مفتاحًا واحدًا لكل حالة في جميع اللغات."),
    },
    "agent_time_wrong": {
        "en": ("People come at the wrong time, often by half a day.", "Noon is 12:00 PM and midnight 12:00 AM: let the language's own date functions write the time."),
        "ar": ("يحضر الناس في وقت خاطئ، غالبًا بفارق نصف يوم.", "الظهر هو 12:00 PM ومنتصف الليل 12:00 AM: استخدم دوال التاريخ الجاهزة لكتابة الوقت."),
    },
    "agent_person_shown": {
        "en": ("This is personal data that nobody agreed to publish.", "Leave the name out of public pages on the server, and show it only to the staff who need it."),
        "ar": ("هذه بيانات شخصية لم يوافق أحد على نشرها.", "احذف الاسم من الصفحات العامة على الخادم، واعرضه فقط للموظفين الذين يحتاجونه."),
    },
    "agent_removed_other": {
        "en": ("People lose things that they wanted to keep.", "Remove by the entry's own number, never by its place in the list."),
        "ar": ("يفقد الناس ما أرادوا الاحتفاظ به.", "احذف باستخدام رقم العنصر نفسه، وليس بترتيبه في القائمة."),
    },
    "agent_file_empty": {
        "en": ("People download something that they cannot use.", "Create the file again, and check the size of files when they are written."),
        "ar": ("ينزّل الناس ملفًا لا فائدة منه.", "أنشئ الملف من جديد، وافحص حجم الملفات عند كتابتها."),
    },
    "agent_file_incomplete": {
        "en": ("People rely on a file that is not complete.", "Use the same query for the page and for the file, without a limit."),
        "ar": ("يعتمد الناس على ملف غير كامل.", "استخدم نفس الاستعلام للصفحة وللملف دون حد للعدد."),
    },
    "agent_file_other": {
        "en": ("People hand in a wrong receipt, or see data of another entry.", "Look the file up by the number in its address, and check that it belongs to this account."),
        "ar": ("يقدم الناس إيصالًا خاطئًا أو يرون بيانات عنصر آخر.", "ابحث عن الملف بالرقم الموجود في عنوانه، وتأكد أنه يخص هذا الحساب."),
    },
    "agent_example_refused": {
        "en": ("People who do exactly what the page says cannot go on.", "Clean the value (spaces, hyphens) before it is checked, or change the example."),
        "ar": ("من يتبع كلام الصفحة حرفيًا لا يستطيع المتابعة.", "نظّف القيمة (المسافات والشرطات) قبل فحصها، أو غيّر المثال."),
    },
    "agent_tech_text": {
        "en": ("People do not know what happened or what to do, and attackers learn about the system.", "Write the technical text to the log and show a sentence in ordinary words."),
        "ar": ("لا يعرف المستخدم ماذا حدث وماذا يفعل، ويعرف المهاجم تفاصيل عن النظام.", "اكتب النص التقني في السجل واعرض جملة بكلام عادي."),
    },
    "agent_number_reversed": {
        "en": ("People call a wrong number.", "Give the number a direction of its own."),
        "ar": ("يتصل الناس برقم خاطئ.", "أعطِ الرقم اتجاهًا خاصًا به."),
    },
    "agent_period_differs": {
        "en": ("People expect to pay many times more or less than the real amount.", "Keep the period with the amount, and translate it from there."),
        "ar": ("يتوقع الناس مبلغًا أكبر أو أقل بكثير من الحقيقي.", "احفظ المدة مع المبلغ وترجمها من هناك."),
    },
    "agent_raw_code": {
        "en": ("The text looks broken, and titles are hard to read.", "Escape text once, where it is written into the page, not also when it is stored."),
        "ar": ("النص يبدو معطوبًا والعناوين صعبة القراءة.", "حوّل الرموز مرة واحدة عند كتابة النص في الصفحة، وليس عند التخزين أيضًا."),
    },
    "agent_tab_wrong": {
        "en": ("People work through this list and waste time on entries that are done.", "Compare the condition of the list with its name, above all < against <=."),
        "ar": ("الناس تعتمد على هذه القائمة فيضيع وقتها على عناصر منتهية.", "قارن شرط القائمة باسمها، خصوصًا الفرق بين < و <=."),
    },
    "agent_closed_form": {
        "en": ("The rule is only a sentence: nothing enforces it.", "Check the state on the server when the form arrives, and hide the form with the same check."),
        "ar": ("القاعدة مجرد جملة ولا شيء يطبقها.", "تحقق من الحالة على الخادم عند وصول النموذج، وأخفِ النموذج بنفس الشرط."),
    },
    "agent_currency": {
        "en": ("The customer cannot tell what will be charged.", "Format every amount with one function that knows the currency of the order."),
        "ar": ("العميل لا يعرف المبلغ الذي سيدفعه فعلًا.", "نسّق كل المبالغ بدالة واحدة تعرف عملة الطلب."),
    },
    "agent_opens_other": {
        "en": ("People choose one thing and get the data of another.", "Find the entry by its id, not by its position in a list that may be sorted differently."),
        "ar": ("يختار الشخص شيئًا فتظهر له بيانات شيء آخر.", "ابحث عن العنصر برقمه المميز، لا بترتيبه في قائمة قد تكون مرتبة بشكل مختلف."),
    },
    "agent_input_lost": {
        "en": ("Writing a long text twice makes people give up.", "Render the form again with the values that were sent, together with the message."),
        "ar": ("كتابة نص طويل مرتين تجعل الناس تترك الموقع.", "اعرض النموذج مرة أخرى بالقيم المرسلة مع رسالة الخطأ."),
    },
    "agent_limit_ignored": {
        "en": ("Orders come in that cannot be fulfilled.", "Check the limit of this entry on the server, not only a general one."),
        "ar": ("تصل طلبات لا يمكن تنفيذها.", "تحقق على الخادم من الحد الخاص بهذا العنصر، وليس من حد عام فقط."),
    },
    "agent_threshold": {
        "en": ("Customers who count on the offer pay more than promised.", "Use >= for \"or more\", and test the limit itself."),
        "ar": ("العميل الذي يعتمد على العرض يدفع أكثر مما وُعد به.", "استخدم >= مع عبارة «أو أكثر»، واختبر الحد نفسه."),
    },
    "agent_overlap": {
        "en": ("Two customers arrive for the same thing on the same day.", "Two periods overlap when each one starts before the other ends. Let the database refuse it as well."),
        "ar": ("يصل عميلان لنفس المكان في نفس اليوم.", "تتداخل فترتان عندما تبدأ كل منهما قبل نهاية الأخرى. اجعل قاعدة البيانات ترفض ذلك أيضًا."),
    },
    "agent_extra_kept": {
        "en": ("Customers pay for something they do not want.", "Replace the stored choices with the ones that were sent. A box without a tick sends nothing."),
        "ar": ("يدفع العميل مقابل شيء لا يريده.", "استبدل الاختيارات المحفوظة بالمرسلة. المربع غير المحدد لا يرسل شيئًا."),
    },
    "agent_declined_ok": {
        "en": ("Goods or services are given away without payment.", "Change the order only after the payment provider confirms the payment."),
        "ar": ("يتم تقديم الخدمة أو المنتج بدون مقابل.", "لا تغيّر حالة الطلب إلا بعد تأكيد مزود الدفع."),
    },
    "agent_forgotten": {
        "en": ("People do the same thing again every day.", "Send the change to the server and store it for the account."),
        "ar": ("يكرر الناس نفس الخطوة كل يوم.", "أرسل التغيير إلى الخادم واحفظه في الحساب."),
    },
    "agent_vote_repeat": {
        "en": ("The numbers can be pushed up or down by anybody.", "Store one vote for each person and entry, and calculate the number from the votes."),
        "ar": ("يمكن لأي شخص رفع الأرقام أو خفضها.", "احفظ صوتًا واحدًا لكل شخص ولكل عنصر، واحسب الرقم من الأصوات."),
    },
    "agent_private_shown": {
        "en": ("The site breaks its promise about personal data.", "Check the setting on the server where the page is built."),
        "ar": ("الموقع يخالف وعده بخصوص البيانات الشخصية.", "تحقق من الإعداد على الخادم عند بناء الصفحة."),
    },
    "agent_open_data": {
        "en": ("Anyone who opens the browser's tools can collect it.", "List the fields that may be public, and send only those."),
        "ar": ("أي شخص يفتح أدوات المتصفح يستطيع جمعها.", "حدد الحقول المسموح بنشرها وأرسلها وحدها."),
    },
    "agent_loading": {
        "en": ("People wait for something that never comes.", "Handle an empty answer and an error in the script, and say so on the page."),
        "ar": ("ينتظر الناس شيئًا لن يظهر.", "عالج النتيجة الفارغة والخطأ في السكربت، واعرض رسالة واضحة."),
    },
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
    "agent_choice_reset": {
        "en": ("People book or read something they did not choose.", "Send every choice of the form along when one of them changes, and fill the form from the address."),
        "ar": ("يحجز الناس أو يقرؤون ما لم يختاروه.", "أرسل كل اختيارات النموذج عند تغيير أحدها، واملأ النموذج من العنوان."),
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
    "agent_file_role": {
        "en": ("Employees see data that was meant for a few people.", "Check the role in the export's own route, exactly as on the page."),
        "ar": ("يرى موظفون بيانات مخصصة لعدد محدود من الأشخاص.", "تحقق من الصلاحية داخل مسار التصدير نفسه كما في الصفحة."),
    },
    "agent_colour_only": {
        "en": ("People who do not see colours well, or who use a screen reader, do not get it.", "Write the state beside the mark."),
        "ar": ("من لا يميز الألوان أو يستخدم قارئ شاشة لا تصله المعلومة.", "اكتب الحالة بجوار العلامة."),
    },
    "agent_lang_wrong": {
        "en": ("Screen readers read it with the wrong voice, and browsers offer to translate it.", "Set lang and dir on <html> from the language of the page."),
        "ar": ("قارئ الشاشة ينطق النص بلغة خاطئة، والمتصفح يعرض ترجمته.", "اضبط lang و dir في <html> حسب لغة الصفحة."),
    },
    "agent_rule_ignored": {
        "en": ("People rely on the rule, and wrong or weak data is stored.", "Check the rule on the server and answer with the same words beside the field."),
        "ar": ("المستخدم يعتمد على القاعدة، وتُحفظ بيانات خاطئة أو ضعيفة.", "تحقق من القاعدة على الخادم، واعرض نفس الكلام بجوار الحقل."),
    },
    "agent_code_repeat": {
        "en": ("Anyone can bring the price down to almost nothing.", "Store the code with the order and calculate the discount from the full price each time."),
        "ar": ("يمكن لأي شخص تقليل السعر إلى ما يقارب الصفر.", "احفظ الكود مع الطلب واحسب الخصم كل مرة من السعر الكامل."),
    },
    "agent_ends_reversed": {
        "en": ("Impossible ranges are stored and shown to other people.", "Compare the two values on the server and explain it beside the second field."),
        "ar": ("تُحفظ قيم مستحيلة وتظهر للآخرين.", "قارن القيمتين على الخادم واعرض السبب بجوار الحقل الثاني."),
    },
    "agent_total_moved": {
        "en": ("People pay another amount than the one they agreed to.", "Calculate the total in one place and use it on every step and on the button."),
        "ar": ("يدفع العميل مبلغًا غير الذي وافق عليه.", "احسب الإجمالي في مكان واحد واستخدمه في كل خطوة وعلى الزر."),
    },
    "agent_step_lost": {
        "en": ("People who want to correct something have to start again, and many leave.", "Keep the values of every step until the form is finished, and show them when the step is opened again."),
        "ar": ("من يريد تصحيح شيء يبدأ من جديد، وكثيرون يتركون الموقع.", "احتفظ بقيم كل خطوة حتى نهاية النموذج واعرضها عند فتح الخطوة مرة أخرى."),
    },
    "agent_removed_more": {
        "en": ("People lose things that they wanted to keep.", "Remove the entry by the id of its line, not by the product or by its name."),
        "ar": ("يفقد المستخدم عناصر أراد الاحتفاظ بها.", "احذف العنصر برقم السطر نفسه، وليس برقم المنتج أو اسمه."),
    },
    "agent_no_effect": {
        "en": ("People rely on it, and the other side never hears of it.", "Store the new state first, and show the message only when that has worked."),
        "ar": ("يعتمد المستخدم على الرسالة والطرف الآخر لا يعلم شيئًا.", "احفظ الحالة الجديدة أولًا، واعرض الرسالة فقط بعد نجاح الحفظ."),
    },
    "agent_dialog_keyboard": {
        "en": ("People who use the keyboard or a screen reader cannot use it.", "Use the <dialog> element with showModal(): it moves the focus, closes with Escape and is announced."),
        "ar": ("من يستخدم لوحة المفاتيح أو قارئ الشاشة لا يستطيع استخدامها.", "استخدم عنصر <dialog> مع showModal(): ينقل التركيز ويغلق بمفتاح Escape ويُعلن عنه."),
    },
    "agent_bag_lost": {
        "en": ("People who change the language lose their order.", "Keep one basket for each visitor, whatever the language of the page."),
        "ar": ("من يغير اللغة يفقد طلبه.", "احتفظ بسلة واحدة لكل زائر مهما كانت لغة الصفحة."),
    },
    "agent_judged": {
        "en": ("The tester judged that this works against the visitor.", "Repeat the steps in the evidence, and correct what the page shows."),
        "ar": ("رأى المختبِر أن هذا يضر الزائر.", "كرّر الخطوات المذكورة في الدليل، ثم صحّح ما تعرضه الصفحة."),
    },
    "agent_late_early": {
        "en": ("People pay or hurry for nothing, or stop trusting the list.", "Late means that the day is over: compare with < today, not <= today."),
        "ar": ("يقلق الناس أو يستعجلون بلا سبب.", "المتأخر هو ما انتهى يومه: قارن بعلامة < اليوم وليس <=."),
    },
    "agent_addresses_shown": {
        "en": ("Addresses are personal data. They can be collected, sold or used for false messages.", "Name the group only, for example \"To: parents of class 4B\", and never send the addresses to the browser."),
        "ar": ("العناوين بيانات شخصية يمكن جمعها أو استخدامها في رسائل احتيال.", "اكتب اسم المجموعة فقط، ولا ترسل العناوين إلى المتصفح أصلًا."),
    },
    "agent_steps_mirrored": {
        "en": ("People read the steps in the wrong order.", "Do not fix the direction or the left side in CSS: let the row follow the page, and use inline-start in place of left."),
        "ar": ("يقرأ الناس الخطوات بترتيب خاطئ.", "لا تثبّت الاتجاه أو اليسار في CSS: اترك الصف يتبع اتجاه الصفحة واستخدم inline-start."),
    },
    "agent_tab_jumps": {
        "en": ("Somebody who types without a mouse, or hears the page read aloud, fills in the wrong fields.", "Put the fields into the page in the order in which they are filled in, and take out every tabindex above 0."),
        "ar": ("من يستخدم لوحة المفاتيح أو قارئ الشاشة يكتب في الحقل الخاطئ.", "رتّب الحقول داخل الصفحة بترتيب تعبئتها، واحذف أي tabindex أكبر من 0."),
    },
    "agent_time_differs": {
        "en": ("Some visitors come at the wrong time.", "Keep times in one place and use them in every language."),
        "ar": ("بعض الزوار يأتون في الوقت الخطأ.", "احفظ المواعيد في مكان واحد واستخدمها في كل اللغات."),
    },
    "agent_total_partial": {
        "en": ("People decide with a number that is too low.", "Add up all entries, or write beside the number that it is only for those shown."),
        "ar": ("يتخذ الناس قراراتهم برقم أقل من الحقيقي.", "اجمع كل العناصر، أو اكتب بجانب الرقم أنه للمعروض فقط."),
    },
    "agent_moves_alone": {
        "en": ("People who read slowly, or are distracted by movement, cannot finish reading (WCAG 2.2.2).", "Add a pause button, stop while the keyboard or the mouse is there, and do not start for people who ask for less movement."),
        "ar": ("من يقرأ ببطء أو تشتته الحركة لا يستطيع إكمال القراءة (WCAG 2.2.2).", "أضف زر إيقاف، وأوقف الحركة عند مرور الماوس أو لوحة المفاتيح، ولا تبدأها لمن طلب تقليل الحركة."),
    },
    "agent_sort_one_way": {
        "en": ("The newest or the largest entries stay at the end, page after page.", "Keep the direction with the column, and turn it round when the same column is clicked again."),
        "ar": ("أحدث العناصر أو أكبرها تبقى في النهاية.", "احفظ الاتجاه مع العمود واعكسه عند الضغط على العمود نفسه مرة أخرى."),
    },
    "agent_typing_race": {
        "en": ("An answer that arrives late replaces the right one, and people pick the wrong entry.", "Cancel the earlier request, or use an answer only if it belongs to what stands in the field now."),
        "ar": ("رد متأخر يحل محل الرد الصحيح فيختار الناس العنصر الخطأ.", "ألغِ الطلب السابق، أو استخدم الرد فقط إذا كان لما هو مكتوب الآن."),
    },
    "agent_swap_partial": {
        "en": ("One side gets the other side's data, and the parcel or message goes to the wrong place.", "Exchange the two sides as a whole, not field by field from a list that somebody has to keep up to date."),
        "ar": ("يأخذ طرف بيانات الطرف الآخر فيذهب الشحن للمكان الخطأ.", "بدّل الطرفين ككل، وليس حقلًا حقلًا من قائمة تُنسى."),
    },
    "agent_hover_only": {
        "en": ("On a phone, and for people who use the keyboard, these actions do not exist.", "Show them always, or also when something in the entry has the focus; hide with opacity, not with visibility."),
        "ar": ("على الهاتف ولمن يستخدم لوحة المفاتيح هذه الأزرار غير موجودة.", "أظهرها دائمًا، أو أيضًا عند وصول التركيز إلى العنصر، واستخدم opacity وليس visibility."),
    },
    "agent_comma_ignored": {
        "en": ("Two and a half becomes twenty-five, and the price is wrong by a factor of ten.", "Read a comma with one or two digits behind it as a decimal point, or refuse it with a message."),
        "ar": ("اثنان ونصف يصبح خمسة وعشرين، والسعر يتضاعف عشر مرات.", "اعتبر الفاصلة التي بعدها رقم أو رقمان علامة عشرية، أو ارفضها برسالة."),
    },
    "agent_unit_ignored": {
        "en": ("Somebody who uses the other unit gets a wrong price.", "Convert the number into one unit before anything is calculated."),
        "ar": ("من يستخدم الوحدة الأخرى يحصل على سعر خاطئ.", "حوّل الرقم إلى وحدة واحدة قبل أي حساب."),
    },
    "agent_empty_kept": {
        "en": ("An old number or note can never be taken out.", "Tell \"not sent\" and \"sent empty\" apart; an empty text is a value too."),
        "ar": ("لا يمكن حذف رقم أو ملاحظة قديمة.", "فرّق بين \"لم يُرسل\" و\"أُرسل فارغًا\"؛ النص الفارغ قيمة أيضًا."),
    },
    "agent_zero_lost": {
        "en": ("Nothing and zero are different things: no points, no stock, no fee.", "Check for a missing value, not for a false one."),
        "ar": ("الصفر يختلف عن عدم وجود قيمة.", "افحص غياب القيمة وليس كونها صفرًا."),
    },
    "agent_import_short": {
        "en": ("Somebody is missing from the list, and nobody notices.", "Read the last line also without a line break at its end, and name every row that was left out."),
        "ar": ("يضيع سجل دون أن يلاحظ أحد.", "اقرأ السطر الأخير حتى بدون سطر جديد بعده، واذكر كل صف تُرك."),
    },
    "agent_file_ending": {
        "en": ("Many cameras write .JPG, so people are told that their photo is no photo.", "Compare the ending in small letters, or better, look at the content of the file."),
        "ar": ("كاميرات كثيرة تكتب .JPG فيُقال للناس إن صورتهم ليست صورة.", "قارن الامتداد بعد تحويله لحروف صغيرة، والأفضل فحص محتوى الملف."),
    },
    "agent_form_stuck": {
        "en": ("People believe that it was sent, or give up.", "A field that is hidden must not be required: switch it off together with what it belongs to."),
        "ar": ("يظن الناس أنه أُرسل أو يتركون الموقع.", "الحقل المخفي يجب ألا يكون مطلوبًا: عطّله مع الجزء الذي يتبعه."),
    },
    "agent_failed_stored": {
        "en": ("People send it again, and it is there twice.", "Store and answer together: what comes after storing, such as an email, must not turn the answer into an error."),
        "ar": ("يعيد الناس الإرسال فيتكرر.", "ما يأتي بعد الحفظ، مثل إرسال بريد، يجب ألا يحوّل الرد إلى خطأ."),
    },
    "agent_edit_added": {
        "en": ("Old and new stand side by side, and people use the wrong one.", "Update the entry by its number; do not add one."),
        "ar": ("القديم والجديد جنبًا إلى جنب فيستخدم الناس الخطأ.", "حدّث السجل برقمه ولا تضف سجلًا جديدًا."),
    },
    "agent_name_shown": {
        "en": ("The site breaks a promise about personal data.", "Decide on the server who may see the name, and leave it out of the page for everybody else."),
        "ar": ("الموقع يخالف وعدًا يخص بيانات شخصية.", "قرر على الخادم من يرى الاسم، واحذفه من الصفحة لغيره."),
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
    "agent_house_rule": [("python", "python", "charge = min(days * RATE, LATE_CAP)   # the page with the rules shows LATE_CAP too")],
    "agent_secret_shown": [("python", "python", "if user.role != \"agent\":\n    home.pop(\"lowest_price\")   # before the page is written")],
    "agent_empty_silent": [("html", "html", "{% if not rows %}<p role=\"status\">Nothing matches these filters. <a href=\"/homes\">Show all</a></p>{% endif %}")],
    "agent_digits_ignored": [("python", "python", "value = value.translate(str.maketrans(\"٠١٢٣٤٥٦٧٨٩\", \"0123456789\"))")],
    "agent_silent_error": [("javascript", "javascript", "const r = await fetch(url, options);\nif (!r.ok) alertBox.textContent = (await r.json()).message;   // <p role=\"alert\">")],
    "agent_field_ignored": [("javascript", "javascript", "for (const f of form.elements) f.addEventListener('input', calculate);   // and calculate() reads every field")],
    "agent_not_returned": [("sql", "sql", "SELECT capacity - COALESCE(SUM(people) FILTER (WHERE state <> 'cancelled'), 0) AS places_left FROM tours LEFT JOIN bookings ON bookings.tour_id = tours.id WHERE tours.id = $1 GROUP BY capacity;")],
    "agent_way_matters": [("javascript", "javascript", "form.addEventListener('input', () => { const d = Object.fromEntries(new FormData(form)); total.textContent = money(price(d)); });   // from the form as it is now")],
    "agent_filter_widens": [("sql", "sql", "SELECT * FROM works WHERE ($1::text IS NULL OR district = $1) AND ($2::text IS NULL OR kind = $2);")],
    "agent_filter_page": [("javascript", "javascript", "params.set('period', value); params.delete('page');   // a new filter starts on page 1")],
    "agent_language_home": [("html", "html", "<a href=\"/en/tours\" hreflang=\"en\">English</a>   <!-- on /tours: the same page, not /en -->")],
    "agent_sent_twice": [("sql", "sql", "CREATE UNIQUE INDEX one_booking ON bookings (class_id, member_id) WHERE state <> 'cancelled';")],
    "agent_text_replaced": [("javascript", "javascript", "box.setRangeText(template, box.selectionStart, box.selectionEnd, 'end');   // not box.value = template")],
    "agent_list_stale": [("sql", "sql", "SELECT h.id, h.title, h.price FROM homes h;   -- not a price copied into the list table")],
    "agent_marks_lost": [("sql", "sql", "INSERT INTO present (class_id, person_id) VALUES (:class, :person) ON CONFLICT DO NOTHING;\n-- or send every ticked box, not only the ones that changed")],
    "agent_state_differs": [("python", "python", "assert set(STATES_EN) == set(STATES_AR)   # then look at each pair with somebody who reads both")],
    "agent_time_wrong": [("javascript", "javascript", "new Intl.DateTimeFormat(\"en\", { hour: \"numeric\", minute: \"2-digit\", hour12: true }).format(date)")],
    "agent_person_shown": [("html", "html", "<!-- for everybody -->\n<li>On loan, due back on 4 May</li>")],
    "agent_removed_other": [("javascript", "javascript", "list = list.filter((x) => x.id !== button.dataset.id);   // not list.splice(index, 1)")],
    "agent_file_empty": [("bash", "bash", "find public/files -size 0   # must print nothing")],
    "agent_file_incomplete": [("sql", "sql", "SELECT * FROM loans WHERE member_id = :id ORDER BY returned_at DESC;   -- no LIMIT in the export")],
    "agent_file_other": [("sql", "sql", "SELECT * FROM payments WHERE id = :id AND member_id = :me;   -- not ORDER BY paid_at DESC LIMIT 1")],
    "agent_example_refused": [("python", "python", "isbn = re.sub(r\"[\\s-]\", \"\", form.isbn)   # then check it")],
    "agent_tech_text": [("python", "python", "except UniqueViolation:\n    log.info(\"second reservation\")\n    return error(\"You have already reserved this title.\")")],
    "agent_number_reversed": [("html", "html", "<bdi dir=\"ltr\">0555 018 200</bdi>")],
    "agent_period_differs": [("python", "python", "t(f\"per_{home.rent_period}\")   # \"a year\", \"سنويًا\"")],
    "agent_raw_code": [("python", "python", "title = form.title                # stored as typed\nreturn templates.TemplateResponse(request, \"search.html\", {\"title\": title})   # the template escapes it once")],
    "agent_tab_wrong": [("sql", "sql", "SELECT * FROM threads t WHERE NOT EXISTS (SELECT 1 FROM replies r WHERE r.thread_id = t.id);")],
    "agent_closed_form": [("python", "python", "if thread.locked:\n    raise HTTPException(409, \"New replies are closed\")   # the template hides the form with the same field")],
    "agent_currency": [("javascript", "javascript", "export const money = (n, currency) => new Intl.NumberFormat(lang, { style: 'currency', currency }).format(n);\nmoney(order.total, order.currency);")],
    "agent_opens_other": [("javascript", "javascript", "pin.dataset.id = home.id;\npin.onclick = () => show(homes.find((h) => h.id === pin.dataset.id));   // not homes[index]")],
    "agent_input_lost": [("python", "python", "if errors:\n    return render(\"new.html\", values=form, errors=errors, status_code=422)   # not values={}")],
    "agent_rule_ignored": [("python", "python", "if form.email != form.email_again:\n    errors[\"email_again\"] = \"The two addresses are not the same.\"")],
    "agent_code_repeat": [("python", "python", "order.code = code                      # one place for one code, not a list\norder.total = full_price(order) * (1 - rate(code))   # never order.total * (1 - rate)")],
    "agent_ends_reversed": [("python", "python", "if form.high < form.low:\n    errors[\"high\"] = \"This must not be below the lowest value.\"")],
    "agent_total_moved": [("python", "python", "def total(order):   # the only place that adds up an order; every step and the payment call it\n    return sum(i.price * i.count for i in order.items) + fee(order)")],
    "agent_step_lost": [("html", "html", "<input name=\"phone\" value=\"{{ draft.phone }}\">   <!-- the value kept from this step -->")],
    "agent_removed_more": [("python", "python", "basket.lines = [x for x in basket.lines if x.id != line_id]   # not x.product != product")],
    "agent_no_effect": [("python", "python", "item.state = \"withdrawn\"\ndb.commit()\nflash(\"Your application was withdrawn.\")   # after the commit")],
    "agent_dialog_keyboard": [("html", "html", "<dialog id=\"adjust\" aria-labelledby=\"t\">...</dialog>\n<script>document.getElementById(\"adjust\").showModal();</script>")],
    "agent_bag_lost": [("python", "python", "basket = session.setdefault(\"basket\", [])   # not session[f\"basket_{lang}\"]")],
    "agent_lang_wrong": [("html", "html", "<html lang=\"ar\" dir=\"rtl\">   <!-- the language of this page, not of the template -->")],
    "agent_colour_only": [("html", "html", "<td><span class=\"dot late\" aria-hidden=\"true\"></span> Late</td>   <!-- the word says it, the colour only helps -->")],
    "agent_limit_ignored": [("python", "python", "if form.guests > home.sleeps:\n    errors[\"guests\"] = f\"This home sleeps at most {home.sleeps}.\"")],
    "agent_threshold": [("python", "python", "discount = rate if nights >= LONG_STAY else 0   # \"7 nights or more\" includes 7")],
    "agent_overlap": [("sql", "sql", "SELECT 1 FROM bookings WHERE home_id = :home AND starts < :end AND ends > :start;   -- a row: not free")],
    "agent_extra_kept": [("python", "python", "draft.extras = [x for x in EXTRAS if x in form.getlist(\"extra\")]   # not draft.extras + new ones")],
    "agent_declined_ok": [("python", "python", "result = provider.charge(order)\nif result.approved:\n    order.status = \"paid\"   # nowhere else")],
    "agent_forgotten": [("javascript", "javascript", "const r = await fetch('/api/notifications/read', { method: 'POST' });\nif (r.ok) markAllAsRead();   // the page changes only after it is stored")],
    "agent_vote_repeat": [("sql", "sql", "CREATE UNIQUE INDEX one_vote ON votes (post_id, user_id);\nSELECT coalesce(sum(value), 0) FROM votes WHERE post_id = :id;")],
    "agent_private_shown": [("python", "python", "public = {\"name\": user.name}\nif user.show_email:\n    public[\"email\"] = user.email")],
    "agent_open_data": [("python", "python", "PUBLIC = (\"id\", \"name\", \"price\")\nreturn [{k: row[k] for k in PUBLIC} for row in rows]   # not the whole row")],
    "agent_loading": [("javascript", "javascript", "const rows = await load();\nstatus.textContent = rows.length ? `${rows.length} found` : 'Nothing matches these filters';")],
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
    "agent_choice_reset": [("javascript", "javascript", "form.addEventListener('change', () => form.requestSubmit());   // the whole form, not only the field that changed")],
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
    "agent_access": _ACCESS, "agent_file_open": _ACCESS, "agent_file_role": _ACCESS,
    "agent_idor": [("sql", "sql", "SELECT * FROM orders WHERE id = :id AND customer_id = :signed_in_customer;   -- no row: answer 404")],
    "agent_markup": [("javascript", "javascript", "title.textContent = userText;      // shown as text\n// not: title.innerHTML = userText"),
                     ("python", "python", "from markupsafe import escape\nheading = f\"<h1>Results for {escape(query)}</h1>\"")],
    "agent_late_early": [("javascript", "javascript", "const late = item.due < today && !item.done;   // due today is not late yet")],
    "agent_addresses_shown": [("python", "python", "shown_to = message.group.name if not user.is_staff else message.recipients")],
    "agent_steps_mirrored": [("css", "css", ".steps { display: flex; }               /* follows dir=\"rtl\" by itself: no direction: ltr, no float: left */\n.steps li { margin-inline-end: 1rem; }")],
    "agent_tab_jumps": [("html", "html", "<fieldset><legend>Sender</legend> ...all its fields... </fieldset>\n<fieldset><legend>Recipient</legend> ...all its fields... </fieldset>   <!-- no tabindex=\"1\", \"2\" -->")],
    "agent_time_differs": [("javascript", "javascript", "t('opening', { from: OPENING.from, until: OPENING.until })   // the same values for every language")],
    "agent_total_partial": [("sql", "sql", "SELECT sum(amount) FROM deals WHERE stage = :stage;   -- without the LIMIT of the list")],
    "agent_moves_alone": [("javascript", "javascript", "if (!matchMedia('(prefers-reduced-motion: reduce)').matches) start();\npauseButton.onclick = () => (running ? stop() : start());")],
    "agent_sort_one_way": [("javascript", "javascript", "const down = sort.key === key ? !sort.down : false;\nrows.sort((a, b) => (down ? -1 : 1) * compare(a[key], b[key]));")],
    "agent_typing_race": [("javascript", "javascript", "controller?.abort();\ncontroller = new AbortController();\nconst r = await fetch(url, { signal: controller.signal });")],
    "agent_swap_partial": [("javascript", "javascript", "[form.sender, form.recipient] = [form.recipient, form.sender];   // every field of both")],
    "agent_hover_only": [("css", "css", "tr .actions { opacity: 0; }\ntr:hover .actions, tr:focus-within .actions { opacity: 1; }\n@media (hover: none) { tr .actions { opacity: 1; } }")],
    "agent_comma_ignored": [("javascript", "javascript", "const n = Number(/^\\d+,\\d{1,2}$/.test(text) ? text.replace(',', '.') : text);   // not text.replace(',', '')")],
    "agent_unit_ignored": [("python", "python", "kilograms = weight * Decimal(\"0.45359237\") if unit == \"lb\" else weight")],
    "agent_empty_kept": [("python", "python", "if \"phone\" in data:            # not: if data.get(\"phone\")\n    contact.phone = data[\"phone\"]")],
    "agent_zero_lost": [("javascript", "javascript", "const points = input ?? null;      // not: input || null"), ("python", "python", "if points is not None:            # not: if points:")],
    "agent_import_short": [("python", "python", "rows = list(csv.reader(io.StringIO(text)))[1:]   # not text.split(\"\\n\")[1:-1]")],
    "agent_file_ending": [("python", "python", "ending = Path(upload.filename).suffix.lower()")],
    "agent_form_stuck": [("javascript", "javascript", "part.hidden = !chosen;\npart.disabled = !chosen;   // a disabled <fieldset> is neither checked nor sent")],
    "agent_failed_stored": [("python", "python", "report = save(data)\ntry:\n    send_mail(report)\nexcept MailError:\n    log.warning(\"mail is sent later\")   # the report is stored, so the answer is yes\nreturn stored(report)")],
    "agent_edit_added": [("sql", "sql", "UPDATE addresses SET name = :name, street = :street WHERE id = :id;   -- not INSERT")],
    "agent_name_shown": [("python", "python", "author = report.author.name if viewer.is_staff or not report.anonymous else None")],
}
