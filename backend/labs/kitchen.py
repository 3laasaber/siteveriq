"""Qandeel Kitchen: ordering food for delivery or pickup, in Arabic and English, with a kitchen board for staff."""

import re
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse

from labs.kit import Lab, e, fields, go, local_path, sess, valid_email

ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="9" fill="#2b1d14"/><path d="M16 5l6 7-2 12h-8L10 12z" fill="#e9a23b"/><circle cx="16" cy="16" r="3" fill="#2b1d14"/></svg>'
WORDS = {
    "comma": (", ", "، "), "name": ("Qandeel Kitchen", "مطبخ قنديل"), "skip": ("Skip to content", "انتقل إلى المحتوى"), "menu": ("Menu", "القائمة"), "basket": ("Basket", "السلة"), "track": ("Track an order", "تتبع الطلب"), "visit": ("Visit us", "زورونا"),
    "orders": ("My orders", "طلباتي"), "board": ("Kitchen board", "لوحة المطبخ"), "signin": ("Sign in", "تسجيل الدخول"), "signout": ("Sign out", "تسجيل الخروج"), "main_nav": ("Main", "الرئيسية"), "privacy": ("Privacy", "الخصوصية"),
    "open": ("Open daily from 12:00 to 23:00. Last orders for 22:30.", "نفتح يوميًا من 12:00 إلى 23:00. آخر موعد للطلبات 22:30."),
    "about": ("Levantine food cooked to order in Marsa Nour, for delivery or pickup.", "أطباق شامية تُطهى عند الطلب في مرسى نور، مع التوصيل أو الاستلام."),
    "hello": ("Warm plates from our lamp-lit kitchen", "أطباق دافئة من مطبخ على ضوء القنديل"), "hello2": ("Everything is cooked after you order. Choose delivery in Marsa Nour or pick it up yourself.", "نطهو كل طبق بعد طلبك. اختر التوصيل داخل مرسى نور أو استلم طلبك بنفسك."),
    "see_menu": ("See the menu", "تصفح القائمة"), "loved": ("Often ordered", "الأكثر طلبًا"), "sections": ("Sections", "الأقسام"), "how": ("How it works", "كيف نعمل"),
    "how1": ("Choose your dishes and the choices that go with them.", "اختر الأطباق والإضافات التي تناسبك."), "how2": ("Choose delivery or pickup and a time.", "اختر التوصيل أو الاستلام والوقت المناسب."), "how3": ("Pay in cash or by card, then follow the order.", "ادفع نقدًا أو بالبطاقة ثم تابع حالة الطلب."),
    "all": ("All dishes", "كل الأطباق"), "veg_only": ("Vegetarian dishes", "أطباق نباتية"), "veg": ("Vegetarian", "نباتي"), "none_found": ("No dish matches your search.", "لا يوجد طبق يطابق بحثك."), "search": ("Search the menu", "ابحث في القائمة"), "find": ("Search", "بحث"),
    "allergens": ("Allergens", "مسببات الحساسية"), "contains": ("Contains:", "يحتوي على:"), "no_allergens": ("None of the listed allergens.", "لا يحتوي على مسببات الحساسية المدرجة."), "required": ("required", "مطلوب"), "optional": ("optional", "اختياري"),
    "qty": ("Quantity", "الكمية"), "total": ("Total", "المجموع"), "add": ("Add to basket", "أضف إلى السلة"), "back_menu": ("Back to the menu", "العودة إلى القائمة"), "added": ("Added to your basket.", "أُضيف الطبق إلى السلة."), "vat": ("Prices include VAT.", "الأسعار تشمل ضريبة القيمة المضافة."),
    "pick_err": ("Please choose:", "يرجى الاختيار:"), "qty_err": ("Choose a quantity from 1 to 20.", "اختر كمية من 1 إلى 20."), "check": ("Please check the following:", "يرجى مراجعة ما يلي:"),
    "empty": ("Your basket is empty.", "سلتك فارغة."), "dish": ("Dish", "الطبق"), "each": ("Price each", "سعر الوحدة"), "update": ("Update", "تحديث"), "remove": ("Remove", "حذف"), "action": ("Change", "تعديل"), "updated": ("Your basket was updated.", "تم تحديث السلة."),
    "sub": ("Dishes", "الأطباق"), "fee": ("Delivery", "التوصيل"), "fee_tip": ("Delivery costs {} for each order. Pickup is free.", "رسوم التوصيل {} لكل طلب. الاستلام مجاني."), "min": ("The minimum for delivery is {}. There is no minimum for pickup.", "الحد الأدنى للتوصيل هو {}. لا يوجد حد أدنى للاستلام."), "to_checkout": ("Continue to checkout", "متابعة الطلب"),
    "min_err": ("Delivery starts at {}. Add more dishes or choose pickup.", "يبدأ التوصيل من {}. أضف أطباقًا أخرى أو اختر الاستلام."),
    "checkout": ("Delivery or pickup", "التوصيل أو الاستلام"), "mode": ("How would you like your order?", "كيف تود استلام طلبك؟"), "delivery": ("Delivery", "توصيل"), "pickup": ("Pickup at the restaurant", "استلام من المطعم"), "full_name": ("Full name", "الاسم الكامل"),
    "phone": ("Mobile number", "رقم الجوال"), "phone_tip": ("10 digits beginning with 05", "10 أرقام تبدأ بـ 05"), "area": ("Area", "المنطقة"), "choose": ("Choose", "اختر"), "address": ("Street, building and door", "الشارع والمبنى ورقم الباب"), "notes": ("Notes for the kitchen or the driver", "ملاحظات للمطبخ أو السائق"),
    "slot": ("Time", "الوقت"), "today": ("Today", "اليوم"), "tomorrow": ("Tomorrow", "غدًا"), "to_pay": ("Continue to payment", "متابعة إلى الدفع"), "back": ("Back", "رجوع"),
    "name_err": ("Enter your full name.", "أدخل اسمك الكامل."), "phone_err": ("Enter a mobile number of 10 digits beginning with 05.", "أدخل رقم جوال من 10 أرقام يبدأ بـ 05."), "area_err": ("Choose your area.", "اختر منطقتك."), "address_err": ("Enter your street, building and door.", "أدخل الشارع والمبنى ورقم الباب."),
    "slot_err": ("Choose a time from the list.", "اختر وقتًا من القائمة."), "notes_err": ("Use at most 200 characters.", "استخدم 200 حرف على الأكثر."), "mode_err": ("Choose delivery or pickup.", "اختر التوصيل أو الاستلام."),
    "pay": ("Check and pay", "المراجعة والدفع"), "your_order": ("Your order", "طلبك"), "details": ("Your details", "بياناتك"), "change": ("Change", "تغيير"), "pay_how": ("How would you like to pay?", "كيف تود الدفع؟"), "cash": ("Cash when you receive the order", "نقدًا عند الاستلام"), "card": ("Card", "بطاقة"),
    "sandbox": ("Sandbox mode: no money moves. Use card number 4242 4242 4242 4242.", "وضع تجريبي: لا يتم خصم أي مبلغ. استخدم البطاقة رقم 4242 4242 4242 4242."), "card_no": ("Card number, only for card payment", "رقم البطاقة، للدفع بالبطاقة فقط"), "card_err": ("Enter the sandbox card number to pay by card.", "أدخل رقم البطاقة التجريبية للدفع بالبطاقة."), "pay_err": ("Choose how you want to pay.", "اختر طريقة الدفع."),
    "place": ("Place order", "تأكيد الطلب"), "thanks": ("Thank you. We have received your order.", "شكرًا لك. استلمنا طلبك."), "order": ("Order", "الطلب"), "status": ("Status", "الحالة"), "when": ("Time", "الموعد"), "placed": ("Ordered on", "تاريخ الطلب"), "refresh": ("Refresh status", "تحديث الحالة"),
    "received": ("Received", "تم استلام الطلب"), "preparing": ("Being prepared", "قيد التحضير"), "on_way": ("On its way", "في الطريق"), "ready": ("Ready for pickup", "جاهز للاستلام"), "done": ("Completed", "مكتمل"), "cancelled": ("Cancelled", "ملغى"),
    "cancel": ("Cancel order", "إلغاء الطلب"), "cancel_tip": ("You can cancel until the kitchen starts cooking.", "يمكنك الإلغاء قبل أن يبدأ المطبخ بالتحضير."), "was_cancelled": ("Your order was cancelled.", "تم إلغاء طلبك."), "no_cancel": ("This order can no longer be cancelled.", "لم يعد من الممكن إلغاء هذا الطلب."), "paid_by": ("Payment", "الدفع"),
    "track_tip": ("Enter the order number and the mobile number that was used for the order.", "أدخل رقم الطلب ورقم الجوال المستخدم عند الطلب."), "order_no": ("Order number", "رقم الطلب"), "order_eg": ("For example Q-2040", "مثال: Q-2040"), "show": ("Show order", "عرض الطلب"), "track_err": ("We could not find an order with this number and mobile number.", "لم نجد طلبًا بهذا الرقم ورقم الجوال."),
    "no_orders": ("You have not ordered anything yet.", "لم تطلب أي شيء بعد."), "email": ("Email address", "البريد الإلكتروني"), "password": ("Password", "كلمة المرور"), "signin_err": ("The email address or the password is not correct.", "البريد الإلكتروني أو كلمة المرور غير صحيحة."), "new_here": ("New here?", "ليس لديك حساب؟"), "register": ("Create an account", "إنشاء حساب"), "lost": ("Lost your password? Call us on 04 555 0170.", "نسيت كلمة المرور؟ اتصل بنا على 04 555 0170."),
    "email_err": ("Enter an email address such as name@post.example.", "أدخل بريدًا إلكترونيًا مثل name@post.example."), "email_used": ("This email address cannot be used.", "لا يمكن استخدام هذا البريد الإلكتروني."), "pass_tip": ("At least 10 characters, with a letter and a digit.", "10 أحرف على الأقل، منها حرف ورقم."), "pass_err": ("The password needs at least 10 characters, with a letter and a digit.", "يجب أن تتكون كلمة المرور من 10 أحرف على الأقل، منها حرف ورقم."), "welcome": ("Welcome. Your account is ready.", "أهلًا بك. حسابك جاهز."),
    "lost_title": ("Page not found", "الصفحة غير موجودة"), "lost_text": ("We could not find this page.", "لم نتمكن من العثور على هذه الصفحة."), "oops": ("Something went wrong", "حدث خطأ ما"), "oops_text": ("Please try again in a moment.", "يرجى المحاولة مرة أخرى بعد قليل."), "no_access": ("No access", "لا تملك صلاحية الدخول"), "no_access_text": ("This page is for the kitchen team.", "هذه الصفحة مخصصة لفريق المطبخ."),
    "customer": ("Customer", "العميل"), "next": ("Next step", "الخطوة التالية"), "no_open": ("There are no open orders.", "لا توجد طلبات مفتوحة."), "moved": ("The order was updated.", "تم تحديث الطلب."), "expired": ("Please choose a time again.", "يرجى اختيار الوقت مرة أخرى."), "mark": ("Mark as:", "تغيير إلى:"),
    "where": ("Where we are", "موقعنا"), "where_text": ("12 Lantern Street, Old Town, Marsa Nour. Parking behind the building.", "12 شارع القنديل، البلدة القديمة، مرسى نور. تتوفر مواقف خلف المبنى."), "hours": ("Opening hours", "ساعات العمل"), "call": ("Call us on 04 555 0170.", "اتصل بنا على 04 555 0170."), "deliver": ("Where we deliver", "مناطق التوصيل"),
    "slots_text": ("Delivery and pickup are possible every half hour from 12:30 to 22:30.", "التوصيل والاستلام متاحان كل نصف ساعة من 12:30 إلى 22:30."), "allergy_text": ("Tell us about allergies before you order. The allergens of every dish are listed on its page.", "أخبرنا عن أي حساسية قبل الطلب. تجد مسببات الحساسية في صفحة كل طبق."),
    "privacy1": ("We use your name, mobile number and address to prepare and deliver your order. Only you, the kitchen team and the driver can see them.", "نستخدم اسمك ورقم جوالك وعنوانك لتحضير طلبك وتوصيله. لا يطلع عليها سواك وفريق المطبخ والسائق."),
    "privacy2": ("We delete orders after twelve months. One cookie keeps your basket and your sign-in. There is no tracking.", "نحذف الطلبات بعد اثني عشر شهرًا. نستخدم ملف ارتباط واحدًا لحفظ السلة وتسجيل الدخول، ولا نتتبع الزوار."),
}
SECTIONS = {"cold": ("Cold starters", "مقبلات باردة"), "hot": ("Warm starters", "مقبلات ساخنة"), "grill": ("From the grill", "مشويات"), "main": ("Main dishes", "أطباق رئيسية"), "sweet": ("Sweets", "حلويات"), "drink": ("Drinks", "مشروبات")}
ALLERGENS = {"gluten": ("gluten", "الغلوتين"), "nuts": ("nuts", "المكسرات"), "dairy": ("milk", "الحليب"), "sesame": ("sesame", "السمسم"), "egg": ("egg", "البيض"), "fish": ("fish", "السمك")}
AREAS = {"old": ("Old Town", "البلدة القديمة"), "harbour": ("Harbour District", "حي الميناء"), "palm": ("Palm Gardens", "حدائق النخيل"), "fanar": ("Al Fanar", "الفنار")}
SIDE = ("side", ("Side dish", "الطبق الجانبي"), True, [("rice", ("Rice", "أرز"), 0), ("fries", ("Fries", "بطاطس مقلية"), 0), ("greens", ("Grilled vegetables", "خضار مشوية"), 300)])
SPICE = ("spice", ("Spice level", "درجة الحرارة"), True, [("mild", ("Mild", "خفيف"), 0), ("medium", ("Medium", "وسط"), 0), ("hot", ("Hot", "حار"), 0)])
EXTRAS = ("extras", ("Extras", "إضافات"), False, [("garlic", ("Garlic sauce", "صلصة الثوم"), 400), ("bread", ("Extra bread, contains gluten", "خبز إضافي، يحتوي على الغلوتين"), 300), ("pickles", ("Pickles", "مخللات"), 300)])
BREAD = ("bread", ("Bread", "الخبز"), True, [("pita", ("Warm pita", "خبز عربي ساخن"), 0), ("saj", ("Saj bread", "خبز صاج"), 200), ("none", ("No bread", "بدون خبز"), 0)])
DISHES = {
    "hummus": ("cold", 2200, ("Hummus", "حمص"), ("Chickpeas, tahini and lemon with a little olive oil.", "حمص مع الطحينة والليمون وقليل من زيت الزيتون."), True, ["sesame", "gluten"], [BREAD]),
    "muhammara": ("cold", 2600, ("Muhammara", "محمّرة"), ("Roasted red pepper and walnuts with pomegranate syrup and breadcrumbs.", "فلفل أحمر مشوي مع الجوز ودبس الرمان والبقسماط."), True, ["nuts", "gluten"], []),
    "fattoush": ("cold", 2800, ("Fattoush", "فتوش"), ("Tomato, cucumber, radish and crisp bread with sumac.", "طماطم وخيار وفجل وخبز مقرمش مع السماق."), True, ["gluten"], [("cheese", ("Extras", "إضافات"), False, [("halloumi", ("Grilled halloumi, contains milk", "حلوم مشوي، يحتوي على الحليب"), 800)])]),
    "lentil-soup": ("hot", 1800, ("Lentil soup", "شوربة عدس"), ("Red lentils, cumin and lemon.", "عدس أحمر مع الكمون والليمون."), True, [], []),
    "freekeh-soup": ("hot", 2000, ("Freekeh soup", "شوربة فريكة"), ("Smoked green wheat in broth with shredded chicken.", "قمح أخضر مدخن في المرق مع قطع الدجاج."), False, ["gluten"], []),
    "falafel": ("hot", 2400, ("Falafel plate", "صحن فلافل"), ("Eight falafel with tahini, tomato and mint.", "ثماني حبات فلافل مع الطحينة والطماطم والنعناع."), True, ["sesame"], []),
    "sambousek": ("hot", 2200, ("Cheese sambousek", "سمبوسك بالجبن"), ("Five small pastries with white cheese and parsley.", "خمس فطائر صغيرة بالجبن الأبيض والبقدونس."), True, ["gluten", "dairy", "egg"], []),
    "shish-tawook": ("grill", 4600, ("Shish tawook", "شيش طاووق"), ("Two skewers of chicken in yoghurt and lemon.", "سيخان من الدجاج المتبل باللبن والليمون."), False, ["dairy"], [SIDE, SPICE, EXTRAS]),
    "lamb-kofta": ("grill", 5200, ("Lamb kofta", "كفتة لحم"), ("Three skewers of minced lamb with parsley and onion.", "ثلاثة أسياخ من لحم الضأن المفروم مع البقدونس والبصل."), False, [], [SIDE, SPICE, EXTRAS]),
    "grilled-halloumi": ("grill", 3800, ("Grilled halloumi", "حلوم مشوي"), ("Halloumi with tomato, olives and thyme.", "جبن حلوم مع الطماطم والزيتون والزعتر."), True, ["dairy"], [SIDE]),
    "musakhan": ("main", 4800, ("Chicken musakhan", "مسخن دجاج"), ("Roast chicken on bread with onion, sumac and pine nuts.", "دجاج محمّر على الخبز مع البصل والسماق والصنوبر."), False, ["gluten", "nuts"], []),
    "okra-stew": ("main", 3600, ("Okra stew", "يخنة بامية"), ("Okra and tomato with coriander, served with rice.", "بامية مع الطماطم والكزبرة تقدم مع الأرز."), True, [], []),
    "sea-bream": ("main", 7200, ("Grilled sea bream", "سمك دنيس مشوي"), ("A whole fish with lemon, garlic and cumin.", "سمكة كاملة مع الليمون والثوم والكمون."), False, ["fish"], [SIDE]),
    "kunafa": ("sweet", 2800, ("Kunafa", "كنافة"), ("Warm cheese pastry with syrup and pistachio.", "معجنات ساخنة بالجبن مع القطر والفستق."), True, ["gluten", "dairy", "nuts"], [("size", ("Size", "الحجم"), True, [("one", ("For one", "لشخص واحد"), 0), ("share", ("To share", "للمشاركة"), 2200)])]),
    "date-pudding": ("sweet", 2400, ("Date pudding", "بودينغ التمر"), ("Soft date cake with warm caramel.", "كعكة تمر طرية مع الكراميل الدافئ."), True, ["gluten", "dairy", "egg"], []),
    "mint-lemonade": ("drink", 1400, ("Mint lemonade", "ليمون بالنعناع"), ("Fresh lemon and mint, blended with ice.", "ليمون طازج ونعناع مع الثلج."), True, [], [("sugar", ("Sugar", "السكر"), True, [("normal", ("Normal", "عادي"), 0), ("less", ("Less", "قليل"), 0), ("no", ("None", "بدون"), 0)])]),
    "ayran": ("drink", 1000, ("Ayran", "عيران"), ("Salted yoghurt drink, very cold.", "لبن مملح بارد جدًا."), True, ["dairy"], []),
}
MONTHS = "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split()
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
MINIMUM, DELIVERY, PASS = 6000, 1000, r"(?=.*[^\W\d_])(?=.*\d).{10,100}"


def picture(slug, n):
    tones = (("#b5532a", "#e9c46a", "#6b8e4e"), ("#8a2f1a", "#f0d9a8", "#c26a2c"), ("#5d7a3a", "#f3e3b8", "#c9472b"), ("#a86b1f", "#f7e7c4", "#7a3b16"))[n % 4]
    bits = "".join(f'<circle cx="{200 + ((n * 31 + i * 47) % 120) - 60}" cy="{112 + ((n * 17 + i * 29) % 80) - 40}" r="{9 + (n + i * 5) % 12}" fill="{tones[i % 3]}"/>' for i in range(9))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 224" width="400" height="224"><rect width="400" height="224" fill="#3a271b"/><ellipse cx="200" cy="118" rx="132" ry="92" fill="#fffaf0"/><ellipse cx="200" cy="114" rx="104" ry="70" fill="{tones[1]}"/>{bits}</svg>'


def unit_price(line):
    dish = DISHES[line["dish"]]
    return dish[1] + sum(p for code, _, _, choices in dish[6] for c, _, p in choices if c in line["opts"].get(code, []))


def seed():
    def order(no, user, name, phone, mode, area, address, items, days, slot, status, pay="cash"):
        lines = [{"dish": d, "opts": o, "qty": n} for d, o, n in items]
        for x in lines:
            x["unit"] = unit_price(x)
            x["total"] = x["unit"] * x["qty"]
        return {"no": f"Q-{no}", "user": user, "name": name, "phone": phone, "mode": mode, "area": area, "address": address, "notes": "", "lines": lines, "sub": sum(x["total"] for x in lines), "fee": DELIVERY if mode == "delivery" else 0,
                "placed": date.today() - timedelta(days), "day": date.today() - timedelta(days), "time": slot, "status": status, "pay": pay}

    salma, faris = ("salma", "Salma Dawoud", "0550001420"), ("faris", "Faris Kanaan", "0550001786")
    return {"users": {"salma": {"name": "Salma Dawoud", "email": "salma@qandeel.example", "phone": "0550001420", "password": "Cumin-2026!", "role": "customer"}, "faris": {"name": "Faris Kanaan", "email": "faris@qandeel.example", "phone": "0550001786", "password": "Sumac-2026!", "role": "customer"},
                      "mona": {"name": "Mona Saleh", "email": "mona@qandeel.example", "phone": "0550001003", "password": "Ladle-2026!", "role": "staff"}},
            "orders": [
                order(2041, *salma, "delivery", "palm", "9 Date Palm Road, door 4", [("shish-tawook", {"side": ["rice"], "spice": ["mild"]}, 2), ("ayran", {}, 2)], 9, "19:00", "done"),
                order(2042, None, "Huda Rahal", "0550001655", "pickup", "", "", [("falafel", {}, 1), ("lentil-soup", {}, 2)], 6, "13:30", "done"),
                order(2043, *faris, "delivery", "harbour", "31 Customs Street, floor 2", [("lamb-kofta", {"side": ["fries"], "spice": ["hot"]}, 1), ("kunafa", {"size": ["share"]}, 1)], 5, "20:30", "done", "card"),
                order(2044, None, "Karim Obeid", "0550001238", "delivery", "fanar", "5 Lighthouse Lane, door 12", [("sea-bream", {"side": ["greens"]}, 1)], 2, "18:00", "cancelled"),
                order(2045, None, "Dina Halabi", "0550001991", "delivery", "old", "77 Mill Street, door 1", [("musakhan", {}, 2), ("fattoush", {"cheese": ["halloumi"]}, 1)], 0, "18:30", "on_way"),
                order(2046, *salma, "delivery", "palm", "9 Date Palm Road, door 4", [("okra-stew", {}, 1), ("hummus", {"bread": ["saj"]}, 1), ("mint-lemonade", {"sugar": ["less"]}, 2)], 0, "19:00", "preparing", "card"),
                order(2047, *faris, "pickup", "", "", [("grilled-halloumi", {"side": ["rice"]}, 1), ("lentil-soup", {}, 1)], 0, "19:30", "received"),
            ], "next": 2048}


def create_app(fixed: bool = False):
    lab = Lab("kitchen", fixed, "qandeel", seed, ICON)
    app = lab.app
    css, js = lab.asset("kitchen.css", "qandeel.css"), lab.asset("kitchen.js", "qandeel.js")
    for i, slug in enumerate(DISHES):
        lab.files[f"dish-{slug}.svg"] = (picture(slug, i), "image/svg+xml")
    meatless = {s for s, d in DISHES.items() if d[4] or (not fixed and s == "freekeh-soup")}

    def words(lang):
        side = 1 if lang == "ar" else 0

        def t(key):
            if key == "slot" and side and not fixed:
                return "checkout.time_slot"
            return (WORDS.get(key) or SECTIONS.get(key) or AREAS.get(key))[side]
        return t, lambda pair: pair[side], (lambda c: f"{c / 100:,.2f} درهم" if side else f"AED {c / 100:,.2f}")

    def speak(request):
        first = request.url.path.split("/")[1]
        return first if first in ("en", "ar") else "en"

    def me(request):
        return lab.db["users"].get(sess(request).get("user"))

    def basket(request, make=False):
        key = "basket" if fixed else "basket_" + speak(request)
        s = sess(request)
        if make:
            return s.setdefault(key, [])
        return s.get(key, [])

    def page(request, title, body, status=200, script=False):
        lang = speak(request)
        t, _, _ = words(lang)
        user, path, other = me(request), request.url.path, "en" if lang == "ar" else "ar"
        rest = path[3:] if path.startswith(f"/{lang}/") else "/"
        swap = f"/{other}{rest}" + (f"?{request.url.query}" if request.url.query and request.method == "GET" else "")
        n = sum(x["qty"] for x in basket(request))
        items = [("menu", t("menu")), ("basket", f'{t("basket")} ({n})'), ("track", t("track")), ("visit", t("visit"))]
        if user:
            items.append(("board", t("board")) if user["role"] == "staff" else ("orders", t("orders")))
        nav = "".join(f'<a href="/{lang}/{u}"{" aria-current=page" if path == f"/{lang}/{u}" else ""}>{x}</a>' for u, x in items)
        end = f'<form method="post" action="/{lang}/signout"><button>{t("signout")}</button></form>' if user else f'<a href="/{lang}/signin">{t("signin")}</a>'
        told = sess(request).pop("told", None)
        code = lang if fixed else "en"
        return HTMLResponse(f'''<!DOCTYPE html>
<html lang="{code}" dir="{"rtl" if lang == "ar" else "ltr"}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} | {t("name")}</title><meta name="description" content="{e(title)}. {t("about")}">
<link rel="icon" href="/favicon.ico" type="image/svg+xml"><link rel="stylesheet" href="{css}">{f'<script src="{js}" defer></script>' if script else ""}</head><body><a class="skip" href="#main">{t("skip")}</a>
<header><div class="in"><a class="name" href="/{lang}/">{t("name")}</a><nav class="main" aria-label="{t("main_nav")}">{nav}</nav><a href="{e(swap)}" lang="{other}" hreflang="{other}">{"English" if other == "en" else "العربية"}</a>{end}</div></header>
<main id="main" class="in" tabindex="-1">{f'<div class="told" role="status"><p>{e(t(told))}</p></div>' if told else ""}{body}</main>
<footer><div class="in"><ul><li><a href="/{lang}/visit">{t("visit")}</a></li><li><a href="/{lang}/privacy">{t("privacy")}</a></li></ul><p>{t("open")} {t("vat")}</p></div></footer></body></html>''', status, headers={"Cache-Control": "no-store"})

    def plain(request, title, text, status):
        t, _, _ = words(speak(request))
        return page(request, t(title), f'<h1>{t(title)}</h1><p>{t(text)}</p><p><a class="cta" href="/{speak(request)}/menu">{t("see_menu")}</a></p>', status)

    def missing(request):
        return plain(request, "lost_title", "lost_text", 404)

    lab.not_found = missing
    lab.crash_page = lambda request, error: plain(request, "oops", "oops_text", 500)

    def tell(request, key):
        sess(request)["told"] = key

    def field(t, name, value="", err=None, kind="text", tip="", more="", required=True, label=None, options=None, note=True):
        ids = " ".join(x for x in (f"{name}-tip" if tip else "", f"{name}-err" if err else "") if x)
        extra = (f' aria-describedby="{ids}"' if ids else "") + (' aria-invalid="true"' if err else "") + (" required" if required else "") + (" " + more if more else "")
        if options is not None:
            box = f'<select id="{name}" name="{name}"{extra}>{options}</select>'
        elif kind == "area":
            box = f'<textarea id="{name}" name="{name}" rows="3"{extra}>{e(value)}</textarea>'
        else:
            box = f'<input id="{name}" name="{name}" type="{kind}" value="{e(value)}"{extra}>'
        return f'<div class="f"><label for="{name}">{label or t(name)}{"" if required or not note else f" ({t('optional')})"}</label>' + (f'<p class="soft" id="{name}-tip">{tip}</p>' if tip else "") + box + (f'<p class="bad" id="{name}-err">{e(err)}</p>' if err else "") + "</div>"

    def wrong(t, errs):
        return f'<div class="told no" role="alert"><p><strong>{t("check")}</strong></p><ul>' + "".join(f'<li><a href="#{k}">{e(v)}</a></li>' for k, v in errs.items()) + "</ul></div>" if errs else ""

    def cards(lang, slugs, level="h3"):
        t, p, money = words(lang)
        return '<ul class="menu">' + "".join(f'''<li class="dish"><img src="/static/dish-{s}.svg" alt="" width="400" height="224"><div><{level}><a href="/{lang}/dish/{s}">{p(DISHES[s][2])}</a></{level}><p>{p(DISHES[s][3])}</p><p><span class="price">{money(DISHES[s][1])}</span> {f'<span class="veg">{t("veg")}</span>' if s in meatless else ""}</p></div></li>''' for s in slugs) + "</ul>"

    @app.get("/")
    def root():
        return go("/en/")

    @app.get("/{lang}/")
    def home(lang: str, request: Request):
        if lang not in ("en", "ar"):
            return missing(request)
        t, p, _ = words(lang)
        return page(request, t("hello"), f'''<h1>{t("hello")}</h1><p>{t("hello2")}</p><p><a class="cta" href="/{lang}/menu">{t("see_menu")}</a></p><h2>{t("loved")}</h2>{cards(lang, ["shish-tawook", "muhammara", "kunafa"])}
<h2>{t("sections")}</h2><ul class="links">{"".join(f'<li><a href="/{lang}/menu?section={k}">{p(v)}</a></li>' for k, v in SECTIONS.items())}</ul><h2>{t("how")}</h2><ol><li>{t("how1")}</li><li>{t("how2")}</li><li>{t("how3")}</li></ol>''')

    def language(fn):
        """Register nothing for unknown languages: every page lives under /en/ or /ar/."""
        import functools
        import inspect

        @functools.wraps(fn)
        async def inner(**kw):
            if kw["lang"] not in ("en", "ar"):
                return missing(kw["request"])
            out = fn(**kw)
            return await out if inspect.isawaitable(out) else out
        return inner

    @app.get("/{lang}/menu")
    @language
    def menu(lang: str, request: Request):
        t, p, _ = words(lang)
        q = {k: request.query_params.get(k, "").strip()[:60] for k in ("q", "section", "diet")}
        found = [s for s, d in DISHES.items() if (not q["section"] or d[0] == q["section"]) and (q["diet"] != "veg" or s in meatless) and q["q"].lower() in f"{d[2]} {d[3]}".lower()]
        keep = lambda **new: f'/{lang}/menu' + (f"?{e(x)}" if (x := urlencode({k: v for k, v in {**q, **new}.items() if v})) else "")  # noqa: E731
        tabs = "".join(f'<li><a href="{keep(section=k)}"{" aria-current=true" if q["section"] == k else ""}>{x}</a></li>' for k, x in [("", t("all"))] + [(k, p(v)) for k, v in SECTIONS.items()])
        veg = f'<li><a href="{keep(diet="" if q["diet"] == "veg" else "veg")}"{" aria-current=true" if q["diet"] == "veg" else ""}>{t("veg_only")}</a></li>'
        hidden = "".join(f'<input type="hidden" name="{k}" value="{e(q[k])}">' for k in ("section", "diet") if q[k])
        body = "".join(f"<h2>{p(v)}</h2>{cards(lang, part)}" for k, v in SECTIONS.items() if (part := [s for s in found if DISHES[s][0] == k]))
        return page(request, t("menu"), f'''<h1>{t("menu")}</h1><form method="get" role="search" class="find">{field(t, "q", q["q"], label=t("search"), required=False, note=False)}<div class="f">{hidden}<button class="cta">{t("find")}</button></div></form><ul class="links">{tabs}</ul><ul class="links">{veg}</ul>{body or f'<p role="status">{t("none_found")}</p>'}''')

    def dish_page(request, lang, slug, chosen=None, qty="1", errs=None):
        t, p, money = words(lang)
        section, price, name, about, _, allergens, groups = DISHES[slug]
        chosen, errs, boxes = chosen or {}, errs or {}, ""
        for code, title, must, choices in groups:
            rows = "".join(f'''<label class="pick"><input type="{"radio" if must else "checkbox"}" name="{code}" value="{c}" data-price="{x}"{" checked" if c in chosen.get(code, []) else ""}{" required" if must and fixed else ""}>{p(n)}{f"<span>+{money(x)}</span>" if x else ""}</label>''' for c, n, x in choices)
            boxes += f'<fieldset id="{code}"><legend>{p(title)} ({t("required" if must else "optional")})</legend>{f"<p class=bad>{e(errs[code])}</p>" if code in errs else ""}{rows}</fieldset>'
        listed = [] if lang == "ar" and slug == "muhammara" and not fixed else allergens
        contains = f'{t("contains")} ' + t("comma").join(p(ALLERGENS[a]) for a in listed) + "." if listed else t("no_allergens")
        return page(request, p(name), f'''<p><a href="/{lang}/menu?section={section}">{p(SECTIONS[section])}</a></p>{wrong(t, errs)}<div class="two"><div><h1>{p(name)}</h1><p>{p(about)}</p><p><span class="price">{money(price)}</span> {f'<span class="veg">{t("veg")}</span>' if slug in meatless else ""}</p><h2>{t("allergens")}</h2><p>{contains}</p>
<form method="post" data-base="{price}" data-money="{money(0)}">{boxes}{field(t, "qty", qty, errs.get("qty"), "number", more='min="1" max="20" inputmode="numeric"')}<p>{t("total")}: <output id="sum" class="price">{money(price)}</output></p><button class="cta">{t("add")}</button> <a class="cta quiet" href="/{lang}/menu">{t("back_menu")}</a></form></div>
<img src="/static/dish-{slug}.svg" alt="{e(p(name))}" width="400" height="224"></div>''', script=True)

    @app.get("/{lang}/dish/{slug}")
    @language
    def dish(lang: str, slug: str, request: Request):
        return dish_page(request, lang, slug) if slug in DISHES else missing(request)

    def whole(text, low, high):
        text = (text or "").translate(DIGITS)
        return int(text) if re.fullmatch(r"\d{1,4}", text, re.A) and low <= int(text) <= high else None

    @app.post("/{lang}/dish/{slug}")
    @language
    async def add(lang: str, slug: str, request: Request):
        if slug not in DISHES:
            return missing(request)
        t, p, _ = words(lang)
        form, opts, errs = await request.form(), {}, {}
        for code, title, must, choices in DISHES[slug][6]:
            got = [c for c, _, _ in choices if c in form.getlist(code)]
            if must:
                got = got[:1]
                if not got and fixed:
                    errs[code] = f'{t("pick_err")} {p(title)}'
            if got:
                opts[code] = got
        qty = whole(str(form.get("qty", "")).strip(), 1, 20)
        if not qty:
            errs["qty"] = t("qty_err")
        if errs:
            return dish_page(request, lang, slug, opts, str(form.get("qty", "1"))[:6], errs)
        lines = basket(request, True)
        same = next((x for x in lines if x["dish"] == slug and x["opts"] == opts), None)
        if same:
            same["qty"] = min(20, same["qty"] + qty)
        else:
            lines.append({"id": max((x["id"] for x in lines), default=0) + 1, "dish": slug, "opts": opts, "qty": qty})
        tell(request, "added")
        return go(f"/{lang}/basket")

    def line_total(x):
        unit = unit_price(x)
        if fixed:
            return unit * x["qty"]
        base = DISHES[x["dish"]][1]
        return base * x["qty"] + unit - base

    def told_choices(p, x):
        return [p(n) for code, _, _, choices in DISHES[x["dish"]][6] for c, n, _ in choices if c in x["opts"].get(code, [])]

    def bill(t, money, sub, fee):
        if fee is None:
            return f'<dl class="bill"><dt class="t">{t("sub")}</dt><dd class="t">{money(sub)}</dd></dl><p class="soft">{t("fee_tip").format(money(DELIVERY))}</p>'
        return f'<dl class="bill"><dt>{t("sub")}</dt><dd>{money(sub)}</dd><dt>{t("fee")}</dt><dd>{money(fee)}</dd><dt class="t">{t("total")}</dt><dd class="t">{money(sub + fee)}</dd></dl>'

    def subtotal(request):
        return sum(line_total(x) for x in basket(request))

    @app.get("/{lang}/basket")
    @language
    def show_basket(lang: str, request: Request):
        t, p, money = words(lang)
        lines = basket(request)
        if not lines:
            return page(request, t("basket"), f'<h1>{t("basket")}</h1><p>{t("empty")}</p><p><a class="cta" href="/{lang}/menu">{t("see_menu")}</a></p>')
        comma = t("comma")
        rows = ""
        for x in lines:
            name = p(DISHES[x["dish"]][2])
            picks = comma.join(told_choices(p, x))
            full = e(f"{name} ({picks})" if picks else name)
            rows += f'''<tr><td><a href="/{lang}/dish/{x["dish"]}">{name}</a>{f'<br><span class="soft">{picks}</span>' if picks else ""}</td><td class="n">{money(unit_price(x))}</td><td><form method="post" action="/{lang}/basket/{x["id"]}"><input type="number" name="qty" min="1" max="20" value="{x["qty"]}" required aria-label="{t("qty")}: {full}"><button class="small" aria-label="{t("update")}: {full}">{t("update")}</button></form></td>
<td class="n">{money(line_total(x))}</td><td><form method="post" action="/{lang}/basket/{x["id"]}/remove"><button class="small" aria-label="{t("remove")}: {full}">{t("remove")}</button></form></td></tr>'''
        return page(request, t("basket"), f'''<h1>{t("basket")}</h1><div class="sheet wide" tabindex="0" role="region" aria-label="{t("basket")}"><table><thead><tr><th scope="col">{t("dish")}</th><th scope="col" class="n">{t("each")}</th><th scope="col">{t("qty")}</th><th scope="col" class="n">{t("total")}</th><th scope="col">{t("action")}</th></tr></thead><tbody>{rows}</tbody></table></div>
<div class="sheet">{bill(t, money, subtotal(request), None)}<p class="soft">{t("min").format(money(MINIMUM))}</p><a class="cta" href="/{lang}/checkout">{t("to_checkout")}</a> <a class="cta quiet" href="/{lang}/menu">{t("back_menu")}</a></div>''')

    @app.post("/{lang}/basket/{id}")
    @language
    async def set_qty(lang: str, id: str, request: Request):
        line, qty = next((x for x in basket(request) if str(x["id"]) == id), None), whole((await fields(request)).get("qty"), 1, 20)
        if line:
            if qty:
                line["qty"] = qty
            tell(request, "updated" if qty else "qty_err")
        return go(f"/{lang}/basket")

    @app.post("/{lang}/basket/{id}/remove")
    @language
    async def remove(lang: str, id: str, request: Request):
        lines = basket(request)
        line = next((x for x in lines if str(x["id"]) == id), None)
        if line:
            lines[:] = [x for x in lines if (x is not line if fixed else x["dish"] != line["dish"])]
            tell(request, "updated")
        return go(f"/{lang}/basket")

    def slots():
        now, found = datetime.now(), {}
        for d in (0, 1):
            for half in range(25, 46 if fixed else 48):
                at = datetime.combine(date.today() + timedelta(d), datetime.min.time()) + timedelta(minutes=30 * half)
                if at > now + timedelta(minutes=45):
                    found.setdefault(d, []).append((f"{d}-{at:%H%M}", f"{at:%H:%M}"))
        return found

    def steps(t, n):
        return '<ol class="road">' + "".join(f'<li class="{"now done" if i == n else "done" if i < n else ""}"{" aria-current=step" if i == n else ""}>{t(k)}</li>' for i, k in enumerate(("basket", "checkout", "pay"))) + "</ol>"

    def checkout_page(request, lang, v, errs=None):
        t, p, money = words(lang)
        errs = errs or {}
        mode = v.get("mode") or "delivery"
        modes = "".join(f'<label class="pick"><input type="radio" name="mode" value="{m}"{" checked" if m == mode else ""}>{t(m)}{f"<span>+{money(DELIVERY)}</span>" if m == "delivery" else ""}</label>' for m in ("delivery", "pickup"))
        areas = f'<option value="">{t("choose")}</option>' + "".join(f'<option value="{k}"{" selected" if v.get("area") == k else ""}>{p(n)}</option>' for k, n in AREAS.items())
        times = f'<option value="">{t("choose")}</option>' + "".join(f'<optgroup label="{t("tomorrow" if d else "today")}">' + "".join(f'<option value="{k}"{" selected" if v.get("slot") == k else ""}>{n}</option>' for k, n in opts) + "</optgroup>" for d, opts in slots().items())
        return page(request, t("checkout"), f'''<h1>{t("checkout")}</h1>{steps(t, 1)}{wrong(t, errs)}<div class="two"><form method="post" class="sheet"><fieldset id="mode"><legend>{t("mode")}</legend>{f"<p class=bad>{e(errs['mode'])}</p>" if "mode" in errs else ""}{modes}</fieldset>
{field(t, "full_name", v.get("full_name", ""), errs.get("full_name"), more='autocomplete="name" maxlength="80"')}{field(t, "phone", v.get("phone", ""), errs.get("phone"), "tel", t("phone_tip"), 'autocomplete="tel" dir="ltr" maxlength="16"')}
<div id="address">{field(t, "area", options=areas, err=errs.get("area"), more="data-need", required=mode == "delivery")}{field(t, "street", v.get("street", ""), errs.get("street"), label=t("address"), more='data-need autocomplete="street-address" maxlength="120"', required=mode == "delivery")}</div>
{field(t, "slot", options=times, err=errs.get("slot"))}{field(t, "notes", v.get("notes", ""), errs.get("notes"), "area", more='maxlength="200"', required=False)}<button class="cta">{t("to_pay")}</button> <a class="cta quiet" href="/{lang}/basket">{t("back")}</a></form>
<div class="sheet"><h2>{t("your_order")}</h2>{bill(t, money, subtotal(request), None)}<p class="soft">{t("min").format(money(MINIMUM))}</p></div></div>''', script=True)

    @app.get("/{lang}/checkout")
    @language
    def checkout(lang: str, request: Request):
        if not basket(request):
            return go(f"/{lang}/basket")
        user = me(request)
        return checkout_page(request, lang, sess(request).get("checkout") or ({"full_name": user["name"], "phone": user["phone"]} if user else {}))

    def phone_of(raw):
        """The number as ten digits, or None."""
        text = re.sub(r"[\s-]", "", raw or "")
        if fixed:
            text = text.translate(DIGITS)
        if len(text) != 10 or not text.isdigit() or text[:2].translate(DIGITS) != "05":
            return None
        return text.encode("ascii").decode()

    @app.post("/{lang}/checkout")
    @language
    async def checkout_sent(lang: str, request: Request):
        if not basket(request):
            return go(f"/{lang}/basket")
        t, _, money = words(lang)
        v, errs = await fields(request), {}
        if v.get("mode") not in ("delivery", "pickup"):
            errs["mode"] = t("mode_err")
        elif fixed and v["mode"] == "delivery" and subtotal(request) < MINIMUM:
            errs["mode"] = t("min_err").format(money(MINIMUM))
        if not 2 <= len(v.get("full_name", "")) <= 80:
            errs["full_name"] = t("name_err")
        phone = phone_of(v.get("phone"))
        if not phone:
            errs["phone"] = t("phone_err")
        if v.get("mode") == "delivery":
            if v.get("area") not in AREAS:
                errs["area"] = t("area_err")
            if not 5 <= len(v.get("street", "")) <= 120:
                errs["street"] = t("address_err")
        if v.get("slot") not in [k for opts in slots().values() for k, _ in opts]:
            errs["slot"] = t("slot_err")
        if len(v.get("notes", "")) > 200:
            errs["notes"] = t("notes_err")
        if errs:
            return checkout_page(request, lang, v, errs)
        sess(request)["checkout"] = {**{k: v.get(k, "") for k in ("mode", "full_name", "area", "street", "slot", "notes")}, "phone": phone, "set": date.today().isoformat()}
        return go(f"/{lang}/checkout/pay")

    def ordered(t, p, money, lines):
        return '<ul>' + "".join(f'<li>{x["qty"]} × {p(DISHES[x["dish"]][2])}{f" ({c})" if (c := t("comma").join(told_choices(p, x))) else ""}: {money(x["total"])}</li>' for x in lines) + "</ul>"

    def priced(request):
        return [{**x, "unit": unit_price(x), "total": line_total(x)} for x in basket(request)]

    def person(t, p, o):
        place = f'<dt>{t("address")}</dt><dd><bdi>{e(o["address"])}</bdi>{t("comma")}{p(AREAS[o["area"]])}</dd>' if o["mode"] == "delivery" else ""
        return f'<dl><dt>{t("full_name")}</dt><dd><bdi>{e(o["name"])}</bdi></dd><dt>{t("phone")}</dt><dd><bdi dir="ltr">{e(o["phone"])}</bdi></dd>{place}<dt>{t("when")}</dt><dd>{o["when"]}</dd>' + (f'<dt>{t("notes")}</dt><dd><bdi>{e(o["notes"])}</bdi></dd>' if o["notes"] else "") + "</dl>"

    def day(lang, d):
        return f"{d.day} {MONTHS[d.month - 1]} {d.year}" if lang == "ar" else f"{d.day} {d:%B %Y}"

    def pay_page(request, lang, v, errs=None):
        t, p, money = words(lang)
        errs, c, lines = errs or {}, sess(request)["checkout"], priced(request)
        d, clock = c["slot"].split("-")
        who = {"name": c["full_name"], "phone": c["phone"], "mode": c["mode"], "area": c["area"], "address": c["street"], "notes": c["notes"], "when": f'{t("tomorrow" if d == "1" else "today")}{t("comma")}{clock[:2]}:{clock[2:]}'}
        ways = "".join(f'<label class="pick"><input type="radio" name="pay" value="{k}" required{" checked" if v.get("pay") == k else ""}>{t(k)}</label>' for k in ("cash", "card"))
        return page(request, t("pay"), f'''<h1>{t("pay")}</h1>{steps(t, 2)}{wrong(t, errs)}<div class="two"><form method="post" class="sheet"><fieldset id="pay"><legend>{t("pay_how")}</legend>{f"<p class=bad>{e(errs['pay'])}</p>" if "pay" in errs else ""}{ways}</fieldset><div class="told mild"><p>{t("sandbox")}</p></div>
{field(t, "card_no", v.get("card_no", ""), errs.get("card_no"), more='dir="ltr" inputmode="numeric" autocomplete="cc-number" maxlength="23"', required=False, note=False)}<button class="cta">{t("place")}</button> <a class="cta quiet" href="/{lang}/checkout">{t("back")}</a></form>
<div class="sheet"><h2>{t("your_order")}</h2>{ordered(t, p, money, lines)}{bill(t, money, subtotal(request), DELIVERY if c["mode"] == "delivery" else 0)}<h2>{t("details")}</h2>{person(t, p, who)}<p><a href="/{lang}/checkout">{t("change")}</a></p></div></div>''')

    def ready_to_pay(request, lang):
        c = sess(request).get("checkout")
        if not basket(request):
            return go(f"/{lang}/basket")
        if not c:
            return go(f"/{lang}/checkout")
        if c["set"] != date.today().isoformat() or c["slot"] not in [k for opts in slots().values() for k, _ in opts]:
            c["slot"] = ""
            tell(request, "expired")
            return go(f"/{lang}/checkout")
        if fixed and c["mode"] == "delivery" and subtotal(request) < MINIMUM:
            return go(f"/{lang}/checkout")

    @app.get("/{lang}/checkout/pay")
    @language
    def pay(lang: str, request: Request):
        return ready_to_pay(request, lang) or pay_page(request, lang, {})

    @app.post("/{lang}/checkout/pay")
    @language
    async def place(lang: str, request: Request):
        mine = sess(request).get("mine")
        if not basket(request) and mine:
            return go(f"/{lang}/order/{mine[-1]}")
        stop = ready_to_pay(request, lang)
        if stop:
            return stop
        t, _, _ = words(lang)
        v, errs = await fields(request), {}
        if v.get("pay") not in ("cash", "card"):
            errs["pay"] = t("pay_err")
        elif v["pay"] == "card" and re.sub(r"[ -]", "", v.get("card_no", "")).translate(DIGITS) != "4242424242424242":
            errs["card_no"] = t("card_err")
        if errs:
            return pay_page(request, lang, v, errs)
        s, c, no = sess(request), sess(request)["checkout"], f'Q-{lab.db["next"]}'
        d, clock = c["slot"].split("-")
        home = c["mode"] == "delivery"
        lab.db["next"] += 1
        lab.db["orders"].append({"no": no, "user": s.get("user"), "name": c["full_name"], "phone": c["phone"], "mode": c["mode"], "area": c["area"] if home else "", "address": c["street"] if home else "", "notes": c["notes"], "lines": priced(request), "sub": subtotal(request),
                                 "fee": DELIVERY if home else 0, "placed": date.today(), "day": date.today() + timedelta(int(d)), "time": f"{clock[:2]}:{clock[2:]}", "status": "received", "pay": v["pay"]})
        s.setdefault("mine", []).append(no)
        basket(request).clear()
        s.pop("checkout")
        tell(request, "thanks")
        return go(f"/{lang}/order/{no}")

    def path_of(o):
        return ("received", "preparing", "on_way" if o["mode"] == "delivery" else "ready", "done")

    def order_of(no):
        return next((o for o in lab.db["orders"] if o["no"] == no), None)

    def may_see(request, o):
        user = me(request)
        return bool(o and (o["no"] in sess(request).get("mine", []) or (user and (user["role"] == "staff" or o["user"] == sess(request)["user"]))))

    @app.get("/{lang}/order/{no}")
    @language
    def order(lang: str, no: str, request: Request):
        o = order_of(no)
        if not may_see(request, o):
            return missing(request) if me(request) else go(f"/{lang}/track")
        t, p, money = words(lang)
        road = path_of(o)
        at = road.index(o["status"]) if o["status"] in road else -1
        track = f'<div class="told no"><p>{t("cancelled")}</p></div>' if at < 0 else f'<ol class="road" aria-label="{t("status")}">' + "".join(f'<li class="{"done" if i <= at else ""}{" now" if i == at else ""}"{" aria-current=step" if i == at else ""}>{t(k)}</li>' for i, k in enumerate(road)) + "</ol>"
        act = f'<p class="soft">{t("cancel_tip")}</p><form method="post" action="/{lang}/order/{no}/cancel"><button class="small">{t("cancel")}</button></form>' if o["status"] == "received" else ""
        more = f'<p><a class="cta quiet" href="/{lang}/order/{no}">{t("refresh")}</a></p>' if 0 <= at < 3 else ""
        return page(request, f'{t("order")} {no}', f'''<h1>{t("order")} <bdi dir="ltr">{no}</bdi></h1>{track}{more}<div class="two"><div class="sheet"><h2>{t("your_order")}</h2>{ordered(t, p, money, o["lines"])}{bill(t, money, o["sub"], o["fee"])}<p>{t("paid_by")}: {t(o["pay"])}</p>{act}</div>
<div class="sheet"><h2>{t(o["mode"])}</h2>{person(t, p, {**o, "when": f"{day(lang, o['day'])}{t('comma')}{o['time']}"})}<p class="soft">{t("placed")} {day(lang, o["placed"])}</p></div></div>''')

    @app.post("/{lang}/order/{no}/cancel")
    @language
    async def cancel(lang: str, no: str, request: Request):
        o = order_of(no)
        if not may_see(request, o):
            return missing(request)
        if o["status"] == "received":
            o["status"] = "cancelled"
            tell(request, "was_cancelled")
        else:
            tell(request, "no_cancel")
        return go(f"/{lang}/order/{no}")

    def track_page(request, lang, v, err=None):
        t, _, _ = words(lang)
        return page(request, t("track"), f'''<h1>{t("track")}</h1><p>{t("track_tip")}</p>{f'<div class="told no" role="alert"><p>{t(err)}</p></div>' if err else ""}<form method="post" class="sheet">{field(t, "order_no", v.get("order_no", ""), tip=t("order_eg"), more='dir="ltr" maxlength="10" autocomplete="off"')}
{field(t, "phone", v.get("phone", ""), kind="tel", tip=t("phone_tip"), more='dir="ltr" autocomplete="tel" maxlength="16"')}<button class="cta">{t("show")}</button></form>''')

    @app.get("/{lang}/track")
    @language
    def track(lang: str, request: Request):
        return track_page(request, lang, {})

    @app.post("/{lang}/track")
    @language
    async def tracked(lang: str, request: Request):
        v = await fields(request)
        o = order_of(v.get("order_no", "").upper().translate(DIGITS))
        phone = re.sub(r"[\s-]", "", v.get("phone", "")).translate(DIGITS)
        if not o or not phone or (fixed and phone != o["phone"]):
            return track_page(request, lang, v, "track_err")
        mine = sess(request).setdefault("mine", [])
        if o["no"] not in mine:
            mine.insert(0, o["no"])
        return go(f'/{lang}/order/{o["no"]}')

    def need(request, lang, role):
        user = me(request)
        if not user:
            return go(f"/{lang}/signin?" + urlencode({"next": request.url.path}))
        if role == "staff" and user["role"] != role:
            return plain(request, "no_access", "no_access_text", 403)

    @app.get("/{lang}/orders")
    @language
    def orders(lang: str, request: Request):
        stop = need(request, lang, "customer")
        if stop:
            return stop
        t, _, money = words(lang)
        rows = "".join(f'<tr><td><a href="/{lang}/order/{o["no"]}"><bdi dir="ltr">{o["no"]}</bdi></a></td><td>{day(lang, o["placed"])}</td><td>{t(o["status"])}</td><td class="n">{money(o["sub"] + o["fee"])}</td></tr>' for o in reversed(lab.db["orders"]) if o["user"] == sess(request)["user"])
        table = f'<div class="sheet wide" tabindex="0" role="region" aria-label="{t("orders")}"><table><thead><tr><th scope="col">{t("order")}</th><th scope="col">{t("placed")}</th><th scope="col">{t("status")}</th><th scope="col" class="n">{t("total")}</th></tr></thead><tbody>{rows}</tbody></table></div>'
        return page(request, t("orders"), f'<h1>{t("orders")}</h1>{table if rows else f"<p>{t("no_orders")}</p>"}<p><a class="cta" href="/{lang}/menu">{t("see_menu")}</a></p>')

    @app.get("/{lang}/board")
    @language
    def board(lang: str, request: Request):
        stop = need(request, lang, "staff")
        if stop:
            return stop
        t, p, money = words(lang)
        rows = ""
        for o in lab.db["orders"]:
            if o["status"] in ("done", "cancelled"):
                continue
            nxt = t(path_of(o)[path_of(o).index(o["status"]) + 1])
            rows += f'<tr><td><a href="/{lang}/order/{o["no"]}"><bdi dir="ltr">{o["no"]}</bdi></a></td><td><bdi>{e(o["name"])}</bdi></td><td>{t(o["mode"])}{t("comma")}{day(lang, o["day"])}{t("comma")}{o["time"]}</td><td>{ordered(t, p, money, o["lines"])}</td><td>{t(o["status"])}</td><td><form method="post" action="/{lang}/board/{o["no"]}"><button class="small" aria-label="{t("mark")} {nxt}, {o["no"]}">{nxt}</button></form></td></tr>'
        table = f'<div class="sheet wide" tabindex="0" role="region" aria-label="{t("board")}"><table><thead><tr><th scope="col">{t("order")}</th><th scope="col">{t("customer")}</th><th scope="col">{t("when")}</th><th scope="col">{t("sub")}</th><th scope="col">{t("status")}</th><th scope="col">{t("next")}</th></tr></thead><tbody>{rows}</tbody></table></div>'
        return page(request, t("board"), f'<h1>{t("board")}</h1>{table if rows else f"<p>{t("no_open")}</p>"}')

    @app.post("/{lang}/board/{no}")
    @language
    async def advance(lang: str, no: str, request: Request):
        stop, o = need(request, lang, "staff"), order_of(no)
        if stop or not o:
            return stop or missing(request)
        if o["status"] in path_of(o)[:3]:
            o["status"] = path_of(o)[path_of(o).index(o["status"]) + 1]
            tell(request, "moved")
        return go(f"/{lang}/board")

    @app.get("/{lang}/visit")
    @language
    def visit(lang: str, request: Request):
        t, p, money = words(lang)
        return page(request, t("visit"), f'''<h1>{t("visit")}</h1><h2>{t("where")}</h2><p>{t("where_text")}</p><p>{t("call")}</p><h2>{t("hours")}</h2><p>{t("open")}</p><p>{t("slots_text")}</p><h2>{t("deliver")}</h2><ul>{"".join(f"<li>{p(a)}</li>" for a in AREAS.values())}</ul><p>{t("min").format(money(MINIMUM))}</p><h2>{t("allergens")}</h2><p>{t("allergy_text")}</p>''')

    @app.get("/{lang}/privacy")
    @language
    def privacy(lang: str, request: Request):
        t, _, _ = words(lang)
        return page(request, t("privacy"), f'<h1>{t("privacy")}</h1><p>{t("privacy1")}</p><p>{t("privacy2")}</p>')

    def signin_page(request, lang, v, err=None):
        t, _, _ = words(lang)
        return page(request, t("signin"), f'''<h1>{t("signin")}</h1>{f'<div class="told no" role="alert"><p>{t(err)}</p></div>' if err else ""}<form method="post" action="/{lang}/signin" class="sheet"><input type="hidden" name="next" value="{e(local_path(v.get("next"), ""))}">{field(t, "email", v.get("email", ""), kind="email", more='dir="ltr" autocomplete="username"')}
{field(t, "password", kind="password", more='dir="ltr" autocomplete="current-password"')}<button class="cta">{t("signin")}</button></form><p>{t("new_here")} <a href="/{lang}/register">{t("register")}</a></p><p>{t("lost")}</p>''')

    @app.get("/{lang}/signin")
    @language
    def signin(lang: str, request: Request):
        return go(f"/{lang}/") if me(request) else signin_page(request, lang, {"next": request.query_params.get("next", "")})

    def enter(request, key):
        sess(request).update(user=key, _rotate=True)

    @app.post("/{lang}/signin")
    @language
    async def signed(lang: str, request: Request):
        v = await fields(request)
        for k, u in lab.db["users"].items():
            if u["email"] == v.get("email", "").lower() and u["password"] == v.get("password"):
                enter(request, k)
                return go(local_path(v.get("next"), f'/{lang}/{"board" if u["role"] == "staff" else "orders"}'))
        return signin_page(request, lang, v, "signin_err")

    @app.post("/{lang}/signout")
    @language
    async def signout(lang: str, request: Request):
        sess(request).clear()
        return go(f"/{lang}/")

    def register_page(request, lang, v, errs=None):
        t, _, _ = words(lang)
        errs = errs or {}
        return page(request, t("register"), f'''<h1>{t("register")}</h1>{wrong(t, errs)}<form method="post" class="sheet">{field(t, "full_name", v.get("full_name", ""), errs.get("full_name"), more='autocomplete="name" maxlength="80"')}{field(t, "email", v.get("email", ""), errs.get("email"), "email", more='dir="ltr" autocomplete="email" maxlength="120"')}
{field(t, "phone", v.get("phone", ""), errs.get("phone"), "tel", t("phone_tip"), 'dir="ltr" autocomplete="tel" maxlength="16"')}{field(t, "password", "", errs.get("password"), "password", t("pass_tip"), 'dir="ltr" autocomplete="new-password" minlength="10" maxlength="100"')}<button class="cta">{t("register")}</button></form>''')

    @app.get("/{lang}/register")
    @language
    def register(lang: str, request: Request):
        return go(f"/{lang}/") if me(request) else register_page(request, lang, {})

    @app.post("/{lang}/register")
    @language
    async def registered(lang: str, request: Request):
        t, _, _ = words(lang)
        v, errs = await fields(request), {}
        phone = re.sub(r"[\s-]", "", v.get("phone", "")).translate(DIGITS)
        if not 2 <= len(v.get("full_name", "")) <= 80:
            errs["full_name"] = t("name_err")
        if not valid_email(v.get("email", "")):
            errs["email"] = t("email_err")
        elif any(u["email"] == v["email"].lower() for u in lab.db["users"].values()):
            errs["email"] = t("email_used")
        if not re.fullmatch(r"05\d{8}", phone, re.A):
            errs["phone"] = t("phone_err")
        if not re.fullmatch(PASS, v.get("password", "")):
            errs["password"] = t("pass_err")
        if errs:
            return register_page(request, lang, v, errs)
        key = f'u{len(lab.db["users"]) + 1}'
        lab.db["users"][key] = {"name": v["full_name"], "email": v["email"].lower(), "phone": phone, "password": v["password"], "role": "customer"}
        enter(request, key)
        tell(request, "welcome")
        return go(f"/{lang}/")

    return app
