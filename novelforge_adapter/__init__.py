"""Modular NovelForge Adapter implementation."""
from .common import *
from .schema import SchemaMixin
from .branches import BranchMixin
from .drafts import DraftMixin
from .ledger import LedgerMixin
from .lifecycle import LifecycleMixin
from .orchestration import OrchestrationMixin
from .freeform import FreeformMixin
from .candidates import CandidateMixin
from .memory_queue import MemoryQueueMixin
from .summary_projection import SummaryProjectionMixin
from .context import ContextMixin
from .writing import WritingMixin
from .canon_proposals import CanonProposalMixin
from .continuity_review import DeclaredContinuityMixin
from .editorial_review import EditorialReviewMixin
from .agent_reports import AgentReportMixin
from .search import SearchMixin
from .source_policy import SourcePolicyMixin
from .analytics import AnalyticsMixin
from .event_actor_resolutions import EventActorResolutionMixin
from .impact_graph import (ImpactGraphMixin, evaluate_blast_radius, IMPACT_SCOPES,
                           LEGACY_IMPACT_SCOPE, BLAST_RADIUS_RULES,
                           BLAST_RADIUS_RULE_VERSION, IMPACT_CONTEXT_LAYERS,
                           IMPACT_GRAPH_CONTRACT)


class Adapter(SchemaMixin, BranchMixin, DraftMixin, LedgerMixin, LifecycleMixin,
              OrchestrationMixin, FreeformMixin, CandidateMixin, MemoryQueueMixin, SummaryProjectionMixin, ContextMixin,
              WritingMixin, CanonProposalMixin, ImpactGraphMixin, DeclaredContinuityMixin, EditorialReviewMixin, AgentReportMixin,
              SearchMixin, AnalyticsMixin, SourcePolicyMixin, EventActorResolutionMixin):
    def __init__(self, db_path, registry_dict, pov_mode="limited"):
        self.db = SQLiteStore(db_path)
        self.registry = FieldRegistry(registry_dict)
        self.validator = Validator(self.registry)
        self.acl = KnowledgeAccessController(pov_mode)
        self._ensure_schema()
        self._recover_on_startup()

    def close(self):
        self.db.close()


from .tests_compat import run_infra_tests, run_integration_tests
__all__ = [name for name in globals() if not name.startswith('__')]
