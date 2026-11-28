// All interface text. Arabic is the primary language; add an "en" catalog
// (and switch <html lang/dir>) to offer English later without code changes.

const catalogs = {
  ar: {
    app: { name: "بوابة خدمات الموارد البشرية", company: "LSG Sky Chefs", skip: "تخطي إلى المحتوى", menu: "القائمة", close: "إغلاق" },
    roles: { user: "موظف", admin: "مسؤول الموارد البشرية" },
    nav: {
      home: "الصفحة الرئيسية", services: "خدمات الموارد البشرية", salary: "استفسارات الرواتب",
      letters: "طلبات خطابات الموارد البشرية", holidays: "طلبات الإجازات", insurance: "خدمات التأمين",
      myRequests: "طلباتي", courses: "الدورات التدريبية", activities: "الأنشطة والبرامج",
      notifications: "الإشعارات", profile: "الملف الشخصي", logout: "تسجيل الخروج",
      dashboard: "لوحة التحكم", requests: "إدارة الطلبات", salaryAdmin: "استفسارات الرواتب",
      lettersAdmin: "طلبات الخطابات", holidaysAdmin: "طلبات الإجازات", insuranceAdmin: "طلبات التأمين",
      employees: "إدارة الموظفين", departments: "إدارة الأقسام", documents: "إدارة المستندات",
      automation: "أتمتة سير العمل", reports: "التقارير والإحصائيات", audit: "سجل العمليات", settings: "الإعدادات",
      changePassword: "تغيير كلمة المرور",
      groups: { learning: "التدريب والأنشطة", account: "حسابي", people: "الموظفون", records: "السجلات والتقارير", system: "النظام" },
    },
    common: {
      loading: "جارٍ التحميل…", save: "حفظ", saving: "جارٍ الحفظ…", cancel: "إلغاء", confirm: "تأكيد", edit: "تعديل",
      add: "إضافة", remove: "إزالة", search: "بحث", apply: "تطبيق", reset: "إعادة تعيين", refresh: "تحديث",
      previous: "السابق", next: "التالي", page: "صفحة {page} من {pages} · {total} عنصر", all: "الكل", none: "لا يوجد",
      yes: "نعم", no: "لا", open: "فتح", details: "التفاصيل", back: "رجوع", download: "تنزيل", upload: "رفع",
      submit: "إرسال", send: "إرسال", optional: "(اختياري)", required: "مطلوب", empty: "لا توجد بيانات لعرضها.",
      error: "تعذر تحميل البيانات.", retry: "إعادة المحاولة", networkError: "تعذر الاتصال بالخادم. تحقق من الاتصال وحاول مرة أخرى.",
      sessionExpired: "انتهت الجلسة. يرجى تسجيل الدخول مرة أخرى.", saved: "تم الحفظ بنجاح.", actions: "الإجراءات",
      status: "الحالة", date: "التاريخ", name: "الاسم", description: "الوصف", location: "المكان", from: "من", to: "إلى",
      viewAll: "عرض الكل", more: "المزيد", hrTeam: "الموارد البشرية", you: "أنت", system: "النظام", days: "يوم",
      fileHint: "الأنواع المسموح بها: ملفات PDF، ومستندات Word، والصور.",
    },
    status: {
      pending: "قيد الانتظار", under_review: "قيد المراجعة", responded: "تم الرد", resolved: "تم الحل",
      approved: "مقبول", rejected: "مرفوض", completed: "مكتمل", cancelled: "ملغي", open: "مفتوح",
    },
    category: {
      salary: "استفسار راتب", hr_letter: "طلب خطاب", holiday: "طلب إجازة", insurance: "طلب تأمين",
      insurance_change: "طلب تعديل تأمين",
    },
    priority: { low: "منخفضة", normal: "عادية", high: "مرتفعة", urgent: "عاجلة" },
    weekdays: ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"],
    home: {
      welcome: "مرحبًا، {name}", subtitle: "تابع طلباتك وخدمات الموارد البشرية من مكان واحد.",
      open: "طلبات قيد المعالجة", completed: "طلبات مكتملة", total: "إجمالي الطلبات", unread: "إشعارات غير مقروءة",
      quick: "الوصول السريع", responses: "أحدث ردود الموارد البشرية", noResponses: "لا توجد ردود بعد.",
      upcomingCourses: "الدورات القادمة", noCourses: "لا توجد دورات قادمة.", upcomingActivities: "الأنشطة القادمة",
      noActivities: "لا توجد أنشطة قادمة.", documentAdded: "تم إرفاق مستند",
      noneYet: "لم تقدّم أي طلبات بعد. اختر الخدمة التي تحتاجها أدناه.", question: "ماذا تحتاج اليوم؟", summary: "لديك {open} طلب قيد المعالجة و{completed} طلب مكتمل.",
      openRequests: "طلباتك الجارية", noOpen: "لا توجد طلبات قيد المعالجة حاليًا. عند تقديم طلب جديد ستتابعه من هنا.",
      latestReply: "آخر رد من الموارد البشرية", comingUp: "قادم قريبًا", nothingSoon: "لا توجد دورات أو أنشطة قادمة.",
      course: "دورة تدريبية", activity: "نشاط", unreadLine: "لديك {count} إشعار غير مقروء.", seeAll: "عرض الكل",
    },
    services: {
      intro: "اختر الخدمة المطلوبة. ستحصل على رقم مرجعي لمتابعة طلبك.",
      salary: { title: "استفسار عن الراتب", desc: "اسأل الموارد البشرية عن الراتب أو كشف المرتب.", label: "استفسارك", placeholder: "اكتب استفسارك بالتفصيل…" },
      hr_letter: { title: "طلب خطاب من الموارد البشرية", desc: "اطلب خطابًا رسميًا (مثل شهادة عمل أو خطاب راتب).", label: "تفاصيل الخطاب المطلوب", placeholder: "نوع الخطاب، الجهة الموجّه إليها، اللغة، وأي تفاصيل أخرى…" },
      holiday: { title: "طلب إجازة", desc: "حدد تواريخ الإجازة وسببها.", start: "أول يوم إجازة", end: "آخر يوم إجازة", reason: "سبب الإجازة", days: "المدة: {days} يوم" },
      insurance: { title: "طلب تأمين", desc: "قدّم طلبًا أو استفسارًا بخصوص التأمين.", code: "رقم الموظف لدى التأمين", codeHint: "اختياري. الطلب مرتبط بحسابك تلقائيًا.", label: "تفاصيل الطلب" },
      insurance_change: { title: "طلب تعديل التأمين", desc: "مثل إضافة أحد أفراد الأسرة أو تغيير الخطة.", label: "التعديل المطلوب" },
      insuranceHub: "اختر نوع طلب التأمين:",
      attachments: "مرفقات", attachmentsHint: "يمكنك إرفاق مستندات داعمة (اختياري).",
      closed: "لا يمكن تقديم الطلبات اليوم لأنه يوم عطلة. تُستأنف الطلبات يوم {date}. يمكنك متابعة طلباتك الحالية في أي وقت.",
      submitted: "تم إرسال طلبك بنجاح.", reference: "الرقم المرجعي:", track: "متابعة الطلب", another: "تقديم طلب آخر",
      uploadFailed: "تم إرسال الطلب، لكن تعذر رفع الملف «{name}»: {error}",
    },
    requests: {
      new: "طلب جديد", current: "الطلبات الحالية", history: "سجل الطلبات", historyHint: "الطلبات المغلقة منذ أكثر من {days} يومًا.",
      reference: "الرقم المرجعي", service: "الخدمة", subject: "الموضوع", submitted: "تاريخ التقديم", updated: "آخر تحديث",
      allServices: "كل الخدمات", anyStatus: "أي حالة", openOnly: "المفتوحة فقط", submittedFrom: "من تاريخ", submittedTo: "إلى تاريخ",
      none: "لا توجد طلبات مطابقة.", timeline: "سجل الطلب", documents: "المستندات", noDocuments: "لا توجد مستندات.",
      attach: "إرفاق مستند", attachDescription: "وصف المستند (اختياري)", cancel: "إلغاء الطلب",
      cancelConfirm: "هل تريد إلغاء هذا الطلب؟ لن تتم معالجته بعد الإلغاء.", cancelled: "تم إلغاء الطلب.",
      details: "تفاصيل الطلب", message: "نص الطلب", uploaded: "تم رفع المستند.",
      event: {
        created: "تم تقديم الطلب", status_changed: "تغيرت الحالة إلى «{status}»", reply: "رسالة إلى الموظف",
        note: "ملاحظة داخلية", assigned: "تم الإسناد إلى {name}", unassigned: "تم إلغاء الإسناد",
        tracking_updated: "تم تحديث الأولوية أو الموعد", document_added: "تم إرفاق مستند: {name}",
        document_removed: "تمت إزالة مستند: {name}",
      },
      detail: { first: "أول يوم", last: "آخر يوم", days: "عدد الأيام", code: "رقم التأمين (من الموظف)", account: "الحساب" },
    },
    admin: {
      inbox: "صندوق الطلبات", searchPlaceholder: "الرقم المرجعي أو اسم الموظف أو النص", assignedTo: "المسؤول المكلف",
      anyone: "الجميع", me: "طلباتي", unassigned: "غير مسند", priority: "الأولوية", anyPriority: "أي أولوية",
      sort: "الترتيب", newest: "الأحدث أولًا", oldest: "الأقدم أولًا", due: "حسب الموعد", recent: "آخر تحديث",
      overdueOnly: "المتأخرة فقط", overdue: "متأخر", employee: "الموظف", deadline: "الموعد المستهدف",
      respond: "الرد والإجراءات", messageLabel: "رسالة إلى الموظف أو ملاحظة داخلية", internal: "ملاحظة داخلية (لا تظهر للموظف)",
      addMessage: "إضافة الرسالة", tracking: "المتابعة", saveDeadline: "حفظ الموعد", decidedBy: "صاحب القرار",
      messageRequired: "يرجى كتابة رسالة للموظف توضح هذا القرار.", internalWithDecision: "ألغِ تحديد «ملاحظة داخلية» لإرسال الرسالة مع القرار.",
      actions: { under_review: "بدء المراجعة", responded: "إرسال الرد", resolved: "تحديد كمحلول", approved: "قبول", rejected: "رفض", completed: "تحديد كمكتمل", reopen: "إعادة فتح للمراجعة" },
      confirmDecision: "هل تريد «{action}» للطلب {reference}؟ سيتم إشعار الموظف.", done: "تم تنفيذ الإجراء.",
      imported: "طلب منقول من النسخة السابقة من النظام.", noMessage: "لم يُكتب نص للطلب.", attachHr: "إرفاق مستند",
      internalDoc: "مستند داخلي (لا يظهر للموظف)", activeView: "الحالية", historyView: "السجل", allView: "الكل",
      views: { open: "المفتوحة", pending: "الجديدة", overdue: "المتأخرة", unassigned: "غير المسندة", mine: "المسندة إليّ", all: "الكل" },
      moreFilters: "فلاتر إضافية", replyMode: "رد على الموظف", noteMode: "ملاحظة داخلية",
      replyPlaceholder: "اكتب ردك للموظف…", notePlaceholder: "ملاحظة يراها فريق الموارد البشرية فقط…",
      sendReply: "إرسال الرسالة فقط", saveNote: "حفظ الملاحظة", nextStep: "الإجراء التالي",
      closedInfo: "هذا الطلب مغلق. يمكنك إضافة ملاحظة داخلية.", followUp: "المتابعة", attachFile: "إرفاق مستند",
      decisionHint: "اكتب رسالة ثم اختر الإجراء. الرد والرفض يتطلبان رسالة للموظف.", requestText: "نص الطلب",
      noteSaved: "تم حفظ الملاحظة.", replySent: "تم إرسال الرسالة.", selectHint: "اختر طلبًا لعرض تفاصيله.",
    },
    dashboard: {
      title: "لوحة متابعة الموارد البشرية", employees: "إجمالي الموظفين", activeEmployees: "الموظفون النشطون",
      newRequests: "طلبات جديدة اليوم", pending: "قيد الانتظار", underReview: "قيد المراجعة", completed: "مكتملة",
      overdue: "متأخرة", unassigned: "غير مسندة", avgTime: "متوسط زمن المعالجة", hours: "{value} ساعة",
      byCategory: "الطلبات حسب النوع", open: "مفتوحة", allTime: "الإجمالي", trend: "الطلبات المقدمة خلال آخر 30 يومًا",
      workload: "توزيع العمل على المسؤولين", noWorkload: "لا توجد طلبات مسندة حاليًا.",
      courses: "المشاركة في الدورات القادمة", assigned: "المكلفون", accepted: "وافقوا", declined: "اعتذروا",
      noResponse: "لم يردوا", recent: "آخر العمليات الإدارية", noCourses: "لا توجد دورات قادمة.",
      avgHint: "للطلبات المغلقة المقدمة عبر المنصة", overdueHint: "تجاوزت الموعد المستهدف",
      subtitle: "ما يحتاج إلى متابعة اليوم.", attention: "يحتاج إلى انتباهك", queue: "الطلبات المفتوحة حسب أقرب موعد",
      allClear: "لا توجد طلبات مفتوحة حاليًا.", moreStats: "المزيد من الإحصاءات", openInbox: "فتح صندوق الطلبات",
      coursesSoon: "الدورات القادمة", noDue: "بدون موعد",
    },
    employees: {
      title: "الموظفون", add: "إضافة موظف", number: "رقم الموظف", email: "البريد الإلكتروني", phone: "رقم الهاتف",
      department: "القسم", jobTitle: "المسمى الوظيفي", role: "الصلاحية", status: "حالة الحساب", active: "نشط", inactive: "موقوف",
      pendingContact: "بيانات تواصل بانتظار المراجعة", mustChange: "لم يغيّر كلمة المرور المؤقتة", noDepartment: "بدون قسم",
      allDepartments: "كل الأقسام", lastLogin: "آخر دخول", never: "لم يسجّل الدخول بعد",
      passwordMode: "كلمة المرور الأولى", generate: "إنشاء كلمة مرور مؤقتة عشوائية (موصى به)", manual: "تحديد كلمة مرور أولية يدويًا",
      manualHint: "سيُطلب من الموظف تغييرها عند أول تسجيل دخول.", created: "تم إنشاء الحساب.",
      tempTitle: "كلمة المرور المؤقتة", tempBody: "سلّم كلمة المرور هذه للموظف بطريقة آمنة. لن تظهر مرة أخرى، وسيُطلب منه تغييرها عند أول دخول.",
      copy: "نسخ", copied: "تم النسخ.", deactivate: "إيقاف الحساب", activate: "تفعيل الحساب", resetPassword: "إعادة تعيين كلمة المرور",
      revoke: "إنهاء جميع الجلسات", confirmDeactivate: "إيقاف حساب {name}؟ سيتم تسجيل خروجه من جميع الأجهزة.",
      confirmReset: "إنشاء كلمة مرور مؤقتة جديدة لـ {name}؟ سيتم تسجيل خروجه من جميع الأجهزة.",
      confirmRevoke: "تسجيل خروج {name} من جميع الأجهزة؟", proposed: "بيانات مقترحة من الموظف", approve: "اعتماد", reject: "رفض",
      sessions: "الجلسات النشطة", profile: "بيانات الموظف",
      searchPlaceholder: "ابحث بالاسم أو رقم الموظف أو البريد", security: "الأمان والوصول",
    },
    departments: { title: "الأقسام", add: "إضافة قسم", name: "اسم القسم", count: "عدد الموظفين النشطين", provisional: "قائمة مؤقتة للتطوير — يمكن تعديلها عند توفر القائمة الرسمية.", deactivate: "إيقاف", activate: "تفعيل", rename: "إعادة تسمية" },
    audience: {
      label: "الفئة المستهدفة", all: "جميع الموظفين", selected: "موظفون أو أقسام محددة", departments: "الأقسام",
      employees: "الموظفون", filter: "ابحث عن موظف…", selectedCount: "تم اختيار {count}", summaryAll: "جميع الموظفين",
    },
    courses: {
      title: "الدورات التدريبية", add: "إضافة دورة", editTitle: "تعديل الدورة", name: "عنوان الدورة", start: "تاريخ البداية",
      end: "تاريخ النهاية", deadline: "آخر موعد للرد", duration: "المدة", image: "صورة الدورة (JPEG أو PNG أو WebP حتى 5 ميجابايت)",
      removeImage: "إزالة الصورة الحالية", upcoming: "القادمة", past: "السابقة", accept: "قبول المشاركة", decline: "الاعتذار عن المشاركة",
      reason: "سبب الاعتذار", yourResponse: "ردك: {response}", noResponse: "لم ترد بعد.", accepted: "قبلت المشاركة",
      declined: "اعتذرت عن المشاركة", closed: "انتهت فترة الرد على هذه الدورة.", saved: "تم حفظ ردك.", none: "لا توجد دورات.",
      active: "النشطة", archived: "المؤرشفة", removed: "المحذوفة", archive: "أرشفة", restore: "استعادة",
      removeConfirm: "إزالة الدورة «{title}»؟ ستختفي عن الموظفين، مع الاحتفاظ بالردود في السجل.",
      responses: "ردود الموظفين", filterAccepted: "وافقوا", filterDeclined: "اعتذروا", filterNone: "لم يردوا",
      documents: "مستندات الدورة", stats: "{assigned} مكلف · {accepted} وافق · {declined} اعتذر · {none} لم يرد",
      created: "تم نشر الدورة وإشعار الموظفين المعنيين.", updated: "تم تحديث الدورة.",
    },
    activities: {
      title: "الأنشطة والبرامج", add: "إضافة نشاط أو برنامج", editTitle: "تعديل النشاط", kind: "النوع", activity: "نشاط", program: "برنامج",
      start: "تاريخ البداية", end: "تاريخ النهاية", upcoming: "القادمة", past: "السابقة", all: "الكل", none: "لا توجد أنشطة.",
      archived: "المؤرشفة", active: "المنشورة", archive: "أرشفة", restore: "استعادة", recipients: "{count} مستفيد",
      created: "تم النشر وإشعار الموظفين المعنيين.", updated: "تم تحديث النشاط.", archiveConfirm: "أرشفة «{title}»؟ سيختفي عن الموظفين.",
    },
    notifications: { title: "الإشعارات", markAll: "تحديد الكل كمقروء", none: "لا توجد إشعارات.", latest: "أحدث الإشعارات", unread: "غير مقروءة", all: "عرض كل الإشعارات", caughtUp: "لا توجد إشعارات جديدة." },
    profile: {
      title: "الملف الشخصي", number: "رقم الموظف", department: "القسم", jobTitle: "المسمى الوظيفي", role: "الصلاحية",
      contact: "بيانات التواصل", contactHint: "تُعتمد التعديلات بعد مراجعة الموارد البشرية.", pending: "بانتظار المراجعة: {value}",
      email: "البريد الإلكتروني", phone: "رقم الهاتف", submitContact: "إرسال للمراجعة", contactSent: "تم إرسال البيانات للمراجعة.",
      password: "تغيير كلمة المرور", current: "كلمة المرور الحالية", new: "كلمة المرور الجديدة", repeat: "تأكيد كلمة المرور الجديدة",
      mismatch: "كلمتا المرور غير متطابقتين.", changed: "تم تغيير كلمة المرور. تم تسجيل خروجك من الأجهزة الأخرى.",
      mustChange: "لحماية حسابك، يجب تعيين كلمة مرور جديدة قبل المتابعة.",
      rules: "10 أحرف على الأقل، وتحتوي على حروف وأرقام، ولا تكون أرقامًا فقط (مثل الرقم القومي)، ولا تطابق رقم الموظف.",
    },
    documents: { title: "المستندات", name: "الملف", size: "الحجم", reference: "الطلب", uploadedBy: "رفعه", type: "مرتبط بـ", requestType: "طلب", courseType: "دورة", internal: "داخلي", removed: "محذوف", showRemoved: "إظهار المحذوفة", removeConfirm: "إزالة المستند «{name}»؟ سيبقى في السجل ولن يكون متاحًا للتنزيل.", kb: "{value} ك.ب", mb: "{value} م.ب" },
    automation: {
      title: "أتمتة سير العمل", runNow: "تشغيل الآن", lastRun: "آخر تشغيل", never: "لم يتم التشغيل بعد", jobs: "المهام",
      queued: "في الانتظار", running: "قيد التنفيذ", done: "مكتملة", failed: "فاشلة", retry: "إعادة المحاولة",
      periodic: "المهام الدورية", every: "كل {minutes} دقيقة", channels: "قنوات الإشعار", inApp: "داخل المنصة: مفعّلة",
      off: "متوقفة (لم يُحدد مزوّد بعد)", log: "وضع التطوير: تُسجّل كمحاكاة ولا تُرسل فعليًا", smtp: "مفعّلة عبر خادم البريد",
      email: "البريد الإلكتروني", sms: "الرسائل النصية", deliveries: "سجل الإرسال الخارجي", runs: "سجل التنفيذ",
      simulated: "محاكاة (لم تُرسل)", sent: "أُرسلت", pendingDelivery: "قيد الإرسال", ran: "تم التشغيل: {summary}",
      kinds: { "scan.overdue_requests": "تذكير بالطلبات المتأخرة", "scan.course_reminders": "تذكيرات الدورات", "scan.activity_reminders": "تذكيرات الأنشطة", "dispatch.deliveries": "إرسال البريد والرسائل" },
      rules: "قواعد التذكير وأيام العمل والمواعيد المستهدفة تُضبط من صفحة الإعدادات.",
    },
    reports: { title: "التقارير والإحصائيات", from: "من تاريخ", to: "إلى تاريخ", export: "تصدير الطلبات (CSV)", byCategory: "الطلبات حسب النوع والحالة", late: "تجاوزت الموعد", avg: "متوسط المعالجة", decisions: "القرارات حسب المسؤول", courses: "المشاركة في الدورات" },
    audit: { title: "سجل العمليات", when: "التوقيت", who: "المستخدم", action: "العملية", record: "السجل", ip: "عنوان IP", filter: "نوع العملية" },
    settings: {
      title: "الإعدادات", provisional: "قيمة مؤقتة للتطوير — بانتظار اعتماد سياسة الشركة", default: "القيمة الافتراضية: {value}",
      workingDays: "أيام العمل", block: "منع تقديم الطلبات في أيام العطلة", holidays: "العطلات الرسمية (تاريخ في كل سطر بصيغة YYYY-MM-DD)",
      sla: "المدة المستهدفة للمعالجة (أيام عمل، 0 = بدون موعد)", overdueRepeat: "تكرار تذكير الطلبات المتأخرة (ساعات)",
      courseReminders: "تذكير الدورات قبل البداية (أيام، مفصولة بفواصل)", activityReminders: "تذكير الأنشطة قبل البداية (أيام، مفصولة بفواصل)",
      notifyPublish: "إشعار الموظفين عند نشر الدورات والأنشطة", docTypes: "أنواع المستندات المسموح بها", docSize: "الحد الأقصى لحجم المستند (ميجابايت)",
      activeDays: "مدة عرض الطلبات المغلقة ضمن «الطلبات الحالية» (أيام)", passwordMin: "الحد الأدنى لطول كلمة المرور",
      groups: { calendar: "أيام العمل والمواعيد", reminders: "التذكيرات والإشعارات", documents: "المستندات", retention: "العرض والأمان" },
    },
    audit_actions: {
      "auth.login": "تسجيل دخول", "auth.login_failed": "محاولة دخول فاشلة", "auth.logout": "تسجيل خروج",
      "request.created": "تقديم طلب", "request.review_started": "بدء مراجعة طلب", "request.responded": "الرد على طلب",
      "request.resolved": "إغلاق طلب", "request.approved": "قبول طلب", "request.rejected": "رفض طلب", "request.completed": "إكمال طلب",
      "request.cancelled": "إلغاء طلب", "request.assigned": "إسناد طلب", "request.replied": "رسالة إلى موظف",
      "request.note_added": "ملاحظة داخلية", "request.tracking_updated": "تحديث متابعة طلب",
      "account.created": "إنشاء حساب", "account.updated": "تعديل حساب", "account.deactivated": "إيقاف حساب",
      "account.activated": "تفعيل حساب", "account.password_reset": "إعادة تعيين كلمة مرور", "account.password_changed": "تغيير كلمة مرور",
      "account.sessions_revoked": "إنهاء جلسات", "account.contact_approved": "اعتماد بيانات تواصل", "account.contact_rejected": "رفض بيانات تواصل",
      "profile.contact_proposed": "اقتراح بيانات تواصل", "department.created": "إنشاء قسم", "department.updated": "تعديل قسم",
      "document.uploaded": "رفع مستند", "document.downloaded": "تنزيل مستند", "document.removed": "إزالة مستند",
      "course.created": "نشر دورة", "course.updated": "تعديل دورة", "course.archived": "أرشفة دورة", "course.restored": "استعادة دورة",
      "course.removed": "حذف دورة", "activity.created": "نشر نشاط", "activity.updated": "تعديل نشاط", "activity.archived": "أرشفة نشاط",
      "activity.restored": "استعادة نشاط", "settings.updated": "تعديل الإعدادات", "automation.run_now": "تشغيل الأتمتة يدويًا",
      "automation.job_retried": "إعادة تشغيل مهمة",
    },
  },
};

const locale = document.documentElement.lang in catalogs ? document.documentElement.lang : "ar";

export function t(key, values = {}) {
  let node = catalogs[locale];
  for (const part of key.split(".")) {
    node = node?.[part];
    if (node === undefined) break;
  }
  if (node === undefined) {
    node = key.split(".").reduce((n, part) => n?.[part], catalogs.ar);
  }
  if (typeof node !== "string") return Array.isArray(node) ? node : key;
  return node.replace(/\{(\w+)\}/g, (_, name) => (values[name] ?? `{${name}}`));
}

export const LOCALE = "ar-EG-u-nu-latn";

// Look up a key that itself contains dots, e.g. label("audit_actions", "auth.login").
export function label(group, key) {
  const resolve = (catalog) => group.split(".").reduce((n, part) => n?.[part], catalog)?.[key];
  return resolve(catalogs[locale]) ?? resolve(catalogs.ar) ?? key;
}
