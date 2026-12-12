"""Русский комментарий: пакет analysis объединяет offline/online анализ сообщений, доменных сущностей и локальной базы знаний.

Экспорт здесь намеренно явный: Telegram handlers импортируют `AnalysisContext` и
`MessageAnalysisService`, а admin/тесты могут использовать базу знаний и доменный
анализатор без прямой привязки к внутренним файлам.
"""

from app.services.analysis.base import AnalysisContext, AnalysisResult, MessageAnalysisResult
from app.services.analysis.domain_analyzer import DomainAnalysisInput, DomainAnalysisReport, DomainAnalysisService, DomainSignal
from app.services.analysis.dynamic_answer_builder import DynamicAnswer, DynamicAnswerBuilder, EntityMatch
from app.services.analysis.incident_analyzer import IncidentAnalysisReport, IncidentAnalysisRequest, IncidentAnalyzerService, IncidentSignal
from app.services.analysis.knowledge_base import CatalogCoverageReport, KnowledgeBaseAnswer, KnowledgeBaseHit, LocalKnowledgeBaseService
from app.services.analysis.message_analyzer import MessageAnalysisService
from app.services.analysis.cache_control import clear_analysis_runtime_caches
from app.services.analysis.composite import CompositeAnalysisRequest, CompositeAnalysisResult, CompositeAnalysisService

from app.services.analysis.scenario_matrix import AnswerScenarioMatrixReport, AnswerScenario, AnswerScenarioMatrixService
from app.services.analysis.answer_orchestrator import AnswerDeliveryPlan, AnswerOrchestrator, AnswerRequest
from app.services.analysis.answer_quality import AnswerQualityIssue, AnswerQualityReport, AnswerQualityService
from app.services.analysis.analysis_trace import AnalysisTraceReport, AnalysisTraceService, AnalysisTraceStep
from app.services.analysis.ai_mode_matrix import AIModeMatrixCase, AIModeMatrixService
from app.services.analysis.answer_matrix import (
    AnswerMatrixCase,
    AnswerMatrixCaseResult,
    AnswerMatrixService,
    AnswerMatrixSummary,
    DEFAULT_ANSWER_MATRIX_CASES,
)
from app.services.analysis.catalog_audit import (
    CatalogAuditFinding,
    CatalogTopicRequirement,
    ResponseCatalogAuditReport,
    ResponseCatalogAuditService,
)

from app.services.analysis.scenario_planner import ScenarioPlan, ScenarioPlanner, ScenarioStep
from app.services.analysis.answer_trace import AnswerTraceReport, AnswerTraceService, AnswerTraceStep
from app.services.analysis import (
    base,
    domain_analyzer,
    dynamic_answer_builder,
    incident_analyzer,
    knowledge_base,
    message_analyzer,
    cache_control,
    composite,
    scenario_matrix,
    answer_quality,
    answer_orchestrator,
    analysis_trace,
    ai_mode_matrix,
    answer_matrix,
    catalog_audit,
    scenario_planner,
    answer_trace,
)
from app.services.analysis.analysis_contracts import (
    AnalysisContractCase as AnalysisContractCase,
    AnalysisContractCaseResult as AnalysisContractCaseResult,
    AnalysisContractSuiteReport as AnalysisContractSuiteReport,
    AnalysisContractSuiteService as AnalysisContractSuiteService,
)

# Сохраняем прежний состав импорта * независимо от порядка загрузки подмодулей.
__all__ = [
    "base",
    "AnalysisContext",
    "AnalysisResult",
    "MessageAnalysisResult",
    "domain_analyzer",
    "DomainAnalysisInput",
    "DomainAnalysisReport",
    "DomainAnalysisService",
    "DomainSignal",
    "dynamic_answer_builder",
    "DynamicAnswer",
    "DynamicAnswerBuilder",
    "EntityMatch",
    "incident_analyzer",
    "IncidentAnalysisReport",
    "IncidentAnalysisRequest",
    "IncidentAnalyzerService",
    "IncidentSignal",
    "knowledge_base",
    "CatalogCoverageReport",
    "KnowledgeBaseAnswer",
    "KnowledgeBaseHit",
    "LocalKnowledgeBaseService",
    "message_analyzer",
    "MessageAnalysisService",
    "cache_control",
    "clear_analysis_runtime_caches",
    "composite",
    "CompositeAnalysisRequest",
    "CompositeAnalysisResult",
    "CompositeAnalysisService",
    "scenario_matrix",
    "AnswerScenarioMatrixReport",
    "AnswerScenario",
    "AnswerScenarioMatrixService",
    "answer_quality",
    "answer_orchestrator",
    "AnswerDeliveryPlan",
    "AnswerOrchestrator",
    "AnswerRequest",
    "AnswerQualityIssue",
    "AnswerQualityReport",
    "AnswerQualityService",
    "analysis_trace",
    "AnalysisTraceReport",
    "AnalysisTraceService",
    "AnalysisTraceStep",
    "ai_mode_matrix",
    "AIModeMatrixCase",
    "AIModeMatrixService",
    "answer_matrix",
    "AnswerMatrixCase",
    "AnswerMatrixCaseResult",
    "AnswerMatrixService",
    "AnswerMatrixSummary",
    "DEFAULT_ANSWER_MATRIX_CASES",
    "catalog_audit",
    "CatalogAuditFinding",
    "CatalogTopicRequirement",
    "ResponseCatalogAuditReport",
    "ResponseCatalogAuditService",
    "scenario_planner",
    "ScenarioPlan",
    "ScenarioPlanner",
    "ScenarioStep",
    "answer_trace",
    "AnswerTraceReport",
    "AnswerTraceService",
    "AnswerTraceStep",
]
