"""Русский комментарий: модуль `app/models/__init__.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from app.models.admin_log import AdminLog
from app.models.ai_cache import AIReportCache
from app.models.birth_profile import BirthProfile
from app.models.bot import Bot, BotPaymentSetting, BotReportSetting, BotSetting
from app.models.daily_practice_note import DailyPracticeNote
from app.models.month_note import MonthNote
from app.models.personal_month_reminder import PersonalMonthReminder
from app.models.personal_year_reflection import PersonalYearReflection
from app.models.order import Order
from app.models.payment import Payment
from app.models.product import Product
from app.models.promocode import Promocode
from app.models.prompt import Prompt
from app.models.report import AIGeneration, Report, ReportFirstStepFeedback, ReportReadingActivity, ReportReadingBookmark, ReportReadingPosition
from app.models.report_house_note import ReportHouseNote, ReportHouseReminder
from app.models.report_aspect_note import ReportAspectNote, ReportAspectReminder
from app.models.report_finance_note import ReportFinanceNote
from app.models.report_month_note import ReportMonthNote
from app.models.report_quarter_note import ReportQuarterNote
from app.models.report_year_note import ReportYearNote
from app.models.report_year_followup import ReportYearFollowup
from app.models.report_year_followup_reminder import ReportYearFollowupReminder
from app.models.report_month_reminder import ReportMonthReminder
from app.models.report_practice import PracticeReminderDelivery, ReportCheckinReminder, ReportPracticeProgress
from app.models.saved_report_trial import SavedReportTrial, SavedTrialReminder
from app.models.solar_journal import SolarJournalNote, SolarReminder
from app.models.user import User

__all__ = [
    "AdminLog",
    "AIGeneration",
    "AIReportCache",
    "BirthProfile",
    "Bot",
    "BotPaymentSetting",
    "BotReportSetting",
    "BotSetting",
    "DailyPracticeNote",
    "MonthNote",
    "PersonalMonthReminder",
    "PersonalYearReflection",
    "Order",
    "Payment",
    "Product",
    "Promocode",
    "PracticeReminderDelivery",
    "Prompt",
    "Report",
    "ReportHouseNote",
    "ReportAspectNote",
    "ReportAspectReminder",
    "ReportFinanceNote",
    "ReportHouseReminder",
    "ReportMonthNote",
    "ReportQuarterNote",
    "ReportYearNote",
    "ReportYearFollowup",
    "ReportYearFollowupReminder",
    "ReportMonthReminder",
    "ReportPracticeProgress",
    "ReportCheckinReminder",
    "ReportReadingBookmark",
    "ReportReadingActivity",
    "ReportFirstStepFeedback",
    "ReportReadingPosition",
    "SavedReportTrial",
    "SavedTrialReminder",
    "SolarJournalNote",
    "SolarReminder",
    "User",
]
