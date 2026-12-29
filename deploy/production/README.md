# تشغيل IronEye للجمهور

**الحالة: مجهّز وغير منشور.** الـ image اتبنت واتجربت على جهاز التطوير بس (النتايج في `PROJECT_STATUS.md`)، ولسه ما اتجربتش على سيرفر حقيقي.

## اللي محتاجه منك
1. **سيرفر** Linux عليه Docker، و**دومين** متوجّه له.
2. **خدمة إيميل** (SMTP) لرسائل تأكيد الحساب والتنبيهات.
3. **محامي** يراجع `/terms` و`/privacy` و`/refunds`. فيها أماكن بين [قوسين] لازم تتكمل في `web/components/LegalPage.tsx`.
4. **اسم IronEye**: التأكد إنه متاح كعلامة تجارية.
5. **الدفع الحقيقي**: الكود بيرفض أي مفتاح Stripe حقيقي عن قصد، ومحتاج شغل وقرار منك قبل ما يتفتح.

## التشغيل
```
cp deploy/production/.env.example deploy/production/.env    # واملاه
docker compose --env-file deploy/production/.env -f deploy/production/compose.yaml up -d --build
```
**لو السيرفر عليه مشاريع تانية** استخدم `compose.shared.yaml` بدل `compose.yaml`: مش بيفتح أي منفذ للعامة، وله حد أقصى للذاكرة والمعالج، وسيرفر الويب الموجود عندك يحوّل الدومين على `127.0.0.1:3000`. ولو الذاكرة قليلة الفحص الجديد يستنى دوره.

الخدمة بترفض تبدأ لو فيه إعداد مش آمن، وبتكتب اسمه في `docker compose logs app`.

## قبل ما تفتح التسجيل (`SITEVERIQ_ALLOW_SIGNUP=true`)
- [ ] CI ناجح على GitHub (Linux)
- [ ] رسالة تأكيد حقيقية وصلت لإيميل خارجي
- [ ] إثبات ملكية دومين حقيقي وفحص كامل له
- [ ] رجّعت نسخة احتياطية في مجلد فاضي واشتغلت
- [ ] مراقبة خارجية على `/api/health` ومساحة القرص (صور الفحوص القديمة بتتمسح بعد `SITEVERIQ_ARTIFACT_DAYS` يوم)
- [ ] الصفحات القانونية معتمدة و`LEGAL_APPROVED` متسجل
- [ ] الأسعار متراجعة: الموجودة مقترحة ومش معتمدة

## النسخ الاحتياطي
نسخة كل يوم في volume اسمه `backups`، وآخر 14 نسخة بس بيفضلوا. **انقلهم بره السيرفر مشفّرين**، فيهم بيانات العملاء.
```
docker compose --env-file deploy/production/.env -f deploy/production/compose.yaml exec app python -m siteveriq.backup create /backups
docker compose --env-file deploy/production/.env -f deploy/production/compose.yaml exec app python -m siteveriq.backup restore /backups/FILE.tar.gz /tmp/check
```
