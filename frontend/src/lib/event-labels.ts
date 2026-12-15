import type { EventType } from "@/types/api";

// Persian labels for candidate events, shared by HR and support pages.
export const EVENT_LABELS_FA: Record<EventType, string> = { TAB_HIDDEN:"خروج از تب آزمون",TAB_VISIBLE:"بازگشت به تب آزمون",COPY:"کپی متن",PASTE:"چسباندن متن",CUT:"برش متن",IDLE_STARTED:"شروع عدم فعالیت",IDLE_ENDED:"پایان عدم فعالیت",FULLSCREEN_EXIT:"خروج از تمام‌صفحه",CAMERA_INTERRUPTED:"قطع دوربین",SCREEN_INTERRUPTED:"قطع اشتراک صفحه",RECORDING_RESUMED:"ازسرگیری ضبط",NETWORK_OFFLINE:"قطع شبکه",NETWORK_ONLINE:"اتصال مجدد شبکه",REENTERED:"ورود مجدد داوطلب",CONCURRENT_SESSION_BLOCKED:"تلاش برای ورود هم‌زمان",PERSON_NOT_DETECTED:"عدم تشخیص انسان در تصویر",PERSON_DETECTED:"تشخیص مجدد حضور انسان" };
