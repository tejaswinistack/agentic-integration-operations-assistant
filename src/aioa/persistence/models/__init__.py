# imports all persistence models to register them with SQLAlchemy metadata

from aioa.persistence.models.base import Base
from aioa.persistence.models.evidence import EvidenceRecord
from aioa.persistence.models.hypothesis import Hypothesis
from aioa.persistence.models.hypothesis_evidence import hypothesis_evidence
from aioa.persistence.models.investigation import Investigation
from aioa.persistence.models.tool_execution import ToolExecution

__all__ = [
    "Base",
    "EvidenceRecord",
    "Hypothesis",
    "Investigation",
    "ToolExecution",
    "hypothesis_evidence",
]
