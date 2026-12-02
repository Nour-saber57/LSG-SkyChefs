"""User-facing backend messages.

Arabic is the primary language. Messages are looked up by key so English
(or another language) can be added later by filling a second catalog;
missing keys fall back to Arabic. Source code, API fields and logs stay
in English.
"""

DEFAULT_LOCALE = "ar"

MESSAGES: dict[str, dict[str, str]] = {
    "ar": {
        # Generic
        "sign_in_required": "يرجى تسجيل الدخول.",
        "admin_required": "هذه الصفحة متاحة لمسؤولي الموارد البشرية فقط.",
        "employee_required": "هذه الخدمة متاحة للموظفين فقط.",
        "csrf_invalid": "انتهت صلاحية الصفحة. يرجى إعادة تحميلها والمحاولة مرة أخرى.",
        "origin_not_allowed": "تم رفض الطلب لأسباب أمنية.",
        "server_error": "حدث خطأ غير متوقع. يرجى المحاولة مرة أخرى بعد قليل.",
        "not_found": "العنصر المطلوب غير موجود.",
        "permission_denied": "ليست لديك صلاحية للوصول إلى هذا القسم.",
        "permission_self": "لا يمكنك تعديل صلاحياتك بنفسك. يرجى التواصل مع مسؤول آخر.",
        "permission_unknown": "صلاحية غير معروفة.",
        "template_placeholder": "يمكن استخدام {reference} فقط داخل نص الرسالة.",
        "password_change_required": "يجب تغيير كلمة المرور قبل المتابعة.",
        # Validation (Pydantic error types)
        "v.missing": "هذا الحقل مطلوب.",
        "v.too_short": "هذا الحقل مطلوب.",
        "v.too_long": "النص أطول من الحد المسموح ({max} حرفًا).",
        "v.date": "يرجى إدخال تاريخ صحيح.",
        "v.datetime": "يرجى إدخال تاريخ ووقت صحيحين.",
        "v.number": "يرجى إدخال رقم صحيح.",
        "v.choice": "يرجى اختيار قيمة صحيحة.",
        "v.extra": "تم إرسال حقل غير مسموح به.",
        "v.email": "يرجى إدخال بريد إلكتروني صحيح.",
        "v.invalid": "القيمة المدخلة غير صحيحة.",
        # Authentication
        "login_failed": "تعذر تسجيل الدخول. تحقق من رقم الموظف أو البريد الإلكتروني وكلمة المرور.",
        "login_rate_limited": "محاولات تسجيل دخول كثيرة. يرجى الانتظار بضع دقائق ثم المحاولة مرة أخرى.",
        "password_wrong": "كلمة المرور الحالية غير صحيحة.",
        "password_too_short": "يجب ألا تقل كلمة المرور عن {min} أحرف.",
        "password_digits_only": "لا يمكن أن تتكون كلمة المرور من أرقام فقط.",
        "password_matches_identity": "لا يمكن أن تكون كلمة المرور مطابقة لرقم الموظف أو البريد الإلكتروني.",
        "password_same_as_old": "يجب أن تختلف كلمة المرور الجديدة عن الحالية.",
        "password_needs_letter_and_digit": "يجب أن تحتوي كلمة المرور على حروف وأرقام.",
        # Accounts
        "account_exists": "يوجد حساب بنفس رقم الموظف أو البريد الإلكتروني.",
        "email_in_use": "هذا البريد الإلكتروني مستخدم في حساب آخر.",
        "employee_not_found": "الموظف غير موجود.",
        "department_not_found": "القسم غير موجود.",
        "department_exists": "يوجد قسم بنفس الاسم.",
        "department_inactive": "القسم المحدد غير مفعّل.",
        "cannot_deactivate_self": "لا يمكنك إيقاف حسابك الشخصي.",
        "cannot_change_own_role": "لا يمكنك تغيير صلاحيات حسابك الشخصي.",
        "no_pending_contact": "لا توجد بيانات تواصل بانتظار المراجعة.",
        "invalid_phone": "يرجى إدخال رقم هاتف صحيح.",
        # Requests
        "request_not_found": "الطلب غير موجود.",
        "request_bad_transition": "لا يمكن نقل الطلب من حالة «{current}» إلى «{target}».",
        "request_message_required": "يرجى كتابة رسالة للموظف توضح هذا القرار.",
        "request_conflict": "قام مستخدم آخر بتحديث هذا الطلب. يرجى إعادة تحميله والمحاولة مرة أخرى.",
        "request_closed_note_only": "هذا الطلب مغلق. يمكنك إضافة ملاحظة داخلية فقط.",
        "message_required": "يرجى كتابة الرسالة أولًا.",
        "assign_hr_only": "يمكن إسناد الطلبات إلى مسؤولي الموارد البشرية النشطين فقط.",
        "priority_invalid": "يرجى اختيار أولوية صحيحة.",
        "non_working_day": "لا يمكن تقديم الطلبات في أيام العطلة. تُستأنف الطلبات يوم {next_day} ({next_date}).",
        "holiday_range": "يجب أن يكون تاريخ النهاية في نفس يوم البداية أو بعده.",
        "holiday_too_long": "لا يمكن أن تتجاوز مدة الإجازة سنة واحدة.",
        "holiday_overlap": "هذه التواريخ تتداخل مع طلب الإجازة {reference}.",
        # Confirmations
        "submitted.salary": "تم إرسال استفسار الراتب إلى الموارد البشرية.",
        "submitted.hr_letter": "تم إرسال طلب الخطاب إلى الموارد البشرية.",
        "submitted.holiday": "تم إرسال طلب الإجازة إلى الموارد البشرية.",
        "submitted.insurance": "تم إرسال طلب التأمين إلى الموارد البشرية.",
        "submitted.insurance_change": "تم إرسال طلب تعديل التأمين إلى الموارد البشرية.",
        "submitted.reference": "رقم الطلب المرجعي: {reference}.",
        "request_duplicate_open": "لديك طلب مماثل مفتوح بالفعل ({reference}). يمكنك متابعته من صفحة طلباتي.",
        "request_no_clarification": "لا يمكن الرد إلا عندما تطلب الموارد البشرية توضيحًا.",
        "assign_no_permission": "هذا الموظف في الموارد البشرية لا يملك صلاحية هذا النوع من الطلبات.",
        "appointment_past": "يجب أن يكون موعد السفارة اليوم أو بعده.",
        "medical_file_required": "يرجى إرفاق الشهادة المرضية (ملف واحد على الأقل).",
        "too_many_files": "يمكن إرفاق {max} ملفات كحد أقصى.",
        "date_range_invalid": "تاريخ النهاية يجب أن يكون بعد تاريخ البداية أو مساويًا له.",
        # Message templates (defaults; HR may reword them in Settings).
        "tpl.submitted.salary_certificate": "تم استلام طلب مفردات المرتب بنجاح، وسيتم التعامل مع الطلب خلال 48 ساعة وفقًا لسياسة العمل المعتمدة.",
        "tpl.submitted.embassy_letter": "تم استلام طلب خطاب السفارة بنجاح، وسيتم التعامل مع الطلب خلال 48 ساعة وفقًا لسياسة العمل المعتمدة.",
        "tpl.submitted.insurance_letter": "تم استلام طلب خطاب التأمينات بنجاح، وسيتم التعامل مع الطلب خلال 48 ساعة وفقًا لسياسة العمل المعتمدة.",
        "tpl.submitted.job_title_letter": "تم استلام طلب خطاب تغيير المسمى الوظيفي بنجاح، وسيتم التعامل مع الطلب خلال 48 ساعة وفقًا لسياسة العمل المعتمدة.",
        "tpl.submitted.medical_certificate": "تم استلام الشهادة المرضية بنجاح، وسيتم مراجعتها خلال 24 ساعة وفقًا لسياسة العمل المعتمدة.",
        "tpl.ready.salary_certificate": "تم تجهيز مفردات المرتب الخاصة بك، يرجى التوجه إلى قسم الموارد البشرية للاستلام.",
        "tpl.ready.embassy_letter": "تم تجهيز خطاب السفارة الخاص بك، يرجى التوجه إلى قسم الموارد البشرية للاستلام.",
        "tpl.ready.insurance_letter": "تم تجهيز خطاب التأمينات الخاص بك، يرجى التوجه إلى قسم الموارد البشرية للاستلام.",
        "tpl.ready.job_title_letter": "تم تجهيز خطاب تغيير المسمى الوظيفي الخاص بك، يرجى التوجه إلى قسم الموارد البشرية للاستلام.",
        "tpl.disciplinary.notice": "يرجى التوجه إلى قسم الموارد البشرية لاستلام المستند الخاص بك.",
        "tpl.contract.notice": "يرجى مراجعة قسم الموارد البشرية بخصوص تجديد عقد العمل الخاص بك.",
        # Documents
        "doc_type_not_allowed": "نوع الملف غير مسموح به. الأنواع المسموح بها: {types}.",
        "doc_content_mismatch": "محتوى الملف لا يطابق امتداده.",
        "doc_too_large": "حجم الملف أكبر من الحد المسموح ({max_mb} ميجابايت).",
        "doc_empty": "الملف فارغ.",
        "doc_not_found": "المستند غير موجود.",
        "doc_request_closed": "لا يمكن إرفاق مستندات بطلب مغلق.",
        # Courses and activities
        "course_not_found": "الدورة التدريبية غير موجودة.",
        "course_unavailable": "هذه الدورة غير متاحة.",
        "course_closed": "انتهت فترة الرد على هذه الدورة.",
        "course_not_assigned": "هذه الدورة غير مخصصة لك.",
        "course_decline_reason": "يرجى ذكر سبب الاعتذار عن المشاركة.",
        "course_dates": "يرجى إدخال تواريخ صحيحة؛ يجب أن يكون تاريخ النهاية بعد تاريخ البداية أو في نفس اليوم.",
        "course_image_invalid": "يرجى رفع صورة صالحة بصيغة JPEG أو PNG أو WebP.",
        "course_image_large": "يجب ألا يزيد حجم صورة الدورة عن 5 ميجابايت.",
        "course_deadline_after_start": "يجب أن يكون آخر موعد للرد في يوم بداية الدورة أو قبله.",
        "activity_not_found": "النشاط غير موجود.",
        "audience_required": "يرجى اختيار موظف أو قسم واحد على الأقل.",
        "audience_invalid": "بعض الموظفين أو الأقسام المحددة غير متاحة.",
        # Settings and automation
        "setting_unknown": "إعداد غير معروف: {key}.",
        "job_not_found": "المهمة غير موجودة.",
        "job_not_failed": "يمكن إعادة تشغيل المهام الفاشلة فقط.",
        # Weekdays (Python weekday numbers: Monday = 0)
        "weekday.0": "الاثنين",
        "weekday.1": "الثلاثاء",
        "weekday.2": "الأربعاء",
        "weekday.3": "الخميس",
        "weekday.4": "الجمعة",
        "weekday.5": "السبت",
        "weekday.6": "الأحد",
        # Labels used in notifications
        "status.pending": "قيد الانتظار",
        "status.under_review": "قيد المراجعة",
        "status.responded": "تم الرد",
        "status.resolved": "تم الحل",
        "status.approved": "مقبول",
        "status.rejected": "مرفوض",
        "status.completed": "مكتمل",
        "status.cancelled": "ملغي",
        "status.awaiting_clarification": "بانتظار توضيح منك",
        "status.ready_for_collection": "جاهز للاستلام",
        "status.collected": "تم الاستلام",
        "status.accepted": "تم القبول",
        "category.salary": "استفسار راتب",
        "category.hr_letter": "طلب خطاب",
        "category.holiday": "طلب إجازة",
        "category.insurance": "طلب تأمين",
        "category.insurance_change": "طلب تعديل تأمين",
        "category.salary_certificate": "مفردات المرتب",
        "category.embassy_letter": "خطاب سفارة",
        "category.insurance_letter": "خطاب التأمينات",
        "category.job_title_letter": "خطاب تغيير المسمى الوظيفي",
        "category.medical_certificate": "شهادة مرضية",
        # Notifications
        "n.request_created.employee.title": "استلمنا طلبك {reference} ({category})",
        "n.request_created.employee.body": "ستراجع الموارد البشرية طلبك وسيصلك إشعار عند تحديثه.",
        "n.request_created.admin.title": "طلب جديد {reference} ({category}) من {name}",
        "n.status.under_review": "الموارد البشرية تراجع طلبك {reference}",
        "n.status.responded": "ردّت الموارد البشرية على طلبك {reference}",
        "n.status.resolved": "تم حل طلبك {reference}",
        "n.status.approved": "تمت الموافقة على طلبك {reference}",
        "n.status.rejected": "لم تتم الموافقة على طلبك {reference}",
        "n.status.completed": "اكتمل طلبك {reference}",
        "n.status.cancelled": "تم إلغاء طلبك {reference}",
        "n.status.awaiting_clarification": "الموارد البشرية تحتاج توضيحًا بخصوص طلبك {reference}",
        "n.status.ready_for_collection": "طلبك {reference} جاهز للاستلام",
        "n.status.collected": "تم تسجيل استلامك للطلب {reference}",
        "n.status.accepted": "تم قبول طلبك {reference}",
        "n.clarified": "ردّ الموظف على طلب التوضيح في الطلب {reference}",
        "n.delayed.title": "طلبك {reference} يستغرق وقتًا أطول من المعتاد",
        "n.delayed.body": "ما زالت الموارد البشرية تعمل على طلبك، وسيصلك إشعار عند تحديثه.",
        "n.private.title": "لديك تحديث جديد في بوابة الموظفين",
        "n.private.body": "يرجى تسجيل الدخول إلى البوابة للاطلاع على التفاصيل.",
        "n.employee_cancelled": "ألغى الموظف الطلب {reference}",
        "n.reply": "رسالة جديدة من الموارد البشرية بخصوص طلبك {reference}",
        "n.document": "أرفقت الموارد البشرية مستندًا بطلبك {reference}",
        "n.assigned": "أسند إليك {name} الطلب {reference}",
        "n.overdue.title": "الطلب {reference} تجاوز الموعد المحدد للمعالجة",
        "n.overdue.body": "{category} من {name} — كان الموعد {due}.",
        "n.overdue.body_private": "طلب سري — كان الموعد {due}.",
        "n.course_published.title": "دورة تدريبية جديدة: {title}",
        "n.course_published.body": "تبدأ في {start}. يرجى تأكيد المشاركة أو الاعتذار.",
        "n.course_updated.title": "تم تحديث الدورة التدريبية: {title}",
        "n.course_reminder.title": "تذكير: الدورة «{title}» تبدأ خلال {days} يوم",
        "n.course_reminder.body": "تبدأ الدورة في {start} — {location}.",
        "n.course_no_response.title": "يرجى الرد على الدورة «{title}»",
        "n.course_no_response.body": "تبدأ الدورة في {start}. لم تؤكد المشاركة أو الاعتذار بعد.",
        "n.activity_published.title": "نشاط جديد: {title}",
        "n.activity_published.body": "يبدأ في {start} — {location}.",
        "n.activity_reminder.title": "تذكير: «{title}» يبدأ خلال {days} يوم",
        "n.contact_approved": "تمت الموافقة على تحديث بيانات التواصل الخاصة بك.",
        "n.contact_rejected": "لم تتم الموافقة على تحديث بيانات التواصل الخاصة بك. يرجى التواصل مع الموارد البشرية.",
        "n.contact_pending.title": "{name} طلب تحديث بيانات التواصل",
    },
    "en": {},
}


def t(message_key: str, /, locale: str = DEFAULT_LOCALE, **values) -> str:
    template = MESSAGES.get(locale, {}).get(message_key) or MESSAGES[DEFAULT_LOCALE].get(message_key, message_key)
    try:
        return template.format(**values)
    except (KeyError, IndexError):
        return template


# Pydantic error type -> message key (used by the 422 handler).
VALIDATION_KEYS = {
    "missing": "v.missing",
    "string_too_short": "v.too_short",
    "too_short": "v.too_short",
    "string_too_long": "v.too_long",
    "too_long": "v.too_long",
    "date_from_datetime_parsing": "v.date",
    "date_parsing": "v.date",
    "date_type": "v.date",
    "datetime_parsing": "v.datetime",
    "datetime_from_date_parsing": "v.datetime",
    "int_parsing": "v.number",
    "int_type": "v.number",
    "greater_than": "v.number",
    "less_than_equal": "v.number",
    "literal_error": "v.choice",
    "enum": "v.choice",
    "extra_forbidden": "v.extra",
}


def validation_message(error: dict) -> str:
    if error.get("type") == "value_error":
        # Our own validators raise ValueError with an already-translated text.
        return str(error.get("msg", "")).removeprefix("Value error, ")
    key = VALIDATION_KEYS.get(error.get("type", ""), "v.invalid")
    context = error.get("ctx") or {}
    return t(key, max=context.get("max_length", ""))
