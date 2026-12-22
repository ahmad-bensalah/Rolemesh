"""Rolemesh: dynamic reorganisation for multi-agent systems."""
from .changes import Change, adopt, leave
from .manager import OrgManager, Request
from .spec import OrgSpec
from .state import OrgState

__all__ = ["Change", "OrgManager", "OrgSpec", "OrgState", "Request", "adopt", "leave"]
